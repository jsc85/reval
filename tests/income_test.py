"""Income check for apartment buildings (analysis only).

Rent: Jersey City renter households in the Census Bureau's ACS microdata (PUMS, 1-year 2023 and 2024; PUMAs 00601 and
00602 = Jersey City North and South), contract rent in 2024 dollars, weighted mean by building size (5-9, 10-19,
20-49, 50+ homes) and age (before 1940, 1940-79, 1980-99, 2000 on).
Each apartment building's gross rent = homes x its class's monthly rent x 12. The sale price (moved to Jan 2026) divided
by that is its gross rent multiplier (GRM). If large and mid-size buildings sell at the same multiple of their rent as
the 185 smaller ones, the 13 / 10 sales are consistent with income; if not, they are unusual. Every large and mid-size
building is then valued at homes x rent x the multiplier of the smaller buildings, and the implied assessment ratio
compared with the one the model uses."""
import os, math, json, collections, csv
import numpy as np
import pandas as pd
V = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(V, "holdout.py")).read().split('if __name__ == "__main__":')[0])
d = NS["d"]; m = NS["model"]

# ---- rents: weighted mean monthly contract rents tabulated from the ACS microdata on Dec 8, 2026 (rent_table.json; 1-year
# 2023+2024 and 5-year 2019-2023). The microdata itself isn't kept here. Size-only means weight each age by its sample count.
_T = json.load(open(os.path.join(V, "rent_table.json")))["5y" if os.environ.get("PUMS_SET") == "5y" else "1y"]
tab = pd.DataFrame([dict(size=r["size"], age=r["age"], n=r["n"], rent=r["monthly_rent"]) for r in _T])
def age_b(y):
    return "before 1940" if y < 1940 else "1940-79" if y < 1980 else "1980-99" if y < 2000 else "2000 on"
size_only = {z: float(np.average(t.rent, weights=t.n)) for z, t in tab.groupby("size")}
RENT = {(r["size"], r["age"]): r["rent"] for _, r in tab.iterrows() if r["n"] >= 25}
def rent_of(homes, yr):
    sz = "5-9" if homes < 10 else "10-19" if homes < 20 else "20-49" if homes < 50 else "50+"
    try: yr = int(yr)
    except Exception: yr = None
    if yr and yr > 1800 and (sz, age_b(yr)) in RENT: return RENT[(sz, age_b(yr))]
    return size_only[sz]

def bldg(ks):
    ks = [k for k in ks if k in d]
    h = sum(max((d[k].get("homes") or 0), (d[k].get("homes_regular_v1") or 0)) for k in ks)
    yrs = [d[k].get("yr") for k in ks if str(d[k].get("yr") or "").isdigit() and int(d[k]["yr"]) > 1800]
    return h, (min(int(y) for y in yrs) if yrs else None)

# ---- sales
S = []
for s in GROUPS["apt"] + GROUPS["apt:l"]:
    h, yr = bldg(s["k"])
    if h < 5: continue
    gr = h * rent_of(h, yr) * 12
    S.append(dict(g=s["g"], homes=h, yr=yr, P=s["P"], ra=s["ra"], net=s["net"], grm=s["P"] / gr, rent=rent_of(h, yr)))
def band(h): return "5-9" if h < 10 else "10-24" if h < 25 else "25-99" if h < 100 else "100+"
OUT = {"rent_table": [dict(size=r["size"], age=r["age"], n=int(r["n"]), monthly_rent=round(r["rent"])) for _, r in tab.iterrows()],
       "grm_by_band": {}, "implied": {}}
for b in ("5-9", "10-24", "25-99", "100+"):
    v = [x for x in S if band(x["homes"]) == b]
    if v: OUT["grm_by_band"][b] = dict(n=len(v), median_grm=float(np.median([x["grm"] for x in v])), p25=float(np.percentile([x["grm"] for x in v], 25)),
                                       p75=float(np.percentile([x["grm"] for x in v], 75)), median_ratio=float(np.median([x["ra"] for x in v])),
                                       median_price_per_home=float(np.median([x["P"] / x["homes"] for x in v])))
GRM_SMALL = float(np.median([x["grm"] for x in S if x["homes"] < 25]))
OUT["grm_small"] = GRM_SMALL
# ---- every rated apartment lot: income value at the smaller buildings' multiplier, implied ratio
L = list(csv.DictReader(open(os.path.join(RES, "base", "reval_lots.csv"))))
for grp, lo, hi in (("apt", 25, 100), ("apt", 100, 10 ** 6), ("apt:l", 0, 10 ** 6), ("apt", 5, 25)):
    rows = []
    for l in L:
        if l["comp_group"] != grp: continue
        h, yr = bldg([l["block_lot"]])
        if not (lo <= h < hi) or h < 5: continue
        inc = h * rent_of(h, yr) * 12 * GRM_SMALL
        A = float(l["assessed_2026"] or 0)
        if A <= 0: continue
        rows.append(dict(A=A, inc=inc, model_V=float(l["est_market_jan2026"] or 0), model_r=float(l["lot_ratio"] or 0)))
    if not rows: continue
    nm = f"{grp} {lo}-{hi if hi < 10**6 else ''} homes"
    OUT["implied"][nm] = dict(lots=len(rows), income_ratio_valueweighted=sum(r["A"] for r in rows) / sum(r["inc"] for r in rows),
                              model_ratio_valueweighted=sum(r["A"] for r in rows) / sum(r["model_V"] for r in rows),
                              income_value_B=sum(r["inc"] for r in rows) / 1e9, model_value_B=sum(r["model_V"] for r in rows) / 1e9)
json.dump(OUT, open(os.path.join(RES, os.environ.get("INCOME_OUT", "income_out.json")), "w"), indent=1, default=float)
print(pd.DataFrame(OUT["rent_table"]).to_string())
print(json.dumps(OUT["grm_by_band"], indent=0, default=float))
print("GRM of buildings under 25 homes:", round(GRM_SMALL, 2))
print(json.dumps(OUT["implied"], indent=0, default=float))
