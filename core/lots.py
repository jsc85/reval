"""The shared lot table (MAYNARD core). One prepared record per tax lot, used by every model.

Starts from the MOD IV tax list (out/jc_modiv.json, parse_modiv.py), the city parcel map with 2026 bills (out/lots.geojson)
and the buildout model's lot attributes (out/model.json), and applies the corrections every model needs:
  * class 2 records that are essentially land are treated as land; rental towers whose description gives no home count
    get it by hand (HOMES_FIX);
  * tax lots renumbered after the parcel map was drawn are spread over the map's unused outlines (RENUMBERED);
  * lots the buildout model leaves out are placed at their parcel centroid;
  * each lot's tax status: PILOT (city list, long-term PILOT statute, or a finished building filed as land), mixed
    (regular part plus a PILOT or abated part), paying full tax (an ended PILOT or abatement), or exempt-abated.
Moved here from reval/reval.py (Oct 28) so the revaluation, rent-control and buildout models classify lots the same way.
"""
import os, sys, json, re, collections, numpy as np
from scipy.spatial import cKDTree
_C = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _C)
from params import P
W = os.path.join(_C, "out", "")
d = json.load(open(W + "jc_modiv.json"))
# Class 2 ("residential") records that are essentially land: $5M+ assessed with under 5% of it in improvements, and not a
# condo complex (Oct 28: 25 Van Reipen Ave, $37.6M of land with a $218,500 structure and no bill; 9 West St, a lot of the
# 904-home Summit Ave project). They are valued as land, not houses.
for _k, _r in d.items():
    if _r.get("cls") == "2" and (_r.get("net") or 0) >= 5e6 and (_r.get("impr") or 0) < 0.05 * _r["net"] \
            and "COMMON" not in (_r.get("bdesc") or "").upper():
        _r["cls"] = "1"; _r["cls_note"] = "class 2 record valued as land"
# Rental towers whose tax-roll description gives stories but no home count, so they read as commercial (Oct 28):
# 505 Summit Ave (formerly 499 Summit; "53S-B", 605 homes, due 2026) and 626 Summit Ave (Singh Tower; "27S-B",
# 202 homes, leasing 2025-26). They are compared with apartment-tower sales.
HOMES_FIX = {"9501-18": 605, "6701-21.01": 202,
             # mixed-use buildings whose tax record hides the homes (sources in the population handoff's homes_source)
             "8201-20": 10, "8803-9.01": 25, "2402-1": 9, "502-1": 37}
for _k, _n in HOMES_FIX.items():
    if _k in d: d[_k]["homes"] = _n
# Lots renumbered after the parcel map was drawn have no shape, and the map has shapes for lot numbers the tax list no
# longer uses (e.g. 72 Montgomery St: the map has 11606-1, the tax list 11606-1.01 and 1.02; 16 Van Keuren Ave: the map
# has 7402.01-5.01 to 5.03, the tax list 7402.01-5). Within a block, tax lots with no shape and shapes with no tax lot
# that share the same lot number before the decimal are matched: the tax lots' values are spread over those shapes by
# area (Oct 2026 audit, checked against the 2026 bills on the parcel map).
_GP = {f"{f['properties']['block']}-{f['properties']['lot']}": f["properties"] for f in json.load(open(W + "lots.geojson"))["features"]}
_GK = set(_GP)
_base = lambda k: (k.split("-", 1)[0], k.split("-", 1)[1].split(".")[0])
_tor = collections.defaultdict(list); _gor = collections.defaultdict(list)
for _k, _r in d.items():
    if _k not in _GK and (_r.get("net") or 0) > 0: _tor[_base(_k)].append(_k)
for _k in _GK:
    if _k not in d: _gor[_base(_k)].append(_k)
RENUMBERED = {}
for _bk, _ks in _tor.items():
    _gs = _gor.get(_bk)
    if not _gs: continue
    _rs = [d[_k] for _k in _ks]; _big = max(_rs, key=lambda r: r["net"])
    _ar = {g: max(_GP[g].get("area_sqft") or 0, 1) for g in _gs}; _at = sum(_ar.values())
    for _g in _gs:
        f_ = _ar[_g] / _at
        m_ = dict(_big); m_["net"] = round(sum(r["net"] for r in _rs) * f_); m_["lasttax"] = sum(r.get("lasttax") or 0 for r in _rs) * f_
        m_["statute"] = sorted({s_ for r in _rs for s_ in r.get("statute") or []}); m_["pilot_part"] = any(r.get("pilot_part") for r in _rs)
        m_["abated"] = round(sum(r.get("abated") or 0 for r in _rs) * f_)
        m_["net_pilot_land"] = round(sum(r.get("net_pilot_land") or 0 for r in _rs) * f_)
        m_["successors"] = _ks
        d[_g] = m_; RENUMBERED[_g] = _ks
