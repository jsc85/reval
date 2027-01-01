"""Size effect with size measures that don't come from the assessment (homes for apartment buildings, lot area x
stories for commercial), and the PRD that random error alone would produce (analysis only)."""
import os, math, json
import numpy as np
from scipy.spatial import cKDTree
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "holdout.py")).read().split('if __name__ == "__main__":')[0])
m = NS["model"]; d = NS["d"]
def size(s):
    ks = [k for k in s["k"] if k in m] or [k0(s)]
    if s["g"] in ("apt", "apt:l"):
        h = sum(max((d.get(k) or {}).get("homes") or 0, (d.get(k) or {}).get("homes_regular_v1") or 0) for k in ks)
        return h if h > 0 else None
    fa = sum((m.get(k) or {}).get("area_sqft") or 0 for k in ks) * max(max(((m.get(k) or {}).get("stories") or 0) for k in ks), 1)
    return fa if fa > 0 else None
for g in GROUPS:
    for s in GROUPS[g]: s["size"] = size(s)

def slope_x(ss):
    ss = [t for t in ss if t["size"]]
    x = np.log([t["size"] for t in ss]); y = np.log([t["ra"] for t in ss])
    X = np.c_[np.ones_like(x), x]; b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b; se = math.sqrt(res @ res / (len(y) - 2) / ((x - x.mean()) ** 2).sum())
    return float(b[1]), se, len(ss)

def predict_sz(g, shrink=1.0, K=25, MIN=8):
    ss = GROUPS[g]; out = np.zeros(len(ss)); R = RADIUS[g]
    for f in range(10):
        tr = [t for t in ss if t["fold"] != f]; te = [i for i, s in enumerate(ss) if s["fold"] == f]
        if not te: continue
        b = slope_x(tr)[0] * shrink
        trs = [t for t in tr if t["size"]]; cx = float(np.median([math.log(t["size"]) for t in trs])); cm = float(np.median([t["ra"] for t in tr]))
        tree = cKDTree(np.array([t["xy"] for t in tr]))
        dist, idx = tree.query(np.array([ss[i]["xy"] for i in te]), k=min(K, len(tr)))
        dist = np.atleast_2d(dist); idx = np.atleast_2d(idx)
        for row, i in enumerate(te):
            sz = ss[i]["size"]
            adj = lambda t: t["ra"] * (math.exp(b * (math.log(sz) - math.log(t["size"]))) if (sz and t["size"]) else 1.0)
            near = [adj(tr[j]) for d_, j in zip(dist[row], idx[row]) if d_ <= R]
            city = cm * (math.exp(b * (math.log(sz) - cx)) if sz else 1.0)
            if len(near) >= MIN: out[i] = float(np.median(near))
            else:
                w = len(near) / MIN; out[i] = (w * float(np.median(near)) if near else 0) + (1 - w) * city
    return out

OUT = {"noise_prd": {}, "slopes": {}, "holdout": {}}
for g in ("res", "condo", "apt", "com:s", "com:m"):
    ss = GROUPS[g]; q = np.array([s["ra"] / p for s, p in zip(ss, predict(g))])
    OUT["noise_prd"][g] = dict(observed_prd=iaao(q, [s["P"] for s in ss], [s["net"] for s in ss])["prd"], noise_only_prd=float(np.mean(q) * np.mean(1 / q)))
for g in ("apt", "com:s", "com:m"):
    b, se, n = slope_x(GROUPS[g]); OUT["slopes"][g] = dict(b=b, se=se, n_with_size=n, n=len(GROUPS[g]))
    ss = GROUPS[g]; P = [s["P"] for s in ss]; A = [s["net"] for s in ss]
    OUT["holdout"][g] = {"current": iaao([s["ra"] / p for s, p in zip(ss, predict(g))], P, A),
                         "size (homes / floor area)": iaao([s["ra"] / p for s, p in zip(ss, predict_sz(g))], P, A),
                         "size, shrunk halfway": iaao([s["ra"] / p for s, p in zip(ss, predict_sz(g, 0.5))], P, A)}
json.dump(OUT, open(os.path.join(RES, "size2_out.json"), "w"), indent=1, default=float)
for g, v in OUT["noise_prd"].items(): print(f"{g:6s} PRD observed {v['observed_prd']:.3f}  from random error alone {v['noise_only_prd']:.3f}")
print(json.dumps(OUT["slopes"], default=float))
for g, r in OUT["holdout"].items():
    for nm, mm in r.items(): print(f"{g:6s} {nm:28s} COD {mm['cod']:5.1f} PRD {mm['prd']:.3f} PRB {mm['prb']:+.3f} within10 {mm['within10']*100:3.0f}%")
