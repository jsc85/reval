"""Smoothed home price index: the same sales and controls as price_index.py, with each area's year-by-year departure
from the citywide trend treated as a random walk (Dec 8, 2026).

Model: log(price) = city x year + area level + area x year deviation + the same controls as price_index.py (house
controls, each area's own house-vs-condo level, condo complex effects). The deviations get a Gaussian random-walk prior
over the years (each year's deviation is close to the year before; zero in the first year), with a weak pull towards
adjoining areas and a very weak pull to zero. The prior's strength was chosen by restricted maximum likelihood (Dec 8:
step precision 50, neighbor 1, ridge 0.03, in units of the residual variance), which fitted the sales far better than
treating each year's deviation as independent. Intervals are 90% posterior intervals.

Why: with 7 sales in an area's first year, one sale can move its 2019-20 to 2025-26 figure by 5-14 points. The random
walk uses every year's sales to pin down each year, so the figures are about three times more reproducible across
halves of the data, at the cost of pulling extreme areas towards the citywide trend.
Writes price_index_rw.json: neighborhoods, wards and citywide, for all homes, houses and condos.
"""
import os, json, math, collections
import numpy as np
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, "price_index.py")).read()
exec(_src[:_src.index('result = {"years": YEARS')])          # the same sales, filters and helpers as price_index.py

LAM0, LAMT, LAMS = 0.03, 50.0, 1.0
Y0, YN = YEARS[0], YEARS[-1]


def stb(s):
    return "unknown" if not s["st"] else "1" if s["st"] < 1.75 else "2" if s["st"] < 2.75 else "3+"


def sample(sub, min_hood=40):
    nh = collections.Counter(s["hood"] for s in sub)
    sub = [s for s in sub if nh[s["hood"]] >= min_hood]
    ncx = collections.Counter(s["cx"] for s in sub if s["cx"])
    return [s for s in sub if not s["cx"] or ncx[s["cx"]] >= 2]


def adjacency(areas, dist_m=120):
    """Areas are neighbors when some of their lots' centroids are within dist_m."""
    pts, hs = [], []
    for f in _G:
        g = f["geometry"]
        if not g: continue
        k = f'{f["properties"]["block"]}-{f["properties"]["lot"]}'
        h = areas(k)
        if not h: continue
        ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
        pts.append((sum(p[0] for p in ring) / len(ring) * 84300, sum(p[1] for p in ring) / len(ring) * 111000)); hs.append(h)
    adj = set()
    for i, j in cKDTree(pts).query_pairs(dist_m):
        if hs[i] != hs[j]: adj.add(tuple(sorted((hs[i], hs[j]))))
    return adj


