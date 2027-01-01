"""Neighborhood home price indexes from actual sales only (Nov 2026).

Sales: the State's SR-1A files, deeds July 2019 - June 2026, the sales the State marks usable (market sales), $100,000+,
duplicates across files dropped. Only the recorded sale price is used: no Zillow or other time adjustment, no estimated
market values, no assessments as controls.
Homes only (houses of 1-4 families and condo units); apartment buildings and commercial property sell too rarely for
a neighborhood series.

Index (hedonic, time dummies): log(price) on neighborhood x year terms plus controls for what is sold. The controls
are the property's recorded characteristics on the 2026 tax list, not values: the SR-1A files only carry living area
and year built from mid-2024 on, too late for a 2019-2026 series, and too few homes sold twice (905 pairs) for a
repeat-sales index by neighborhood.
  Houses: log lot area (parcel map), number of families (1-4), stories, construction (frame / brick / other) and year
          built band (tax list).
  Condo units: the complex itself (a fixed effect), so a year's change is measured within the same buildings; a new
          tower entering a neighborhood doesn't move its index by being new or fancy. Unit size isn't recorded.
Three fits: all homes (houses and condos together, each with its own controls and, since Dec 8, 2026, each neighborhood
with its own house-vs-condo level, sharing the neighborhood x year terms),
houses only, condos only. Index = 100 in the first year (July 2019 - June 2020), with 90% intervals (robust errors).
Years run July-June, the State's sales-file years: "2026" = July 2025 - June 2026.
Skipped: houses rebuilt or split around the sale (tax-list assessment now more than 50% off the one at sale, used only
as a test that the property is the same), multi-lot deeds, prices outside the 1st-99th percentile of their kind,
condo complexes with a single sale in the period (nothing to compare within).
Writes price_index.json (neighborhoods, citywide, and wards).
"""
import os, json, math, collections, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, "..", "")
CORE = os.path.join(HERE, "..", "core", "out")
SR = json.load(open(os.path.join(HERE, "sr1a_work", "jc_sales.json")))
D = json.load(open(os.path.join(CORE, "jc_modiv.json")))
LOT_HOOD = json.load(open(os.path.join(CORE, "lot_hood.json")))
REN = json.load(open(os.path.join(CORE, "hood_rename.json")))
_G = json.load(open(os.path.join(CORE, "lots.geojson")))["features"]
GEO = {f'{f["properties"]["block"]}-{f["properties"]["lot"]}': f["properties"].get("hood") for f in _G}
AREA = {f'{f["properties"]["block"]}-{f["properties"]["lot"]}': f["properties"].get("area_sqft") for f in _G}
import csv as _csv
WARD = {r["block_lot"]: r["ward"] for r in _csv.DictReader(open(os.path.join(CORE, "reval_lots.csv"))) if r["ward"]}   # the revaluation model's ward of each lot

def sr_key(r):
    b = str(int(r["block"])) if r["block"].isdigit() else r["block"]
    if r["bsuf"]: b += "." + r["bsuf"].lstrip(".")
    l = str(int(r["lot"])) if r["lot"].isdigit() else r["lot"].lstrip("0")
    if r["lsuf"]: l += "." + r["lsuf"].lstrip(".")
    return b + "-" + l
def hood(k):
    h = LOT_HOOD.get(k) or GEO.get(k)
    return REN.get(h, h) if h else None
def units(desc):
    m = re.search(r"(\d+)\s*U", desc or ""); return int(m.group(1)) if m else None
YEARS = list(range(2020, 2027))
MIN_CELL, MIN_BASE = 5, 7      # sales needed for a year to be shown, and in the first year for a neighborhood to be shown
LABEL = {y: f"Jul {y-1}–Jun {y}" for y in YEARS}

