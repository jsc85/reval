"""Thin groups: how much the large apartment and large commercial ratios (13 sales each) move everyone else's bills.

Every lot in those groups takes the median ratio of the group's 13 sales, so the group's market value scales with
1 / that median. Under a fixed levy an area's bill change becomes (1 + change) x (its share of market value now) /
(its share before) - 1, which this applies to the published lot values (analysis only).
Also tests a pooled alternative: one ratio-versus-size line fitted on all apartment sales (or all commercial sales),
so the largest buildings borrow from the 200-400 smaller sales instead of standing on 13."""
import os, csv, json, math, collections
import numpy as np
V = os.path.dirname(os.path.abspath(__file__)); RES = os.environ.get("VAL_RES", "/tmp/val")
BASE = os.environ.get("THIN_BASE", os.path.join(RES, "base"))
rng = np.random.default_rng(3)
L = list(csv.DictReader(open(os.path.join(BASE, "reval_lots.csv"))))
S = list(csv.DictReader(open(os.path.join(BASE, "reval_sales.csv"))))
for l in L:
    l["V"] = float(l["est_market_jan2026"] or 0); l["chg"] = float(l["bill_change_pct"] or 0) / 100 if l["bill_change_pct"] not in ("", None) else None
    l["A"] = float(l["assessed_2026"] or 0)
L = [l for l in L if l["V"] > 0 and l["chg"] is not None]
RES_TYPES = {t for t in {l["type"] for l in L} if not t.lower().startswith(("commercial", "vacant"))}
FIN = set(json.load(open(os.environ["MAYNARD_REVAL"] + "/reval/finished_2025_26.json")))   # left out of area figures, as on the map
def area_keys(l):
    if l["block_lot"] in FIN: return [("type", l["type"])]
    out = [("type", l["type"]), ("ward", l["ward"])]
    if l["type"] in RES_TYPES and l["neighborhood"]: out.append(("hood_res", l["neighborhood"]))
    return out
def area_changes(Vnew):
    """Area bill change under a fixed levy: (1 + chg) scaled by the area's change in value share."""
    T0 = sum(l["V"] for l in L); T1 = sum(Vnew)
    acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0])          # old bill-after, old V, new V  (bills ~ V)
    for l, v1 in zip(L, Vnew):
        bill_now = l["V"] / T0 / (1 + l["chg"])                     # relative current bill implied by the published change
        for a in area_keys(l):
            acc[a][0] += bill_now; acc[a][1] += l["V"] / T0; acc[a][2] += v1 / T1
    return {a: (v[2] / v[0] - 1) for a, v in acc.items()}
BASECHG = area_changes([l["V"] for l in L])

def scaled(fac):
    """fac: {group: factor on market value}."""
    return [l["V"] * fac.get(l["comp_group"], 1.0) for l in L]

ra = collections.defaultdict(list)
for s in S: ra[s["comp_group"]].append(float(s["ratio_jan2026"]))
m0 = {g: float(np.median(ra[g])) for g in ("apt:l", "com:l")}
OUT = {"n_sales": {g: len(ra[g]) for g in ("apt:l", "com:l")}, "median": m0,
       "group_value_share": {g: sum(l["V"] for l in L if l["comp_group"] == g) / sum(l["V"] for l in L) for g in ("apt:l", "com:l")}}

# 1. bootstrap the two medians together
draws = collections.defaultdict(list)
for b in range(2000):
    fac = {g: m0[g] / float(np.median(rng.choice(ra[g], len(ra[g])))) for g in m0}
    ch = area_changes(scaled(fac))
    for a, v in ch.items(): draws[a].append(v)
OUT["bootstrap"] = {f"{a[0]}:{a[1]}": dict(base=BASECHG[a], p5=float(np.percentile(v, 5)), p95=float(np.percentile(v, 95))) for a, v in draws.items()}
OUT["median_ci"] = {g: [float(np.percentile([np.median(rng.choice(ra[g], len(ra[g]))) for _ in range(2000)], q)) for q in (5, 95)] for g in m0}

# 2. pooled ratio-versus-size lines (log ratio on log assessment), fitted on every apartment / commercial sale
def pooled(groups, target):
    xs, ys = [], []
    for s in S:
        if s["comp_group"] in groups and float(s.get("assessed_at_sale") or 0) > 0:
            xs.append(math.log(float(s["assessed_at_sale"]))); ys.append(math.log(float(s["ratio_jan2026"])))
    xs, ys = np.array(xs), np.array(ys)
    X = np.c_[np.ones_like(xs), xs]; b, *_ = np.linalg.lstsq(X, ys, rcond=None)
    res = ys - X @ b; s2 = res @ res / (len(ys) - 2); cov = s2 * np.linalg.inv(X.T @ X)
    tl = [l for l in L if l["comp_group"] == target]
    # the group's value-weighted ratio implied by the line, vs the 13-sale median the model uses
    implied = [math.exp(b[0] + b[1] * math.log(l["A"])) for l in tl if l["A"] > 0]
    wts = [l["A"] for l in tl if l["A"] > 0]
    r_line = sum(wts) / sum(w / r for w, r in zip(wts, implied))
    # leave-one-out check on the 13 large sales: line fitted without the held-out sale
    big = [(math.log(float(s["assessed_at_sale"])), math.log(float(s["ratio_jan2026"]))) for s in S if s["comp_group"] == target and float(s.get("assessed_at_sale") or 0) > 0]
    err_line, err_med = [], []
    allpts = list(zip(xs, ys))
    for i, (x0, y0) in enumerate(big):
        keep = [p for p in allpts if not (abs(p[0] - x0) < 1e-12 and abs(p[1] - y0) < 1e-12)]
        Xk = np.c_[np.ones(len(keep)), [p[0] for p in keep]]; bk, *_ = np.linalg.lstsq(Xk, np.array([p[1] for p in keep]), rcond=None)
        err_line.append(y0 - (bk[0] + bk[1] * x0))
        err_med.append(y0 - math.log(np.median([math.exp(p[1]) for j, p in enumerate(big) if j != i])))
    return dict(n=len(ys), slope=float(b[1]), slope_se=float(math.sqrt(cov[1, 1])), r_line=r_line, r_median=m0[target],
                loo_mae_line=float(np.median(np.abs(err_line))) * 100, loo_mae_median=float(np.median(np.abs(err_med))) * 100,
                loo_bias_line=float(np.median(err_line)) * 100)
OUT["pooled"] = {"apt:l": pooled({"apt", "apt:l"}, "apt:l"), "com:l": pooled({"com:s", "com:m", "com:l"}, "com:l")}
fac = {g: OUT["pooled"][g]["r_median"] / OUT["pooled"][g]["r_line"] for g in ("apt:l", "com:l")}
pc = area_changes(scaled(fac))
OUT["pooled_effect"] = {f"{a[0]}:{a[1]}": dict(base=BASECHG[a], pooled=pc[a]) for a in pc}
json.dump(OUT, open(os.path.join(RES, "thin_out.json"), "w"), indent=1, default=float)
print(json.dumps({k: OUT[k] for k in ("n_sales", "median", "median_ci", "group_value_share", "pooled")}, indent=1, default=float))
for a in sorted(OUT["bootstrap"]):
    if a.startswith(("type", "ward")): v = OUT["bootstrap"][a]; print(f"{a:60s} {v['base']*100:+6.1f} [{v['p5']*100:+6.1f}, {v['p95']*100:+6.1f}]  pooled {OUT['pooled_effect'][a]['pooled']*100:+6.1f}")