def rw_fit(sub, adj):
    areas = sorted({s["hood"] for s in sub})
    T = YEARS[1:]
    cols = {}
    def c(name):
        if name not in cols: cols[name] = len(cols)
        return cols[name]
    for t in T: c(("city", t))
    for h in areas: c(("lvl", h))
    for h in areas:
        for t in T: c(("dev", h, t))
    n_dev0 = cols[("dev", areas[0], T[0])]
    REF = set()
    cc = collections.Counter((s["hood"], s["cx"]) for s in sub if s["cx"])
    for h in areas:
        cand = [(n_, cx) for (hh, cx), n_ in cc.items() if hh == h]
        if cand: REF.add(max(cand)[1])
    condo_areas = {s["hood"] for s in sub if s["cx"]}
    has_condo = bool(condo_areas)
    rows_ = []
    for s in sub:
        e = {c(("lvl", s["hood"])): 1.0}
        if s["fy"] != Y0: e[c(("city", s["fy"]))] = 1.0; e[c(("dev", s["hood"], s["fy"]))] = 1.0
        if s["seg"] == "house":
            if has_condo and s["hood"] in condo_areas: e[c("house:" + s["hood"])] = 1.0
            e[c("house:loglot")] = math.log(s["la"])
            if s["fam"] > 1: e[c(f"house:fam{s['fam']}")] = 1.0
            b = stb(s)
            if b != "2": e[c(f"house:stories:{b}")] = 1.0
            if s["cons"] != "frame": e[c(f"house:cons:{s['cons']}")] = 1.0
            a = age_band(s["yb"])
            if a != "1900-39": e[c(f"house:age:{a}")] = 1.0
        elif s["cx"] not in REF:
            e[c("cx:" + s["cx"])] = 1.0
        rows_.append(e)
    p = len(cols)
    X = np.zeros((len(sub), p)); y = np.array([math.log(s["p"]) for s in sub])
    for i, e in enumerate(rows_):
        for j, v in e.items(): X[i, j] = v
    # penalty (prior precision / residual variance) on the deviations
    P = np.zeros((p, p))
    dev = {(h, t): cols[("dev", h, t)] for h in areas for t in T}
    for j in dev.values(): P[j, j] += LAM0
    for h in areas:
        j0 = dev[(h, T[0])]; P[j0, j0] += LAMT
        for a, b in zip(T[:-1], T[1:]):
            ja, jb = dev[(h, a)], dev[(h, b)]
            P[ja, ja] += LAMT; P[jb, jb] += LAMT; P[ja, jb] -= LAMT; P[jb, ja] -= LAMT
    for h1, h2 in adj:
        if h1 in areas and h2 in areas:
            for t in T:
                ja, jb = dev[(h1, t)], dev[(h2, t)]
                P[ja, ja] += LAMS; P[jb, jb] += LAMS; P[ja, jb] -= LAMS; P[jb, ja] -= LAMS
    for j in range(p):
        if j < n_dev0 or j >= n_dev0 + len(dev): P[j, j] += 1e-6          # tiny ridge on the fixed terms
    A = X.T @ X + P
    Ainv = np.linalg.inv(A)
    beta = Ainv @ (X.T @ y)
    res = y - X @ beta
    edf = float(np.trace(Ainv @ (X.T @ X)))
    s2 = float(res @ res) / max(len(y) - edf, 1)
    V = s2 * Ainv
    hdiag = np.einsum("ij,jk,ik->i", X, Ainv, X)
    cnt = collections.Counter((s["hood"], s["fy"]) for s in sub)
    def contrast(h, t1):
        w = np.zeros(p)
        if t1 != Y0: w[cols[("city", t1)]] += 1; w[dev[(h, t1)]] += 1
        return w
    out = {}
    for h in areas:
        ser = []
        for t in YEARS:
            if cnt[(h, t)] < MIN_CELL or cnt[(h, Y0)] < MIN_BASE:
                ser.append(dict(year=t, n=cnt[(h, t)], idx=None)); continue
            w = contrast(h, t); d = float(w @ beta); se = math.sqrt(max(float(w @ V @ w), 0))
            ser.append(dict(year=t, n=cnt[(h, t)], idx=round(100 * math.exp(d), 1),
                            lo=round(100 * math.exp(d - 1.645 * se), 1), hi=round(100 * math.exp(d + 1.645 * se), 1)))
        chk = None
        if ser[-1].get("idx") is not None:
            w = contrast(h, YN); d = float(w @ beta)
            delta = (X @ (Ainv @ w)) * res / np.clip(1 - hdiag, 1e-6, None)
            mine = [i for i, s in enumerate(sub) if s["hood"] == h]
            one = max(abs(math.exp(d - delta[i]) - math.exp(d)) for i in mine) * 100
            cxn = collections.Counter(sub[i]["cx"] for i in mine if sub[i]["cx"])
            top = cxn.most_common(1)[0] if cxn else (None, 0)
            chk = dict(width=round(ser[-1]["hi"] - ser[-1]["lo"], 1), one_sale=round(one, 1), one_building=round(top[1] / len(mine), 3), building=top[0])
        out[h] = dict(n=sum(1 for s in sub if s["hood"] == h), series=ser, check=chk)
    city = []
    for t in YEARS:
        if t == Y0: city.append(dict(year=t, idx=100.0, lo=100.0, hi=100.0)); continue
        j = cols[("city", t)]; d = float(beta[j]); se = math.sqrt(float(V[j, j]))
        city.append(dict(year=t, idx=round(100 * math.exp(d), 1), lo=round(100 * math.exp(d - 1.645 * se), 1), hi=round(100 * math.exp(d + 1.645 * se), 1)))
    return out, city, len(sub)


ADJ_H = adjacency(hood)
result = {"years": YEARS, "labels": LABEL, "model": dict(lam0=LAM0, lamt=LAMT, lams=LAMS), "segments": {}}
for seg, sub0 in (("all", rows), ("house", [s for s in rows if s["seg"] == "house"]), ("condo", [s for s in rows if s["seg"] == "condo"])):
    sub = sample(sub0)
    hoods_, city, n = rw_fit(sub, ADJ_H)
    sub_w = sample([dict(s, hood="Ward " + s["ward"]) for s in sub0 if s.get("ward")])
    wards_, _, _ = rw_fit(sub_w, set())
    result["segments"][seg] = dict(hoods=hoods_, wards=wards_, city=city, info=dict(n=n))
    print(seg, n, "sales; city", city[-1]["idx"], "| wards", {w: v["series"][-1]["idx"] for w, v in wards_.items()})
json.dump(result, open(os.path.join(HERE, "price_index_rw.json"), "w"), indent=0)
