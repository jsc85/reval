"""Value every house and condo lot with the Gaussian-process ratio surface and recompute area bill changes under a
fixed levy (post-hoc on the published lot values; everything else as published). Analysis only."""
import os, sys, math, json, csv, collections
import numpy as np
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "gp.py")).read().split("OUT = {")[0])          # data, kernel, fit, gp_predict
exec(open(os.path.join(V, "thin.py")).read().split("# 1. bootstrap")[0])  # L, area_changes, BASECHG
HOUSE_ARD = os.environ.get("GP_HOUSE_ARD", "1") == "1"
model = NS["model"]
new_V = [l["V"] for l in L]
for g, ard in (("res", HOUSE_ARD), ("condo", False)):          # condo lots carry whole-complex assessments: location only
    ss = GROUPS[g]; y = np.log([s["ra"] for s in ss]); X = feats(ss, ard)
    mdl = fit(X, y, ard)
    idx = [i for i, l in enumerate(L) if l["comp_group"] == g and l["block_lot"] in model and float(l["lot_ratio"] or 0) > 0]
    pts = []
    for i in idx:
        m = model[L[i]["block_lot"]]; p = list(xy(m["lon"], m["lat"]))
        pts.append([p[0] / 1000, p[1] / 1000] + ([math.log2(max(L[i]["A"], 1))] if ard else []))
    Xs = np.array(pts); mu = np.zeros(len(idx))
    for a in range(0, len(idx), 3000):
        mu[a:a + 3000], _ = gp_predict(mdl, X, y, Xs[a:a + 3000])
    for i, m_ in zip(idx, mu):
        new_V[i] = L[i]["V"] * float(L[i]["lot_ratio"]) / math.exp(m_)
    print(g, "lots", len(idx), "median ratio change", float(np.median([float(L[i]["lot_ratio"]) / math.exp(m_) for i, m_ in zip(idx, mu)])))
ch = area_changes(new_V)
E = [-.5, -.4, -.3, -.25, -.2, -.15, -.1, -.05, -.025, .025, .05, .1, .15, .2, .25, .3, .4, .5]
band = lambda x: sum(1 for e in E if x >= e)
OUT = {f"{a[0]}:{a[1]}": dict(base=BASECHG[a], gp=ch[a]) for a in ch}
hood = {a: v for a, v in OUT.items() if a.startswith("hood_res:")}
OUT["_summary"] = dict(hood_mean_abs=float(np.mean([abs(v["gp"] - v["base"]) for v in hood.values()])),
                       hood_color_changes=sum(1 for v in hood.values() if band(v["gp"]) != band(v["base"])), n_hoods=len(hood),
                       biggest=sorted(((v["gp"] - v["base"], a) for a, v in hood.items()), key=lambda t: -abs(t[0]))[:8])
json.dump(OUT, open(os.path.join(os.environ.get("VAL_RES", "/tmp/val"), os.environ.get("GP_OUT", "gp_areas_out.json")), "w"), indent=1, default=float)
for a in sorted(OUT):
    if a.startswith(("type", "ward")): print(f"{a:44s} {OUT[a]['base']*100:+6.1f} -> {OUT[a]['gp']*100:+6.1f}")
print(OUT["_summary"])
