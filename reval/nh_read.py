"""Read the user's neighborhood shapefiles (NJ State Plane NAD83, US feet) into lon/lat rings.

No GIS libraries are available here, so the .shp/.dbf are parsed directly and projected back with the
Transverse Mercator inverse (Snyder, USGS PP 1395, eqs. 8-18 to 8-25) on GRS80.
"""
import struct, math, json, sys

def read_dbf(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[4:8])[0]; hl = struct.unpack("<H", b[8:10])[0]; rl = struct.unpack("<H", b[10:12])[0]
    flds = []; i = 32
    while b[i] != 0x0D:
        flds.append((b[i:i + 11].split(b"\0")[0].decode(), b[i + 16])); i += 32
    rows = []
    for r in range(n):
        rec = b[hl + r * rl: hl + (r + 1) * rl]; o = 1; row = {}
        for name, ln in flds:
            row[name] = rec[o:o + ln].decode("latin-1").replace("\x00", "").strip(); o += ln
        rows.append(row)
    return rows

def read_shp(path):
    b = open(path, "rb").read(); o = 100; out = []
    while o < len(b):
        _, clen = struct.unpack(">ii", b[o:o + 8]); o += 8
        rec = b[o:o + clen * 2]; o += clen * 2
        st = struct.unpack("<i", rec[:4])[0]
        if st == 0: out.append([]); continue
        nparts, npts = struct.unpack("<ii", rec[36:44])
        parts = list(struct.unpack(f"<{nparts}i", rec[44:44 + 4 * nparts])) + [npts]
        base = 44 + 4 * nparts
        pts = [struct.unpack("<dd", rec[base + 16 * k: base + 16 * k + 16]) for k in range(npts)]
        out.append([pts[parts[j]:parts[j + 1]] for j in range(nparts)])
    return out

# NJ State Plane (EPSG 3424 parameters), GRS80
A = 6378137.0; F = 1 / 298.257222101; E2 = 2 * F - F * F; EP2 = E2 / (1 - E2)
K0 = 0.9999; LON0 = math.radians(-74.5); LAT0 = math.radians(38 + 50 / 60); FE = 150000.0; FT = 0.3048006096012192
def M(phi):
    e4, e6 = E2 * E2, E2 ** 3
    return A * ((1 - E2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi - (3 * E2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * phi)
                + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * phi) - (35 * e6 / 3072) * math.sin(6 * phi))
M0 = M(LAT0)
def inv(xft, yft):
    x = xft * FT - FE; y = yft * FT
    m = M0 + y / K0; mu = m / (A * (1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
    p1 = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu) \
        + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu)
    c1 = EP2 * math.cos(p1) ** 2; t1 = math.tan(p1) ** 2
    n1 = A / math.sqrt(1 - E2 * math.sin(p1) ** 2); r1 = A * (1 - E2) / (1 - E2 * math.sin(p1) ** 2) ** 1.5
    d = x / (n1 * K0)
    lat = p1 - (n1 * math.tan(p1) / r1) * (d * d / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 * c1 - 9 * EP2) * d ** 4 / 24
                                           + (61 + 90 * t1 + 298 * c1 + 45 * t1 * t1 - 252 * EP2 - 3 * c1 * c1) * d ** 6 / 720)
    lon = LON0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6 + (5 - 2 * c1 + 28 * t1 - 3 * c1 * c1 + 8 * EP2 + 24 * t1 * t1) * d ** 5 / 120) / math.cos(p1)
    return math.degrees(lon), math.degrees(lat)

def load(stem):
    rows = read_dbf(stem + ".dbf"); geoms = read_shp(stem + ".shp")
    return [dict(attrs=r, rings=[[inv(x, y) for x, y in ring] for ring in g]) for r, g in zip(rows, geoms)]

if __name__ == "__main__":
    d = sys.argv[1]
    out = {s: load(f"{d}/{s}") for s in ("Neighborhoods", "Neighborhoods2", "Neighborhoods3", "Neighborhoods4")}
    json.dump(out, open(sys.argv[2], "w"))
    for k, v in out.items():
        allp = [p for f in v for r in f["rings"] for p in r]
        print(k, len(v), "lon", round(min(p[0] for p in allp), 4), round(max(p[0] for p in allp), 4),
              "lat", round(min(p[1] for p in allp), 4), round(max(p[1] for p in allp), 4))
