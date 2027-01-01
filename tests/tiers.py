"""Value tiers: each fifth's median bill change without -> with the tilt, for the neighborhoods in the summary (needs base and runs/no_tiers)."""
import csv, json, os, statistics as st
RES = os.environ.get("VAL_RES", "/tmp/val")
def L(p): return {r["block_lot"]: r for r in csv.DictReader(open(p)) if r["type"] == "House (1-4 family)" and r["comp_group"] == "res"}
A, B = L(RES + "/runs/no_tiers/reval_lots.csv"), L(RES + "/base/reval_lots.csv")
for h, b in sorted(json.load(open(RES + "/base/reval_data.json"))["summary"]["value_tier_b"].items(), key=lambda x: x[1]):
    k = sorted((k for k in B if B[k]["neighborhood"] == h), key=lambda k: float(B[k]["assessed_2026"])); n = len(k)
    f = [k[i * n // 5:(i + 1) * n // 5] for i in range(5)]; m = lambda X, ks: st.median(float(X[x]["bill_change_pct"]) for x in ks)
    print(f"| {h} | {b:+.2f} | " + " | ".join(f"{m(A, f[i]):+.0f}% → {m(B, f[i]):+.0f}%" for i in (0, 2, 4)) + " |")
