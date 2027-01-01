"""Price-trend inputs for reval.py (optional rebuild; zhvi_jc.json and zip_labels.json are included).

1. zhvi_jc.json: Zillow Home Value Index by ZIP (middle tier, all homes, smoothed, seasonally adjusted, monthly) for the
   Jersey City ZIPs, from Zillow's research download Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
   (https://www.zillow.com/research/data/, "ZHVI All Homes (SFR, Condo/Co-op) Time Series, Mid-Tier, ZIP Code").
2. zip_labels.json: [lon * 0.7577, lat, ZIP] for owner-occupied lots (the owner's mailing address is the lot's own
   address, so its mailing ZIP is the lot's ZIP). reval.py gives every other lot the most common ZIP of its 15 nearest
   such lots.

Usage: python3 zhvi_prep.py path/to/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
"""
import os, csv, json, re, sys

W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")
src = sys.argv[1]
rows = []
for r in csv.DictReader(open(src, newline="")):
    if r["State"] == "NJ" and r["City"] == "Jersey City":
        rows.append(dict(name=r["RegionName"].zfill(5),
                         series={k: float(v) for k, v in r.items() if re.match(r"\d{4}-\d\d-\d\d$", k) and v}))
json.dump(dict(zip=rows, hood=[]), open(W + "reval/zhvi_jc.json", "w"))
print("ZHVI series:", ", ".join(x["name"] for x in rows))

d = json.load(open(W + "core/out/jc_modiv.json"))
model = {f"{x['block']}-{x['lot']}": x for x in json.load(open(W + "model.json")) if x.get("lon")}
tok = lambda s: re.findall(r"[A-Z0-9]+", (s or "").upper())
lab = []
for k, r in d.items():
    x = model.get(k); z = (r.get("zip") or "")[:5]
    # owner-occupied: Jersey City mailing ZIP and the mailing street starts with the lot's own house number and street
    if x and z.startswith("073") and tok(r.get("loc"))[:2] == tok(r.get("street"))[:2]:
        lab.append([x["lon"] * 0.7577, x["lat"], z])
json.dump(lab, open(W + "reval/zip_labels.json", "w"))
print(len(lab), "owner-occupied lots labelled")