rows, seen, skip = [], set(), collections.Counter()
for r in SR:
    if r["un"] != "U" or r["ver"] < 100000 or not (len(r["deed"]) == 6 and r["deed"].isdigit()): continue
    yy, mm = 2000 + int(r["deed"][:2]), int(r["deed"][2:4])
    fy = yy + (1 if mm >= 7 else 0)
    if fy not in YEARS: continue
    sig = (r["block"], r["bsuf"], r["lot"], r["lsuf"], r["qual"], r["deed"], r["ver"])
    if sig in seen: continue
    seen.add(sig)
    if r["addl"] or r.get("addl_unknown"): skip["multi-lot deed"] += 1; continue
    k = sr_key(r); x = D.get(k)
    if not x or x["cls"] != "2": skip["not residential today"] += 1; continue
    h = hood(k)
    if not h: skip["no neighborhood"] += 1; continue
    q = r["qual"]
    yb = int(x["yr"]) if (x.get("yr") or "").isdigit() and 1800 <= int(x["yr"]) <= 2026 else None
    desc = (x.get("bdesc") or "").upper()
    if q.startswith("C"):
        seg = "condo"; fam = st_ = la = cons = None
    else:
        if q or x.get("quals"): skip["unit of a complex without a C qualifier"] += 1; continue
        seg = "house"
        cur, then = x.get("net") or 0, r["tot"]
        if not (then > 0 and 0.67 < cur / then < 1.5): skip["house: rebuilt or split since"] += 1; continue
        fam = units(desc) or 1
        if fam > 4: skip["house: 5+ homes"] += 1; continue
        la = AREA.get(k) or 0
        if not 500 <= la <= 20000: skip["house: lot area missing"] += 1; continue
        m_ = re.match(r"^(\d+(?:\.\d)?)\s*S", desc); st_ = float(m_.group(1)) if m_ else None
        cons = "brick" if re.search(r"(^|-)B(-|$)|BRICK", desc) and not re.search(r"B&F|BF|B\+F|F&B", desc) else "frame" if re.search(r"(^|-)F(-|$)|FD|FRAME", desc) else "other"
    rows.append(dict(seg=seg, hood=h, ward=WARD.get(k), fy=fy, p=r["ver"], yb=yb, fam=fam, st=st_, la=la, cons=cons,
                     cx=k if seg == "condo" else None, month=f"{yy}-{mm:02d}"))
# price trim, by segment
for seg in ("house", "condo"):
    v = np.array([s["p"] for s in rows if s["seg"] == seg]); lo, hi = np.percentile(v, [1, 99])
    n0 = len(rows); rows = [s for s in rows if s["seg"] != seg or lo <= s["p"] <= hi]; skip[f"{seg}: price outlier"] += n0 - len(rows)
print("sales used", len(rows), collections.Counter(s["seg"] for s in rows)); print("skipped", dict(skip))

def age_band(yb):
    if not yb: return "unknown"
    return "pre-1900" if yb < 1900 else "1900-39" if yb < 1940 else "1940-79" if yb < 1980 else "1980-2009" if yb < 2010 else "2010+"

