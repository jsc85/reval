"""Bill effects of valuing apartment buildings by income (homes x Census rent x a price-to-rent multiple)."""
import os, json, math, collections
import numpy as np
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "income_test.py")).read().split("# ---- sales")[0])      # rents, bldg(), rent_of()
exec(open(os.path.join(V, "thin.py")).read().split("# 1. bootstrap")[0])           # L, area_changes, BASECHG
inc = json.load(open(os.path.join(RES, os.environ.get("INCOME_OUT", "income_out.json"))))
G = {b: v["median_grm"] for b, v in inc["grm_by_band"].items()}; GS = inc["grm_small"]
def band(h): return "5-9" if h < 10 else "10-24" if h < 25 else "25-99" if h < 100 else "100+"
lot = []
for l in L:
    if l["comp_group"] not in ("apt", "apt:l"): lot.append(None); continue
    h, yr = bldg([l["block_lot"]])
    if h < 5 or l["A"] <= 0: lot.append(None); continue
    lot.append((h, yr, h * rent_of(h, yr) * 12))
def scenario(which, mult):
    """which: set of (group, band) whose lots are re-valued; the group's value is scaled to its income total."""
    tot_m = collections.Counter(); tot_i = collections.Counter()
    for l, x in zip(L, lot):
        if x is None: continue
        key = (l["comp_group"], band(x[0]))
        if key in which:
            tot_m[key] += l["V"]; tot_i[key] += x[2] * (G[band(x[0])] if mult == "own" else GS)
    fac = {k: tot_i[k] / tot_m[k] for k in tot_m}
    newV = [l["V"] * (fac.get((l["comp_group"], band(x[0])), 1.0) if x else 1.0) for l, x in zip(L, lot)]
    return fac, area_changes(newV)
OUT = {}
for nm, which in (("25-99-home buildings", {("apt", "25-99")}),
                  ("large buildings (100+ homes, large group)", {("apt:l", "100+"), ("apt:l", "25-99")}),
                  ("both", {("apt", "25-99"), ("apt:l", "100+"), ("apt:l", "25-99")})):
    for mult in ("small", "own"):
        fac, ch = scenario(which, mult)
        OUT[f"{nm} | multiple: {'smaller buildings 10.8' if mult == 'small' else 'own size band'}"] = dict(
            value_factor={f"{a}/{b}": round(v, 3) for (a, b), v in fac.items()},
            changes={f"{a[0]}:{a[1]}": ch[a] for a in ch if a[0] in ("type", "ward")})
json.dump(OUT, open(os.path.join(RES, os.environ.get("INCOME_OUT", "income_out.json").replace("income_out", "income_effect_out")), "w"), indent=1, default=float)
keys = ["type:House (1-4 family)", "type:Condo building", "type:Apartment building", "type:Commercial / industrial"] + [f"ward:{w}" for w in "ABCDEF"]
print(f"{'':78s}" + "".join(f"{k.split(':')[1][:9]:>10s}" for k in keys))
print(f"{'published':78s}" + "".join(f"{BASECHG[tuple(k.split(':',1))]*100:+10.1f}" for k in keys))
for nm, v in OUT.items():
    print(f"{nm:78s}" + "".join(f"{v['changes'][k]*100:+10.1f}" for k in keys), v["value_factor"])
