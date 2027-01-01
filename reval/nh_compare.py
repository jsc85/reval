"""Cross-tab every parcel's neighborhood in the city field (model.json) against the user's Neighborhoods3 polygons."""
import os, json, collections, numpy as np, cv2
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")
U = json.load(open(W + "reval/nh_user.json"))
model = {f"{x['block']}-{x['lot']}": x for x in json.load(open(W + "model.json")) if x.get("lon")}
# raster of user polygons at ~5 m
x0, x1, y0, y1 = -74.115, -74.02, 40.66, 40.775; R = 5e-5
nx, ny = int((x1 - x0) / R) + 1, int((y1 - y0) / R) + 1
def raster(feats, key):
    lab = np.zeros((ny, nx), np.int32); names = []
    for f in feats:
        names.append(f["attrs"][key]); i = len(names)
        for ring in f["rings"]:
            px = np.array([[(lo - x0) / R, (la - y0) / R] for lo, la in ring]).round().astype(np.int32)
            cv2.fillPoly(lab, [px], i)
    return lab, names
def at(lab, names, lo, la):
    c, r = int(round((lo - x0) / R)), int(round((la - y0) / R))
    v = lab[r, c] if 0 <= r < ny and 0 <= c < nx else 0
    return names[v - 1] if v else None
lab3, n3 = raster(U["Neighborhoods3"], "Nghbhd")
labD, nD = raster(U["Neighborhoods"], "area")
X = collections.defaultdict(collections.Counter); D_ = collections.defaultdict(collections.Counter)
for k, x in model.items():
    if x.get("extra"): continue
    u = at(lab3, n3, x["lon"], x["lat"]); X[x.get("hood")][u] += 1
    D_[at(labD, nD, x["lon"], x["lat"])][x.get("hood")] += 1
json.dump({str(k): dict(v) for k, v in X.items()}, open(W + "reval/nh_xtab.json", "w"))
print("current hood -> user Neighborhoods3 polygon (parcel counts)")
for h, c in sorted(X.items(), key=lambda t: str(t[0])):
    tot = sum(c.values()); top = c.most_common(4)
    agree = c.get(h, 0) + (c.get("Resorvior", 0) if h == "Reservoir" else 0) + (c.get("St Joes", 0) if h == "St.Joes" else 0)
    print(f"{str(h):22s} {tot:5d}  same {agree/tot:5.0%}  ", top)
print()
print("district file (9 areas) -> current hoods")
for a, c in D_.items(): print(a, c.most_common(12))
