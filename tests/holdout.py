"""Holdout tests of the reval's comparable-sales ratio method (analysis only).

Each sale is predicted from other sales only, with every sale on the same tax block held out (blocked 10-fold
cross-validation; the thin citywide groups use leave-one-out), exactly as an unsold lot would be valued: the median
time-adjusted ratio of its K nearest same-group sales within the radius, blended with the group's citywide median
when fewer than MIN are found. Predicted value / price = actual ratio / predicted ratio. Reported with the IAAO
measures: COD (uniformity), PRD and PRB (whether high- and low-value property is treated alike)."""
import os, sys, math, json, collections, io, contextlib, time
import numpy as np
from scipy.spatial import cKDTree
V = os.path.dirname(os.path.abspath(__file__)); RES = os.environ.get("VAL_RES", "/tmp/val")
src = open(os.path.join(V, "reval_x.py")).read()
NS = {"__name__": "reval_x", "__file__": os.environ["MAYNARD_REVAL"] + "/reval/reval.py"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src[:src.index("# ---- local ratios")], NS)
sales = [s for s in NS["sales"] if not s.get("own_only")]   # every comparable the model uses; sales that set only their own lots left out
xy = NS["xy"]
RADIUS = {"land": 2500, "land:l": 1e9, "res": 1200, "apt": 1200, "apt:l": 1e9, "condo": 1200, "com:s": 1200, "com:m": 2500, "com:l": 1e9}
LOT_HOOD = json.load(open(os.environ["MAYNARD_REVAL"] + "/reval/lot_hood.json"))
rng = np.random.default_rng(42)

def k0(s): return (s.get("lk") or (s["k"][0] if s["k"] else None, ""))[0]
def block(s): return (k0(s) or "?").split("-")[0]
for s in sales:
    s["P"] = s["net"] / s["ra"]; s["hood"] = LOT_HOOD.get(k0(s), "")
    s["xy"] = xy(s["x"], s["y"])
blocks = sorted({block(s) for s in sales}); fold_of = {b: i for b, i in zip(blocks, rng.permutation(len(blocks)) % 10)}
for s in sales: s["fold"] = fold_of[block(s)]
GROUPS = collections.defaultdict(list)
for s in sales: GROUPS[s["g"]].append(s)
THIN = {"apt:l", "com:l", "land:l"}

def predict(g, K=25, rad=1.0, MIN=8, train_filter=None):
    """Predicted ratio for every sale of group g, from training sales only."""
    ss = GROUPS[g]; out = np.zeros(len(ss))
    R = RADIUS[g] * (rad if RADIUS[g] < 1e8 else 1)
    if g in THIN:                                                 # leave one out
        for i, s in enumerate(ss):
            other = [t["ra"] for j, t in enumerate(ss) if j != i]
            out[i] = float(np.median(other))
        return out
    for f in range(10):
        tr = [t for t in ss if t["fold"] != f]; te = [i for i, s in enumerate(ss) if s["fold"] == f]
        if not te: continue
        cm = float(np.median([t["ra"] for t in tr]))
        tree = cKDTree(np.array([t["xy"] for t in tr]))
        dist, idx = tree.query(np.array([ss[i]["xy"] for i in te]), k=min(K, len(tr)))
        dist = np.atleast_2d(dist); idx = np.atleast_2d(idx)
        if dist.shape[0] != len(te): dist, idx = dist.T, idx.T
        for row, i in enumerate(te):
            near = [tr[j]["ra"] for d_, j in zip(dist[row], idx[row]) if d_ <= R]
            if len(near) >= MIN: out[i] = float(np.median(near))
            else:
                w = len(near) / MIN; out[i] = (w * float(np.median(near)) if near else 0) + (1 - w) * cm
    return out

