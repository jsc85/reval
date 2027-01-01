"""Print the methodology's sensitivity table (group what-ifs) and headline shares from the current reval_lots.csv. Usage: python3 tests/sensitivity_table.py"""
import csv, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
F = lambda x: float(x or 0)
R = [r for r in csv.DictReader(open("reval/reval_lots.csv")) if r["status"] == "rated"]
fam = lambda r: {"Ho": "Houses", "Co": "Condos" if "ondo" in r["type"] else "Commercial", "Ap": "Apartments", "Va": "Vacant land"}[r["type"][:2]]
cases = [("Base", {}), ("Large commercial worth 20% less", {"com:l": -.2}), ("Large commercial worth 20% more", {"com:l": .2}), ("Apartment towers worth 15% less", {"apt:l": -.15}),
         ("Apartment towers worth 15% more", {"apt:l": .15}), ("Condos worth 10% less", {"condo": -.1}), ("Houses worth 5% more", {"res": .05}), ("Large land worth 25% less", {"land:l": -.25}), ("Large land worth 25% more", {"land:l": .25})]
for n, a in cases:
    m = [F(r["est_market_jan2026"]) * (1 + a.get(r["comp_group"], 0)) for r in R]; N = [F(r["assessed_before_reval"]) for r in R]; t = sum(N) / sum(m); g = {}
    for r, v, x in zip(R, m, N): d = g.setdefault(fam(r), [0, 0]); d[0] += v; d[1] += x
    print("| " + n + " | " + " | ".join(f"{100 * (g[k][0] * t / g[k][1] - 1):+.1f}%".replace("-", "−") for k in ("Houses", "Condos", "Apartments", "Commercial", "Vacant land")) + " |")
