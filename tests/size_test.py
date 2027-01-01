"""Size effect within the comparable groups (analysis only).

The holdout test showed apartment and smaller commercial values are regressive (PRD 1.07-1.22): smaller properties
come out over-valued relative to larger ones, because the ratio rises with size and a small building takes the median
of neighbours that are mostly bigger (or the reverse). Size-adjusted comparables: each comparable's ratio is moved to
the subject's size, ratio_j x (A_subject / A_j) ^ b, before the median; b is the slope of log ratio on log assessment,
fitted on the training sales only (so the test is honest). Variants: b per group, b pooled across the apartment and
commercial groups, and b shrunk halfway to zero."""
import os, sys, math, json, collections
import numpy as np
from scipy.spatial import cKDTree
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "holdout.py")).read().split('if __name__ == "__main__":')[0])

def slope(ss):
    x = np.log([s["net"] for s in ss]); y = np.log([s["ra"] for s in ss])
    X = np.c_[np.ones_like(x), x]; b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b; se = math.sqrt(res @ res / (len(y) - 2) / ((x - x.mean()) ** 2).sum())
    return float(b[1]), se

def predict_size(g, bmode="group", shrink=1.0, K=25, MIN=8):
    ss = GROUPS[g]; out = np.zeros(len(ss)); R = RADIUS[g]
    for f in range(10):
        tr = [t for t in ss if t["fold"] != f]; te = [i for i, s in enumerate(ss) if s["fold"] == f]
        if not te: continue
        if bmode == "group": b = slope(tr)[0]
        else: b = slope([t for gg in bmode for t in GROUPS[gg] if t["fold"] != f])[0]
        b *= shrink
        cm_x = float(np.median([math.log(t["net"]) for t in tr]))
        cm = float(np.median([t["ra"] for t in tr]))
        tree = cKDTree(np.array([t["xy"] for t in tr]))
        dist, idx = tree.query(np.array([ss[i]["xy"] for i in te]), k=min(K, len(tr)))
        dist = np.atleast_2d(dist); idx = np.atleast_2d(idx)
        for row, i in enumerate(te):
            la = math.log(ss[i]["net"])
            near = [tr[j]["ra"] * math.exp(b * (la - math.log(tr[j]["net"]))) for d_, j in zip(dist[row], idx[row]) if d_ <= R]
            city = cm * math.exp(b * (la - cm_x))                    # the citywide median, moved to this size too
            if len(near) >= MIN: out[i] = float(np.median(near))
            else:
                w = len(near) / MIN; out[i] = (w * float(np.median(near)) if near else 0) + (1 - w) * city
    return out

OUT = {"slopes": {}, "holdout": {}}
for g in ("apt", "com:s", "com:m", "res", "condo"):
    b, se = slope(GROUPS[g]); OUT["slopes"][g] = dict(b=b, se=se, n=len(GROUPS[g]))
b, se = slope([t for g in ("apt", "com:s", "com:m") for t in GROUPS[g]]); OUT["slopes"]["apartments + commercial pooled"] = dict(b=b, se=se)
for g in ("apt", "com:s", "com:m", "res", "condo"):
    ss = GROUPS[g]; P = [s["P"] for s in ss]; A = [s["net"] for s in ss]
    res = {"current": iaao([s["ra"] / p for s, p in zip(ss, predict(g))], P, A),
           "size, own group's slope": iaao([s["ra"] / p for s, p in zip(ss, predict_size(g))], P, A),
           "size, slope shrunk halfway": iaao([s["ra"] / p for s, p in zip(ss, predict_size(g, shrink=0.5))], P, A)}
    if g in ("apt", "com:s", "com:m"):
        res["size, pooled apartment + commercial slope"] = iaao([s["ra"] / p for s, p in zip(ss, predict_size(g, bmode=("apt", "com:s", "com:m")))], P, A)
    OUT["holdout"][g] = res
json.dump(OUT, open(os.path.join(RES, "size_out.json"), "w"), indent=1, default=float)
print(json.dumps(OUT["slopes"], indent=0, default=float))
for g, r in OUT["holdout"].items():
    for nm, m in r.items():
        print(f"{g:6s} {nm:42s} COD {m['cod']:5.1f}  PRD {m['prd']:.3f}  PRB {m['prb']:+.3f}  median {m['median']:.3f}  within10 {m['within10']*100:3.0f}%")