def fit(sub, min_hood=40):
    hoods = sorted({s["hood"] for s in sub})
    nh = collections.Counter(s["hood"] for s in sub)
    hoods = [h for h in hoods if nh[h] >= min_hood]
    sub = [s for s in sub if s["hood"] in hoods]
    # columns: hood x year (full set, no intercept), then controls
    ht = {(h, y): i for i, (h, y) in enumerate((h, y) for h in hoods for y in YEARS)}
    cols = list(ht)
    ctrl = {}
    def c(name):
        if name not in ctrl: ctrl[name] = len(ht) + len(ctrl)
        return ctrl[name]
    # one reference complex per neighborhood (its most-sold), so the complex effects don't duplicate the neighborhood
    # x year terms
    _cc = collections.Counter((s["hood"], s["cx"]) for s in sub if s["cx"])
    REF = set()
    for h in hoods:
        cand = [(n_, cx) for (hh, cx), n_ in _cc.items() if hh == h]
        if cand: REF.add(max(cand)[1])
    FIRST_LVL = min((s["lvl"] for s in sub if s.get("lvl")), default=None)
    # Houses and condos share the area x year terms. Until Dec 8, 2026 the house-vs-condo price gap was one citywide
    # constant and each area's condo level was pinned to an arbitrary reference complex, so growth depended on which
    # complex was the reference (up to 23 points in Lafayette). Each area now has its own house level when the fit
    # includes condos, which makes the result independent of the reference complex.
    has_condo = any(s["cx"] for s in sub)
    condo_hoods = {s["hood"] for s in sub if s["cx"]}      # an area with no condos needs no house level (its cells are houses)
    entries = []
    for s in sub:
        e = {ht[(s["hood"], s["fy"])]: 1.0}
        if s.get("lvl") and s["seg"] == "house" and s["lvl"] != FIRST_LVL:
            e[c("lvl:" + s["lvl"])] = 1.0          # citywide fit only: neighborhood level for houses (condos have complexes)
        if s["seg"] == "house":
            if has_condo and s["hood"] in condo_hoods: e[c("house:" + s["hood"])] = 1.0   # Dec 8, 2026: each area's own house-vs-condo level
            elif not has_condo: e[c("house")] = 1.0
            e[c("house:loglot")] = math.log(s["la"])
            if s["fam"] > 1: e[c(f"house:fam{s['fam']}")] = 1.0
            stb = "unknown" if not s["st"] else "1" if s["st"] < 1.75 else "2" if s["st"] < 2.75 else "3+"
            if stb != "2": e[c(f"house:stories:{stb}")] = 1.0
            if s["cons"] != "frame": e[c(f"house:cons:{s['cons']}")] = 1.0
            a = age_band(s["yb"])
            if a != "1900-39": e[c(f"house:age:{a}")] = 1.0
        elif s["cx"] not in REF:
            e[c("cx:" + s["cx"])] = 1.0
        entries.append(e)
    # with condo complex effects present, the house dummy is free; in a houses-only fit it duplicates the
    # neighborhood x year terms, so drop it there
    if "house" in ctrl and not any(s["cx"] for s in sub):
        drop = ctrl.pop("house"); entries = [{(j if j < drop else j - 1): v for j, v in e.items() if j != drop} for e in entries]
        ctrl = {k_: (j if j < drop else j - 1) for k_, j in ctrl.items()}
    # complexes seen only once add nothing; their sale is then explained by its own effect: drop those sales
    ncx = collections.Counter(s["cx"] for s in sub if s["cx"])
    keep = [i for i, s in enumerate(sub) if not s["cx"] or ncx[s["cx"]] >= 2]
    sub = [sub[i] for i in keep]; entries = [entries[i] for i in keep]
    p = len(ht) + len(ctrl)
    X = np.zeros((len(sub), p)); y = np.array([math.log(s["p"]) for s in sub])
    for i, e in enumerate(entries):
        for j, v in e.items(): X[i, j] = v
    used = X.any(0); X = X[:, used]; idx = np.cumsum(used) - 1
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    XtX_inv = np.linalg.pinv(X.T @ X)
    meat = (X * res[:, None] ** 2).T @ X
    V = XtX_inv @ meat @ XtX_inv * len(y) / max(len(y) - X.shape[1], 1)
    out = {}
    cnt = collections.Counter((s["hood"], s["fy"]) for s in sub)
    for h in hoods:
        b0 = ht[(h, YEARS[0])]
        ser = []
        for yv in YEARS:
            j = ht[(h, yv)]
            if not used[j] or not used[b0] or cnt[(h, yv)] < MIN_CELL or cnt[(h, YEARS[0])] < MIN_BASE:
                ser.append(dict(year=yv, n=cnt[(h, yv)], idx=None)); continue
            a, b = idx[j], idx[b0]
            d = beta[a] - beta[b] if j != b0 else 0.0
            se = math.sqrt(max(V[a, a] + V[b, b] - 2 * V[a, b], 0)) if j != b0 else 0.0
            ser.append(dict(year=yv, n=cnt[(h, yv)], idx=round(100 * math.exp(d), 1),
                            lo=round(100 * math.exp(d - 1.645 * se), 1), hi=round(100 * math.exp(d + 1.645 * se), 1)))
        out[h] = ser
    # Dec 8, 2026: how much the latest growth figure rests on a few sales (shown as hatching on the map)
    hdiag = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    fragility = {}
    for h in hoods:
        last = out[h][-1]
        if last.get("idx") is None: continue
        w = np.zeros(X.shape[1]); w[idx[ht[(h, YEARS[-1])]]] += 1; w[idx[ht[(h, YEARS[0])]]] -= 1
        delta = (X @ (XtX_inv @ w)) * res / np.clip(1 - hdiag, 1e-6, None)
        d = math.log(last["idx"] / 100)
        mine = [i for i, s in enumerate(sub) if s["hood"] == h]
        one_sale = max(abs(math.exp(d - delta[i]) - math.exp(d)) for i in mine) * 100
        cxn = collections.Counter(sub[i]["cx"] for i in mine if sub[i]["cx"])
        top_cx, top_n = (cxn.most_common(1)[0] if cxn else (None, 0))
        fragility[h] = dict(width=round(last["hi"] - last["lo"], 1), one_sale=round(one_sale, 1),
                            one_building=round(top_n / len(mine), 3), building=top_cx)
    # citywide: the same model with one trend (all neighborhoods' levels kept as neighborhood effects)
    return out, sub, dict(n=len(sub), r2=round(1 - res.var() / y.var(), 3), fragility=fragility,
                          controls={k_: round(float(beta[idx[j]]), 3) for k_, j in ctrl.items() if not k_.startswith("cx:") and used[j]})