# full assessment: the taxable part plus any amount exempt under a 1-5 year abatement (sale ratios and market values use this)
for _r in d.values(): _r["full"] = (_r.get("net") or 0) + (_r.get("abated") or 0)
model = {f"{x['block']}-{x['lot']}": x for x in json.load(open(W + "model.json")) if x.get("lon")}
# lots the buildout model leaves out (condo complexes recorded as one "common area" lot, office towers): place them
# at their parcel centroid and borrow the nearest mapped lot's neighbourhood
_geo = {}
for f in json.load(open(W + "lots.geojson"))["features"]:
    p_ = f["properties"]; gm = f["geometry"]
    ring = gm["coordinates"][0] if gm["type"] == "Polygon" else gm["coordinates"][0][0]
    _geo[f"{p_['block']}-{p_['lot']}"] = (sum(q[0] for q in ring) / len(ring), sum(q[1] for q in ring) / len(ring))
_mk = list(model.values()); _mt = cKDTree(np.array([(x["lon"] * 0.7577, x["lat"]) for x in _mk]))
for k_, (lo, la) in _geo.items():
    if k_ in model: continue
    nb = _mk[_mt.query((lo * 0.7577, la))[1]]
    model[k_] = dict(lon=lo, lat=la, hood=nb.get("hood"), ward=nb.get("ward"), addr=(d.get(k_) or {}).get("loc", ""), extra=True)
pilot = set(k.replace("|", "-") for k in json.load(open(W + "pilot_lots.json")))
pilot_listed = set(pilot)
pilot -= {_k for _k, _r in d.items() if _r.get("pilot_part") and (_r.get("net") or 0) > 0}
# The PILOT list is matched to lots by project name and misses some. Also treat as PILOT: lots the tax list files under
# the long-term PILOT statute (N.J.S.A. 40A:20), and "vacant land" (class 1) records that describe a finished apartment
# building, which are PILOT towers taxed on their land only (e.g. 25 Senate Pl, 204 Tenth St).
import re as _re
# Lots that mix regular taxable property with a PILOT or abated part (the tax list pairs each PILOT project's taxable
# land record with an exempt "X" record for the building; parse_modiv.py keeps them apart) count only their regular part
# here, e.g. 50 Columbus Dr (three fully taxed towers and two PILOT ones) or 255 Brunswick St.
MIXED = {_k for _k, _r in d.items() if _r.get("pilot_part") and (_r.get("net") or 0) > 0}
for _k, _r in d.items():
    _st = " ".join(_r.get("statute") or [])
    if _k in MIXED: continue
    if _re.search(r"40A[:-]20", _st) or (_r["cls"] == "1" and _re.match(r"\d", _r.get("bdesc") or "") and _re.search(r"\d+\s*U", _r.get("bdesc") or "")):
        pilot.add(_k)
# PILOT agreements end, and the PILOT list keeps old projects (148 First St ended 2024, Liberty Point 2024). A lot still
# billed regular tax on its whole regular assessment is fully taxed, whatever the list or a statute code says: its
# 2026 bill (city tax data) is at least 85% of net x 2.657%, or its 2025 bill at least 85% of net x 2.335%. A PILOT
# building's value sits on an exempt record instead, so its bill covers the land only. Oct 2026 audit: 183 lots, $3.6B,
# e.g. the River Court towers, 545 Washington Blvd, 185 Hudson St, Journal Squared, 235 Grand St. The same test clears
# newer buildings the buildout model flags as likely abated only because their bills are low for the area.
_BILLED = {f"{f['properties']['block']}-{f['properties']['lot']}": f["properties"].get("billed") or 0
           for f in json.load(open(W + "lots.geojson"))["features"]}
def pays_full(k):
    r = d.get(k) or {}; net = r.get("net") or 0
    return net > 0 and (_BILLED.get(k, 0) >= P["full_tax_test"] * net * P["tax_rate_2026"] or (r.get("lasttax") or 0) >= P["full_tax_test"] * net * P["tax_rate_2025"])
FULLTAX = {k for k in set(pilot) | {k for k, x in model.items() if x.get("abated_likely")} if pays_full(k)}
pilot -= FULLTAX

def exempt_abated(k):
    """Abated or subsidized housing filed as exempt (class 15): short-term abatement (40A:21), affordable-housing
    exemptions (55:16, 55:14K), long-term PILOT (40A:20), or a lot whose only regular record is a PILOT land record."""
    r_ = d.get(k) or {}
    st_ = " ".join(r_.get("statute") or [])
    return bool(((r_.get("cls") or "").startswith("15") and (r_.get("net_all") or 0) > 0 and re.search(r"40A?:2[01]|55:16|55:14K", st_))
                or (r_.get("pilot_part") and (r_.get("net") or 0) <= 0))
def not_rated_reason(k):
    """Why a lot is left out of a revaluation (shown, not revalued), or None if it is rated as ordinary taxable property."""
    mx = model.get(k) or {}; r_ = d.get(k) or {}
    st_ = " ".join(r_.get("statute") or [])
    if k in pilot or (mx.get("abated_likely") and k not in FULLTAX) or exempt_abated(k):
        return ("listed" if k in pilot_listed else "statute" if re.search(r"40A?[:-]20", st_) else
                "short" if "40A:21" in st_ else "afford" if re.search(r"55:16|55:14K", st_) else
                "land" if k in pilot else "abated")
    return None
