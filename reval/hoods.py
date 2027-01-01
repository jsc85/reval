"""Neighborhood of every lot, from the neighborhood polygons the user supplied (Oct 2026, Neighborhoods3: 53 polygons,
the same scheme as the city's neighborhood field but with drawn boundaries), with the user's preferred names.

Writes lot_hood.json {block-lot: name} and hood_rings.json (lon/lat rings per name, for shapes.py).
A lot outside every polygon keeps the city field's name (renamed the same way).
"""
import os, json, numpy as np, cv2

W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")   # package root (holds reval/ and core/, the shared data)
# user's names (Oct 2026) and spelling fixes; both sources use the old names
RENAME = {"Palus Hook": "Paulus Hook", "Van Leer": "Lackawanna", "St Joes": "Hilltop", "St.Joes": "Hilltop",
          "St. Aedens": "County Plaza",          # Nov 3 (user); was McGinley Square
          "Resorvior": "Reservoir", "St Pauls": "Greenville",
          # Oct 2026 review (user-approved): common names, and two slivers merged into the area they belong to
          "St. Pete": "West Bergen",                 # West Bergen-East Lincoln Park historic district area
          "Gregory Park": "Grove Street",            # Metropolis Towers, Evertrust Plaza, Wayne St
          "Hoboken Yards": "Lackawanna",             # rail land on Marin Blvd, same redevelopment plan as Lackawanna
          "Harbor Place": "Liberty Harbor",          # Grand Jersey plan area south of Grand St
          "Metroplaza": "Hudson Exchange",           # Marbella, Avalon Cove, Hudson Exchange
          "Powerhouse": "Powerhouse Arts District", "Village": "The Village",
          "Hackensack": "Hackensack Riverfront",
          # Nov 1 (user): the parish-named area west of Kennedy Blvd is part of Country Village (which sits at West Side Ave
          # and Danforth Ave), and St. Paul's area is plain Greenville (Greenville Ave runs through it)
          "Our Lady of Mercy": "Country Village",
          "Washington Village": "Riverview",         # Riverview-Fisk Park, Riverview Neighborhood Association
          "Meadowlands": "Croxton"}
U = json.load(open(W + "reval/nh_user.json"))["Neighborhoods3"]
def name_of(f):
    n = f["attrs"]["Nghbhd"]
    # the file has two separate Jackson Hill polygons, one in each planning district; the city field lumps them into
    # one neighborhood of 6,400 lots, so they are kept apart here
    # (the Greenville one is central Greenville: Claremont Ave is the traditional Bergen-Lafayette/Greenville line)
    # Nov 1 (user): the two are Jackson Hill North (Bergen-Lafayette, Communipaw Ave to Claremont Ave) and Jackson Hill South
    # (Greenville, along MLK Drive south of Claremont Ave)
    if n == "Jackson Hill": return "Jackson Hill North" if f["attrs"]["District"] == "Bergen-Lafayette" else "Jackson Hill South"
    return RENAME.get(n, n)

x0, x1, y0, y1 = -74.115, -74.02, 40.66, 40.775; R = 2e-5     # ~2 m cells
nx, ny = int((x1 - x0) / R) + 1, int((y1 - y0) / R) + 1
lab = np.zeros((ny, nx), np.int32); names = []; rings = {}
for f in U:
    n = name_of(f)
    if n not in names: names.append(n)
    i = names.index(n) + 1
    for ring in f["rings"]:
        px = np.array([[(lo - x0) / R, (la - y0) / R] for lo, la in ring]).round().astype(np.int32)
        cv2.fillPoly(lab, [px], i)
        rings.setdefault(n, []).append(ring)

model = [x for x in json.load(open(W + "core/out/model.json")) if x.get("lon")]
geo = {}
for f in json.load(open(W + "core/out/lots.geojson"))["features"]:
    p_ = f["properties"]; gm = f["geometry"]
    ring = gm["coordinates"][0] if gm["type"] == "Polygon" else gm["coordinates"][0][0]
    geo[f"{p_['block']}-{p_['lot']}"] = (sum(q[0] for q in ring) / len(ring), sum(q[1] for q in ring) / len(ring))
pos = {f"{x['block']}-{x['lot']}": (x["lon"], x["lat"]) for x in model}
for k, v in geo.items(): pos.setdefault(k, v)
city = {f"{x['block']}-{x['lot']}": x.get("hood") for x in model}
out = {}; n_poly = n_fb = 0
for k, (lo, la) in pos.items():
    c, r = int(round((lo - x0) / R)), int(round((la - y0) / R))
    v = lab[r, c] if 0 <= r < ny and 0 <= c < nx else 0
    if v: out[k] = names[v - 1]; n_poly += 1
    elif city.get(k) == "Jackson Hill": out[k] = None; n_fb += 1     # placed below by the nearest lot the polygons placed
    elif city.get(k): out[k] = RENAME.get(city[k], city[k]); n_fb += 1
_jh = [(pos[k_], v_) for k_, v_ in out.items() if v_ in ("Jackson Hill North", "Jackson Hill South")]
for k_, v_ in list(out.items()):
    if v_ is None:
        lo_, la_ = pos[k_]
        out[k_] = min(_jh, key=lambda t: (t[0][0] - lo_) ** 2 + (t[0][1] - la_) ** 2)[1]
json.dump(out, open(W + "reval/lot_hood.json", "w"))
json.dump(rings, open(W + "reval/hood_rings.json", "w"))
json.dump(RENAME, open(W + "reval/hood_rename.json", "w"))   # for lots the polygons miss (reval.py falls back to the city field)
print(len(names), "neighborhoods;", n_poly, "lots placed by polygon,", n_fb, "by the city field")