def fit_city(sub):
    """One citywide trend with neighborhood levels kept apart: log p ~ year + neighborhood + the same controls, so a
    year with more sales in pricier neighborhoods doesn't read as growth."""
    tmp = [dict(s, hood="Citywide", lvl=s["hood"]) for s in sub]
    return fit(tmp, min_hood=1)[0]["Citywide"]

result = {"years": YEARS, "labels": LABEL, "segments": {}}
for seg, sub in (("all", rows), ("house", [s for s in rows if s["seg"] == "house"]), ("condo", [s for s in rows if s["seg"] == "condo"])):
    ser, used_rows, info = fit(sub)
    city = fit_city(used_rows)
    nh = collections.Counter(s["hood"] for s in used_rows)
    frag = info.pop("fragility")
    result["segments"][seg] = dict(hoods={h: dict(n=nh[h], series=v, check=frag.get(h)) for h, v in ser.items()}, city=city, info=info)
    print(seg, info["n"], "sales,", len(ser), "neighborhoods; r2", info["r2"], info["controls"])
# the same indexes by ward, for the revaluation map's ward view (Nov 1)
for seg, sub in (("all", rows), ("house", [s for s in rows if s["seg"] == "house"]), ("condo", [s for s in rows if s["seg"] == "condo"])):
    sub_w = [dict(s, hood="Ward " + s["ward"]) for s in sub if s.get("ward")]
    ser, used_rows, info = fit(sub_w)
    nw = collections.Counter(s["hood"] for s in used_rows)
    frag = info.pop("fragility")
    result["segments"][seg]["wards"] = {h: dict(n=nw[h], series=v, check=frag.get(h)) for h, v in ser.items()}
    print(seg, "wards", {h: v[-1]["idx"] for h, v in ser.items()})
result["skipped"] = dict(skip); result["n_used"] = len(rows)
result["n_sales"] = collections.Counter(s["seg"] for s in rows)
json.dump(result, open(os.path.join(HERE, "price_index.json"), "w"), indent=0)