def iaao(q, P, A):
    """q = predicted value / price. COD, PRD, PRB, median, and mean absolute error."""
    q = np.asarray(q); P = np.asarray(P); A = np.asarray(A)
    med = float(np.median(q)); cod = 100 * float(np.mean(np.abs(q - med))) / med
    Vhat = q * P
    prd = float(np.mean(q)) / (Vhat.sum() / P.sum())
    proxy = np.log2(0.5 * Vhat / med + 0.5 * P)
    X = np.c_[proxy - proxy.mean(), np.ones_like(proxy)]
    prb = float(np.linalg.lstsq(X, (q - med) / med, rcond=None)[0][0]) if len(q) > 5 else float("nan")
    return dict(n=len(q), median=med, cod=cod, prd=prd, prb=prb, mae=float(np.median(np.abs(np.log(q)))) * 100,
                within10=float(np.mean(np.abs(np.log(q)) < math.log(1.1))))

if __name__ == "__main__":
    T0 = time.time()
    OUT = {"base": {}, "by_ward": {}, "by_tier": {}, "variants": {}, "condo_complex": {}, "own_weight": {}, "tiers": {}}
    pred = {g: predict(g) for g in GROUPS}
    for g, ss in GROUPS.items():
        q = [s["ra"] / p for s, p in zip(ss, pred[g])]
        OUT["base"][g] = iaao(q, [s["P"] for s in ss], [s["net"] for s in ss])
    # all homes together, by ward and by price fifth
    hs = [(s, p) for g in ("res", "condo") for s, p in zip(GROUPS[g], pred[g])]
    q = np.array([s["ra"] / p for s, p in hs]); P = np.array([s["P"] for s, _ in hs]); A = np.array([s["net"] for s, _ in hs])
    OUT["base"]["homes (houses + condo units)"] = iaao(q, P, A)
    wards = [(NS["model"].get(k0(s)) or {}).get("ward") or "?" for s, _ in hs]
    for w in sorted(set(wards)):
        m = np.array([x == w for x in wards]); OUT["by_ward"][w] = iaao(q[m], P[m], A[m])
    # fifths of value, by the IAAO proxy (average of price and predicted value), so sorting doesn't build in a pattern
    proxy = 0.5 * P + 0.5 * q * P / float(np.median(q))
    cuts = np.percentile(proxy, [20, 40, 60, 80]); tier = np.digitize(proxy, cuts)
    for t in range(5):
        m = tier == t; OUT["by_tier"][f"value fifth {t+1} (${proxy[m].min()/1e3:.0f}k-${proxy[m].max()/1e3:.0f}k)"] = iaao(q[m], P[m], A[m])
    print(f"[{time.time()-T0:.0f}s] base done", flush=True)
    # hand-set rules
    for nm, kw in [("K=10", dict(K=10)), ("K=15", dict(K=15)), ("K=40", dict(K=40)), ("K=60", dict(K=60)), ("K=100", dict(K=100)),
                   ("radius x0.5", dict(rad=0.5)), ("radius x2", dict(rad=2.0)), ("min comps 4", dict(MIN=4)), ("min comps 15", dict(MIN=15))]:
        res_ = {}
        for g in ("res", "condo", "apt", "com:s", "com:m", "land"):
            p_ = predict(g, **kw); ss = GROUPS[g]
            res_[g] = iaao([s["ra"] / p for s, p in zip(ss, p_)], [s["P"] for s in ss], [s["net"] for s in ss])
        OUT["variants"][nm] = res_
    print(f"[{time.time()-T0:.0f}s] variants done", flush=True)
    # condo complexes: a unit predicted from its complex's other unit sales, weighted n / (n + c), plus its neighbors
    ss = GROUPS["condo"]; byc = collections.defaultdict(list)
    for i, s in enumerate(ss): byc[k0(s)].append(i)
    for c in (0, 1, 3, 10, 1e9):
        q = []
        for i, s in enumerate(ss):
            oth = [ss[j]["ra"] for j in byc[k0(s)] if j != i]
            loc = pred["condo"][i]
            if oth and c < 1e9: w = len(oth) / (len(oth) + c); r = w * float(np.median(oth)) + (1 - w) * loc
            else: r = loc
            q.append(s["ra"] / r)
        OUT["condo_complex"][f"c={c:g}" if c < 1e9 else "neighbors only"] = iaao(q, [s["P"] for s in ss], [s["net"] for s in ss])
    # own-sale weight: lots that sold twice; the later sale predicted from the earlier one and the neighbors
    by_lot = collections.defaultdict(list)
    for g in ("res", "condo", "apt"):
        for i, s in enumerate(GROUPS[g]):
            if s.get("lk"): by_lot[(g, s["lk"])].append((s["t"], i))
    pairs = []
    for (g, lk), v in by_lot.items():
        if len(v) >= 2:
            v.sort(); (t0, i0), (t1, i1) = v[-2], v[-1]
            if t1 - t0 >= 6: pairs.append((GROUPS[g][i0]["ra"], GROUPS[g][i1]["ra"], pred[g][i1], GROUPS[g][i1]["P"], GROUPS[g][i1]["net"]))
    for w in (0, 0.25, 0.5, 0.75, 1.0):
        q = [b / (w * a + (1 - w) * p) for a, b, p, _, _ in pairs]
        OUT["own_weight"][f"own {w:.2f}"] = iaao(q, [x[3] for x in pairs], [x[4] for x in pairs])
    OUT["own_weight_n"] = len(pairs)
    # value tiers (houses in the tier neighborhoods): with and without the tilt
    d = NS["d"]; medA = {}
    for k, h in LOT_HOOD.items():
        r = d.get(k)
        if r and r.get("cls") == "2" and (r.get("net") or 0) > 0: medA.setdefault(h, []).append(r["net"])
    medA = {h: float(np.median(v)) for h, v in medA.items()}
    # tier slopes from the sales, as reval.py computes them
    TIER_B, TIER_X = {}, {}
    _hs = collections.defaultdict(list)
    for s_ in GROUPS["res"]:
        if s_["hood"]: _hs[s_["hood"]].append(s_)
    for hd, ss_ in _hs.items():
        if len(ss_) < 30: continue
        mr = float(np.median([s_["ra"] for s_ in ss_]))
        v = np.array([0.5 * (s_["net"] / mr) + 0.5 * (s_["net"] / s_["ra"]) for s_ in ss_])
        xv = np.log2(v / np.median(v)); yv = np.log(np.array([s_["ra"] for s_ in ss_]) / mr)
        A_ = np.c_[xv, np.ones_like(xv)]; coef, res_, *_ = np.linalg.lstsq(A_, yv, rcond=None)
        sig2 = float(res_[0]) / (len(xv) - 2) if len(res_) else float(np.var(yv)); se = math.sqrt(sig2 / max(((xv - xv.mean()) ** 2).sum(), 1e-9))
        if abs(coef[0] / se) >= 2.0:
            TIER_B[hd] = max(-0.3, min(0.3, float(coef[0]) * len(ss_) / (len(ss_) + 50)))
            TIER_X[hd] = (float(np.percentile(xv, 2.5)), float(np.percentile(xv, 97.5)))
    idx_t = [i for i, s in enumerate(GROUPS["res"]) if s["hood"] in TIER_B and s["hood"] in medA]
    for nm, on in (("without tiers", False), ("with tiers", True)):
        q = []
        for i in idx_t:
            s = GROUPS["res"][i]; r = pred["res"][i]
            if on:
                lo_, hi_ = TIER_X[s["hood"]]; r = r * 2 ** (TIER_B[s["hood"]] * min(max(math.log2(s["net"] / medA[s["hood"]]), lo_), hi_))
            q.append(s["ra"] / r)
        OUT["tiers"][nm] = iaao(q, [GROUPS["res"][i]["P"] for i in idx_t], [GROUPS["res"][i]["net"] for i in idx_t])
    OUT["tiers"]["neighborhoods"] = TIER_B
    json.dump(OUT, open(os.path.join(RES, "holdout_out.json"), "w"), indent=1, default=float)
    print(f"[{time.time()-T0:.0f}s] done")
