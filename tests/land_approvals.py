"""Do vacant lots with planning or zoning board cases sell at a different ratio from other vacant lots? (sales under $1M assessed)"""
import json, csv, os, numpy as np
W = os.environ["MAYNARD_REVAL"] + "/../"; RES = os.environ.get("VAL_RES", "/tmp/val")
keys = {k for f in ("buildout/pb_approvals.json", "buildout/zoning_board/zb_cases.json") for a in json.load(open(W + f)) for k in a.get("keys", [])}
S = [r for r in csv.DictReader(open(RES + "/base/reval_sales.csv")) if r["comp_group"] == "land"]
a = [float(r["ratio_jan2026"]) for r in S if r["block_lot"] in keys]; b = [float(r["ratio_jan2026"]) for r in S if r["block_lot"] not in keys]
rng = np.random.default_rng(1); d = [np.median(rng.choice(a, len(a))) - np.median(rng.choice(b, len(b))) for _ in range(5000)]
print("with a case", len(a), round(float(np.median(a)), 3), "| without", len(b), round(float(np.median(b)), 3), "| all", len(S), "| 90% range of the difference", np.percentile(d, [5, 95]).round(3))
