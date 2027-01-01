"""Neighborhood and ward outlines for the revaluation map (Oct 2026). Neighborhoods come from the user's polygons
(hoods.py), cut to the land.

Neighborhoods: every parcel carries the city's neighborhood name (model.json "hood"). Parcels are rasterized at
~8 m cells, streets between parcels are filled from the nearest neighborhood (only inside the built-up area, so water
stays open), and each neighborhood's outline is traced and simplified.
Wards: traced the same way from each parcel's ward on the tax data.
Output coordinates are in parcels.json units: (lon - origin_lon) * 1e5, (lat - origin_lat) * 1e5.
"""
import os, json, numpy as np, cv2
from scipy import ndimage

W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")   # package root (holds reval/ and core/, the shared data)
P = json.load(open(W + "reval/parcels.json"))
O, SC = P["origin"], P["scale"]
model = {f"{x['block']}-{x['lot']}": x for x in json.load(open(W + "core/out/model.json"))}
feats = json.load(open(W + "core/out/lots.geojson"))["features"]

HR = json.load(open(W + "reval/hood_rings.json"))      # neighborhood polygons (hoods.py), lon/lat
names = sorted(HR)
idx = {n: i + 1 for i, n in enumerate(names)}

CELL = 8.0    # parcel units per cell (~7 m east-west, ~9 m north-south)
rings = []
for f in feats:
    gm = f["geometry"]
    for po in ([gm["coordinates"]] if gm["type"] == "Polygon" else gm["coordinates"]):
        rings.append(np.array([((q[0] - O[0]) * SC, (q[1] - O[1]) * SC) for q in po[0]]))
allp = np.vstack(rings)
x0, y0 = allp.min(0) - 200; x1, y1 = allp.max(0) + 200
nx, ny = int((x1 - x0) / CELL) + 1, int((y1 - y0) / CELL) + 1
lab = np.zeros((ny, nx), np.int32); built = np.zeros((ny, nx), np.uint8)
def to_px(pts): return np.round(np.c_[(pts[:, 0] - x0) / CELL, (pts[:, 1] - y0) / CELL]).astype(np.int32)
for pts in rings: cv2.fillPoly(built, [to_px(pts)], 1)
for n, rr_ in HR.items():
    for ring in rr_:
        cv2.fillPoly(lab, [to_px(np.array([((lo - O[0]) * SC, (la - O[1]) * SC) for lo, la in ring]))], idx[n])
# land: parcels plus the streets between them (closing ~35 m), holes filled; the polygons run out over the water,
# so each neighborhood is its polygon cut to the land, and land outside every polygon takes the nearest one
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
area = cv2.morphologyEx(built, cv2.MORPH_CLOSE, k, iterations=1)
area = ndimage.binary_fill_holes(area).astype(np.uint8)
_, (iy, ix) = ndimage.distance_transform_edt(lab == 0, return_indices=True)
full = lab[iy, ix] * area

out = []
for n, i in idx.items():
    m = (full == i).astype(np.uint8)
    if m.sum() < 30: continue
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    cs, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    rr = []
    for c in cs:
        if cv2.contourArea(c) < 40: continue
        c = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2)
        if len(c) < 3: continue
        xy = [v for q in c for v in (round(q[0] * CELL + x0), round(q[1] * CELL + y0))]
        rr.append(xy)
    if not rr: continue
    # label point: deepest interior cell
    dt = ndimage.distance_transform_edt(m); yy, xx = np.unravel_index(np.argmax(dt), dt.shape)
    out.append(dict(name=n, rings=rr, lx=round(xx * CELL + x0), ly=round(yy * CELL + y0)))

# Wards: each parcel's ward on the city parcel map, except where a large parcel is split by the ward line, which then
# follows the ward map (ward_grid.py). The hand-drawn outlines used at first ran across Liberty State Park and missed
# land along Paterson Plank Rd; the parcel wards alone drew whole rail and highway corridors and big tracts in one ward
# (West End, Liberty Harbor, Bayside, Newport).
import sys; sys.path.insert(0, W + "core")   # ward_grid.py lives in the shared core
import ward_grid as _wg
assert (_wg.nx, _wg.ny) == (nx, ny) and abs(_wg.x0 - x0) < 1e-6 and abs(_wg.y0 - y0) < 1e-6
WN = _wg.WN; wl = _wg.label
_, (iy, ix) = ndimage.distance_transform_edt(wl == 0, return_indices=True)
wfull = wl[iy, ix] * area
# majority filter over ~50 m: a sliver of one ward poking a few metres into another (a road or rail parcel filed in the
# ward next door, a notch in the ward map) joins the ward around it, so the lines run clean
_cnt = np.stack([ndimage.uniform_filter((wfull == i + 1).astype(np.float32), size=7) for i in range(len(WN))])
wfull = np.where(wfull > 0, _cnt.argmax(0) + 1, 0)
wards = []
for i_, w_ in enumerate(WN):
    m = (wfull == i_ + 1).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    cs, _ = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    rr = []
    for c in cs:
        if cv2.contourArea(c) < 40: continue
        c = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2)
        if len(c) >= 3: rr.append([v for q in c for v in (round(q[0] * CELL + x0), round(q[1] * CELL + y0))])
    dt = ndimage.distance_transform_edt(m); yy, xx = np.unravel_index(np.argmax(dt), dt.shape)
    wards.append(dict(name="Ward " + w_, rings=rr, lx=round(xx * CELL + x0), ly=round(yy * CELL + y0)))
json.dump(dict(hoods=out, wards=wards), open(W + "reval/shapes.json", "w"), separators=(",", ":"))
print(len(out), "neighborhoods", len(wards), "wards", "grid", nx, ny)
