"""All apartment buildings as one size-adjusted group (removes the cliff between the regular and large groups)."""
import os, math, json
import numpy as np
from scipy.spatial import cKDTree
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "size_test2.py")).read().split("OUT = {")[0])
ALL = GROUPS["apt"] + GROUPS["apt:l"]
for s in ALL: s["is_large"] = s["g"] == "apt:l"
# current predictions: regular apartments from neighbours (blocked folds), large ones from the other 12 large sales
cur = {id(s): p for s, p in zip(GROUPS["apt"], predict("apt"))}
cur.update({id(s): p for s, p in zip(GROUPS["apt:l"], predict("apt:l"))})
def fit_slope(ss):
    ss = [t for t in ss if t["size"]]; x = np.log([t["size"] for t in ss]); y = np.log([t["ra"] for t in ss])
    X = np.c_[np.ones_like(x), x, x ** 2]; b, *_ = np.linalg.lstsq(X, y, rcond=None); return b
OUT = {}
res = {}
for shape in ("linear", "quadratic"):
    pred = {}
    for f in range(10):
        tr = [t for t in ALL if t["fold"] != f]; te = [t for t in ALL if t["fold"] == f]
        if not te: continue
        trs = [t for t in tr if t["size"]]
        x = np.log([t["size"] for t in trs]); y = np.log([t["ra"] for t in trs])
        if shape == "linear": X = np.c_[np.ones_like(x), x]
        else: X = np.c_[np.ones_like(x), x, x ** 2]
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        def curve(z): return b[0] + b[1] * z + (b[2] * z * z if shape == "quadratic" else 0)
        tree = cKDTree(np.array([t["xy"] for t in tr]))
        for s in te:
            if not s["size"]: pred[id(s)] = float(np.median([t["ra"] for t in tr])); continue
            z = math.log(s["size"])
            dist, idx = tree.query(s["xy"], k=min(25, len(tr)))
            near = [tr[j]["ra"] * math.exp(curve(z) - curve(math.log(tr[j]["size"]))) for d_, j in zip(np.atleast_1d(dist), np.atleast_1d(idx)) if d_ <= 1200 and tr[j]["size"]]
            city = math.exp(curve(z) + float(np.median(y - np.array([curve(v) for v in x]))))
            if len(near) >= 8: pred[id(s)] = float(np.median(near))
            else: w = len(near) / 8; pred[id(s)] = (w * float(np.median(near)) if near else 0) + (1 - w) * city
    res[shape] = pred
for nm, P_ in (("current (two groups)", cur), ("one group, linear size curve", res["linear"]), ("one group, curved size curve", res["quadratic"])):
    for sub_nm, sub in (("all apartment sales", ALL), ("large ones only", [s for s in ALL if s["is_large"]])):
        q = [s["ra"] / P_[id(s)] for s in sub]
        OUT[f"{nm} | {sub_nm}"] = iaao(q, [s["P"] for s in sub], [s["net"] for s in sub])
b = fit_slope(ALL)
OUT["curve_all"] = dict(b0=float(b[0]), b1=float(b[1]), b2=float(b[2]))
# ratio by size band, raw
bands = [(5, 10), (10, 25), (25, 50), (50, 100), (100, 10000)]
OUT["ratio_by_homes"] = {f"{a}-{c-1}": dict(n=len(v), median_ratio=float(np.median(v))) for a, c in bands for v in [[s["ra"] for s in ALL if s["size"] and a <= s["size"] < c]] if v}
json.dump(OUT, open(os.path.join(RES, "size3_out.json"), "w"), indent=1, default=float)
for k, m_ in OUT.items():
    if isinstance(m_, dict) and "cod" in m_: print(f"{k:62s} n={m_['n']:3d} COD {m_['cod']:5.1f} PRD {m_['prd']:.3f} PRB {m_['prb']:+.3f} within10 {m_['within10']*100:3.0f}%")
print(OUT["ratio_by_homes"])
