import json, os, glob
import numpy as np
V = os.environ.get("VAL_RES", "/tmp/val")
E = [-.5, -.4, -.3, -.25, -.2, -.15, -.1, -.05, -.025, .025, .05, .1, .15, .2, .25, .3, .4, .5]
band = lambda x: sum(1 for e in E if x >= e)
def load(p):
    d = json.load(open(p))
    return dict(types={t["name"]: t["chg"] for t in d["types"]}, wards={w["name"]: w["chg"] for w in d["wards"]},
                hoods={h["name"]: h for h in d["hoods"] if h.get("rchg") is not None and h.get("nr", 0) >= 20},
                ratio=d["summary"]["city_ratio"], mkt=d["summary"]["tot_mkt"])
B = load(os.path.join(V, "base", "reval_data.json"))
OUT = {}
for p in sorted(glob.glob(os.path.join(V, "runs", "*", "reval_data.json"))):
    n = p.split("/")[-2]; R = load(p)
    hs = [h for h in B["hoods"] if h in R["hoods"]]
    d = [R["hoods"][h]["rchg"] - B["hoods"][h]["rchg"] for h in hs]
    flips = [h for h in hs if band(R["hoods"][h]["rchg"]) != band(B["hoods"][h]["rchg"])]
    OUT[n] = dict(houses=R["types"]["Houses, 1-4 family (class 2)"], condos=R["types"]["Condo buildings (class 2)"],
                  apts=[v for k, v in R["types"].items() if k.startswith("Apartment")][0],
                  wards=R["wards"], hood_mean_abs=float(np.mean(np.abs(d))), hood_max=float(np.max(np.abs(d))),
                  hood_max_name=hs[int(np.argmax(np.abs(d)))], color_changes=len(flips), flipped=flips[:12], n_hoods=len(hs), mkt=R["mkt"])
OUT["_base"] = dict(houses=B["types"]["Houses, 1-4 family (class 2)"], condos=B["types"]["Condo buildings (class 2)"], wards=B["wards"], mkt=B["mkt"],
                    apts=[v for k, v in B["types"].items() if k.startswith("Apartment")][0])
json.dump(OUT, open(os.path.join(V, "runs_out.json"), "w"), indent=1)
b = OUT["_base"]; print(f"{'base':16s} houses {b['houses']*100:+5.1f} condos {b['condos']*100:+5.1f} apts {b['apts']*100:+5.1f}  wards " + " ".join(f"{k[-1]}{v*100:+5.1f}" for k, v in sorted(b['wards'].items())))
for n, r in OUT.items():
    if n == "_base": continue
    print(f"{n:16s} houses {r['houses']*100:+5.1f} condos {r['condos']*100:+5.1f} apts {r['apts']*100:+5.1f}  wards " + " ".join(f"{k[-1]}{v*100:+5.1f}" for k, v in sorted(r['wards'].items())) +
          f"  | hoods mean {r['hood_mean_abs']*100:4.1f} max {r['hood_max']*100:5.1f} ({r['hood_max_name']}) colors {r['color_changes']}/{r['n_hoods']}")
