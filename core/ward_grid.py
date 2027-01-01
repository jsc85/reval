"""Ward of every spot of land, for the ward outlines (shapes.py) and lot wards (reval.py). Oct 2026.

Two sources:
  * each parcel's ward on the city parcel map (lots.geojson): exact along streets, but a parcel carries one ward
    even where the ward line runs through it (rail and highway corridors, Route 440 and Bayfront tracts, Liberty
    State Park edges, the Newport piers);
  * the ward map (wards/ward_map.kml, Wards 1-6 = E, A, B, C, D, F), which draws the lines through those parcels
    but is half a block off in places along ordinary streets.
Ordinary lots keep their parcel ward; parcels of about 6,000 sq m or more (100 cells of ~7x9 m) are split along the
ward map's line wherever the two disagree. Each lot's ward is the result at its centre. (This fixed the ward lines through the West End / Route 139 cut, Liberty Harbor, Bayside / Bayfront and northern
Newport, where whole corridors and tracts had been drawn in one ward.)
"""
import os, re, json, collections, numpy as np, cv2
import xml.etree.ElementTree as ET
from scipy import ndimage

_C = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(_C, "out", "")       # shared lot files (lots.geojson, model.json)
O, SC, CELL = (-74.12, 40.68), 1e5, 8.0
WN = ["A", "B", "C", "D", "E", "F"]
_KML_LET = {"1": "E", "2": "A", "3": "B", "4": "C", "5": "D", "6": "F"}

feats = json.load(open(W + "lots.geojson"))["features"]
def _rings(gm):
    for po in ([gm["coordinates"]] if gm["type"] == "Polygon" else gm["coordinates"]):
        yield np.array([((q[0] - O[0]) * SC, (q[1] - O[1]) * SC) for q in po[0]])
allp = np.vstack([r for f in feats for r in _rings(f["geometry"])])
x0, y0 = allp.min(0) - 200; x1, y1 = allp.max(0) + 200
nx, ny = int((x1 - x0) / CELL) + 1, int((y1 - y0) / CELL) + 1
def to_px(pts): return np.round(np.c_[(pts[:, 0] - x0) / CELL, (pts[:, 1] - y0) / CELL]).astype(np.int32)

# parcel wards
model = {f"{x['block']}-{x['lot']}": x for x in json.load(open(W + "model.json"))}
parcel = np.zeros((ny, nx), np.int32)
for f in feats:
    p_ = f["properties"]; k_ = f"{p_['block']}-{p_['lot']}"
    w_ = p_.get("ward") or (model.get(k_) or {}).get("ward")
    if w_ in WN:
        for r in _rings(f["geometry"]): cv2.fillPoly(parcel, [to_px(r)], WN.index(w_) + 1)

# ward map
_ns = "{http://www.opengis.net/kml/2.2}"
kml = np.zeros_like(parcel)
for pm in ET.parse(os.path.join(_C, "data", "ward_map.kml")).getroot().iter(_ns + "Placemark"):
    n = re.sub(r"\D", "", pm.find(_ns + "name").text)
    pts = np.array([[(float(c.split(",")[0]) - O[0]) * SC, (float(c.split(",")[1]) - O[1]) * SC]
                    for c in pm.find(".//" + _ns + "coordinates").text.split()])
    cv2.fillPoly(kml, [to_px(pts)], WN.index(_KML_LET[n]) + 1)

# lot centres
_cent = {}
for k_, x in model.items():
    if x.get("lon"): _cent[k_] = (int(round(((x["lon"] - O[0]) * SC - x0) / CELL)), int(round(((x["lat"] - O[1]) * SC - y0) / CELL)))

# Large parcels (100+ cells, about 6,000 sq m: rail and highway corridors, Route 440 and Bayfront tracts, park land, the
# Newport piers and roads) are split along the ward map's line; ordinary lots keep their own ward.
big = np.zeros_like(parcel, bool)
for f in feats:
    for r in _rings(f["geometry"]):
        px = to_px(r)
        if cv2.contourArea(px.reshape(-1, 1, 2).astype(np.float32)) >= 100: cv2.fillPoly(big.view(np.uint8), [px], 1)
override = big & (parcel > 0) & (kml > 0) & (parcel != kml)
label = np.where(override, kml, parcel)       # final ward per cell (0 = no parcel)
n_zones = int(ndimage.label(override, structure=np.ones((3, 3)))[1])
def ward_at_cell(c, r):
    return WN[label[r, c] - 1] if 0 <= r < ny and 0 <= c < nx and label[r, c] else None

# lots whose centre falls where the ward map's line now applies
LOT_OVERRIDE = {k_: ward_at_cell(c, r) for k_, (c, r) in _cent.items() if 0 <= r < ny and 0 <= c < nx and override[r, c]}

if __name__ == "__main__":
    print(n_zones, "zones follow the ward map;", int(override.sum()), "cells; lots moved:", LOT_OVERRIDE)
