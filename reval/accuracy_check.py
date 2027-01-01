"""How the model's estimates fared against sales it hadn't seen: the map's estimates from before the Dec 22, 2026 county
sales were added, compared with those sales, each price moved back to January 2026 the way the model moves its own.
Usage: python3 accuracy_check.py LOTS_BEFORE.csv"""
import csv, json, sys, collections, statistics as st, pickle, math, os
H = os.path.dirname(os.path.abspath(__file__))
B = {r["block_lot"]: r for r in csv.DictReader(open(sys.argv[1]))}
CS = json.load(open(H + "/county_sales.json"))["sales"]; used = json.load(open(H + "/county_used.json"))
ZH = {x["name"]: {m[:7]: v for m, v in x["series"].items()} for x in json.load(open(H + "/zhvi_jc.json"))["zip"]}; ZH["07310"] = ZH["07302"]
G = 0.7282 / 0.6669 - 1
def adj(price, sold, z, homes):
    m = sold[:7]; ser = ZH.get(z)
    if homes and ser: return price * ser["2026-01"] / ser[min(m, max(ser))]
    mo = (int(m[:4]) - 2026) * 12 + int(m[5:]) - 1; return price * (1 + G) ** (-mo / 12)
rows = []
for s in CS:
    u = used.get(s["instruments"][0], ""); k = s["keys"][0]
    if s["own_only"] or not all(x in B for x in s["keys"]): continue
    r = B[max(s["keys"], key=lambda x: float(B[x]["assessed_2026"] or 0))]
    if r["status"] != "rated" or not float(r["lot_ratio"] or 0): continue
    est = s["net"] / float(r["lot_ratio"]) if s["qual"] else sum(float(B[x]["est_market_jan2026"]) for x in s["keys"])
    g = "Condo units" if s["qual"] else {"res": "Houses (1-4 families)", "apt": "Apartment buildings", "apt:l": "Apartment buildings", "land": "Vacant land", "land:l": "Vacant land"}.get(r["comp_group"], "Commercial and industrial")
    p = adj(s["price"], s["sold"], r["zip"], g[:4] in ("Cond", "Hous", "Apar"))
    rows.append(dict(g=g, est=est, price=p, raw=s["price"], naive=s["net"] / 0.6669, q=est / p, nq=s["net"] / 0.6669 / p, ward=r["ward"], hood=r["neighborhood"], lot=k, addr=r["address"], sold=s["sold"], u=u, qual=s["qual"], exact=s["exact"], own=bool(r["own_sale_ratio"]), units=int(r["condo_unit_sales"] or 0), instr=s["instruments"][0]))
pickle.dump(rows, open("/tmp/acc.pkl", "wb"))
def stat(v, f="q"):
    x = [r[f] for r in v]; m = st.median(x)
    return (len(v), f"{100*(m-1):+.1f}%", f"typical miss {100*st.median([abs(a-1) for a in x]):.1f}%", f"within10 {100*sum(abs(a-1)<=.1 for a in x)/len(x):.0f}%", f"within20 {100*sum(abs(a-1)<=.2 for a in x)/len(x):.0f}%", f"COD {100*st.mean([abs(a-m) for a in x])/m:.1f}", f"total est/price {sum(r['est' if f=='q' else 'naive'] for r in v)/sum(r['price'] for r in v):.3f}")
U = [r for r in rows if r["u"].startswith("used")]
if __name__ == "__main__":
    print("usable", len(U), "all candidate incl. flips and outliers", len(rows))
    for g in list(dict.fromkeys(r["g"] for r in U)):
        v = [r for r in U if r["g"] == g]; print(g, stat(v)); print("    same assessment for all /0.6669:", stat(v, "nq")); print("    incl. left-out:", stat([r for r in rows if r["g"] == g]))
    print("ALL", stat(U), stat(U, "nq"))
    for key in ("ward", "hood"):
        for g in ("Houses (1-4 families)", "Condo units"):
            c = collections.defaultdict(list); [c[r[key]].append(r) for r in U if r["g"] == g]
            print(key, g); [print("   ", h, stat(v)[:5]) for h, v in sorted(c.items()) if len(v) >= (12 if key == "hood" else 1)]
    for lab, f in (("own earlier sale", lambda r: r["own"]), ("no own sale", lambda r: not r["own"])): print("houses", lab, stat([r for r in U if r["g"][:4] == "Hous" and f(r)])[:5])
