"""Assessment ratio map for a Jersey City revaluation (Oct 2026).

For every taxable lot (classes 1, 2, 4A, 4B, 4C; PILOT lots excluded) estimate market value as of Jan 1, 2026, the
midpoint of the sales behind the State's 66.69% average ratio (certified Oct 1, 2026 for tax year 2027; sales Jul 2025 -
Jun 2026, compared with the 2026 assessments):
  1. Qualifying sales 2022-2026 from MOD IV (last deed: price >= $100k, ratio 0.15-2.5, not condo common areas).
     Each sale price is moved to Jan 2026 (see the time index below).
  2. Each lot's local ratio = median time-adjusted ratio of its 25 nearest sales of the same property type
     (homes / apartment buildings / commercial) within 1.2 km; fewer than 8 -> blend with the citywide type median.
     A lot that sold itself is half its own ratio, half its neighbours'.
  3. Market value = assessed / ratio, then all values are scaled so the city's total matches the State's 2026
     average ratio (66.69%), since the State's ratio is the official one.
A revaluation resets every assessment to market and keeps the levy, so an area's bill change =
  (city ratio / area ratio) - 1.
"""
import os, json, math, collections, re, numpy as np
from scipy.spatial import cKDTree

W = os.environ["MAYNARD_REVAL"] + "/"
OUT = os.environ.get("VAL_OUT", "/tmp/val_out") + "/"; os.makedirs(OUT, exist_ok=True)
import sys as _sys; _sys.path.insert(0, W + "reval")   # package root (holds reval/ and core/, the shared data)
# Nov 4 2026: core `homes` now counts existing homes only; proposed towers moved to `homes_pipeline`. Comparable groups
# (apartment vs commercial, size bands) use the larger of the old count (which included proposed-building codes) and the
# new existing count, so development sites keep their groups and newly counted built towers (e.g. 2935 Kennedy Blvd) join apartments.
def _hm(r): return max(r.get("homes") or 0, r.get("homes_regular_v1") or 0)   # old count (incl. proposed codes) or the new existing count
import sys as _sys
_sys.path.insert(0, os.path.join(W, "core"))
# The shared lot table (core/lots.py): MOD IV records with the class and home-count fixes, renumbered lots, lot positions,
# and each lot's tax status (PILOT, mixed, paying full tax). Every model classifies lots from it.
from params import P
from lots import d, HOMES_FIX, _GP, _GK, RENUMBERED, model, pilot, pilot_listed, MIXED, _BILLED, pays_full, FULLTAX
from lots import not_rated_reason as _not_rated_reason
import re as _re
STATE_RATIO = P["avg_ratio_ty2027"]
# Condo complexes: the tax list records most as one class 2 "COMMON AREA" lot holding every unit (qualifier). Some are
# recorded under the building's own description instead (Port Liberte's Shearwater Ct buildings, "3,5,8S-11C-363U",
# 13-38 units each): a class 2 lot with 3+ unit qualifiers and a 5+ home description is a condo complex too (Oct 2026 fix;
# these had been compared with house sales and their homes counted from the complex-wide "363U").
# Vacant land is compared with vacant-land sales, split at $1M assessed: lots and small sites within 2.5 km, development
# sites of $1M+ with the citywide pool (they sell on their approvals, and the few big ones are scattered).
def land_group(v): return "land:l" if v >= 1e6 else "land"
# Class 1 records that describe a finished building ("6S-69U-1C-18PKG", not "PROP."/"PR." for a planned one) are
# buildings filed as land; when rated (their regular part is fully taxed), they are apartment buildings.
def cls1_building(r):
    b = r.get("bdesc") or ""
    return r.get("cls") == "1" and bool(re.match(r"\d", b)) and bool(re.search(r"\d+\s*U", b))
def condo_rec(r):
    return "COMMON" in (r.get("bdesc") or "").upper() or (r.get("cls") == "2" and (r.get("quals") or 0) >= 3 and (r.get("homes") or 0) >= 5)
# A condo-association lot that is one company's rental building (tenant research, Nov 25, 2026): 333 Fairmount Ave, 53
# homes, Dvora. Compared with apartment-building sales, not condo unit sales. The other ten rentals on condo-style lots
# (Monaco, Liberty Harbor North, Birch House, 1542 Kennedy, 3 Journal Square, The Journal, Grove Pointe, 18 Park,
# Hamilton House, 50/70/90 Columbus) are already apartment buildings here.
RENTAL_ON_CONDO_LOT = {"16501-8"}
TAXABLE = {"1": "res", "2": "res", "4C": "apt", "4A": "com", "4B": "com"}
K = math.cos(math.radians(40.72))
def xy(lon, lat): return (lon * 111320 * K, lat * 110540)

# ---- sales
# A deed that buys several lots carries the full price on each lot, so lots sold together are pooled into one sale:
# their total assessment over the single price (Oct 2026 fix: 57 such deeds, 139 lots, mostly commercial).
# Apartment buildings, including towers the tax list files as commercial (class 4A/4B with 5+ homes on their records),
# are compared with apartment-building sales, not office, hotel and store sales; those of $10M+ assessed with the
# citywide pool of $10M+ apartment-building sales (Oct 2026, user-approved "version B"). Only five such market sales
# since 2021 (270 Tenth St, 197 Van Vorst St, 55 Jordan Ave [dropped Dec 22, 2026: a ground-lease sale], 65 Maple St, 76 Central Ave; median ratio 0.78), so the
# tower estimates carry the most uncertainty after large commercial.
def apt_group(g, homes, value):
    if g == "apt" or (g == "com" and (homes or 0) >= 5):
        return "apt", ("apt:l" if value >= 1e7 else "apt")
    return g, None
def band(net):   # commercial size groups: storefronts, mid-size, large (offices, hotels, big retail)
    return "s" if net < 1e6 else ("m" if net < 1e7 else "l")
# State SR-1A sales files (user uploads, Oct 2026): every deed recorded mid-2019 to mid-2026 with the State's own
# usable / non-usable flag. Usable sales are used as-is; a tax-list sale that the SR-1A file covers is dropped (the
# SR-1A record replaces it, or shows it was not a market sale). Condo unit sales (qualifier C...) are matched to their
# complex, which the tax list records as a single common-area lot.
SR = json.load(open(W + "reval/sr1a_work/jc_sales.json"))
# State records keyed to the wrong lot, checked against the county deeds (user, Dec 23, 2026): the $975,000 sale of Mar 27, 2024 was
# 88 Hancock Ave (2903-41), not 148 Sherman Ave; the $587,000 sale of Oct 20, 2022 was 395 Cator Ave (26203-11), not 197 Clendenny
# Ave. The State's record is dropped and the tax list's, which has the right lot, stands.
SR_WRONG_LOT = {("02904", "00041", "240327"), ("19203", "00011", "221020")}
SR = [r for r in SR if (r["block"], r["lot"], r["deed"]) not in SR_WRONG_LOT]
SEPARATE_DEEDS = {"29301-12"}   # 121 and 123 Neptune Ave: two $750,000 deeds the same day, not one deed listed twice (county records)
def sr_key(r):
    b = str(int(r["block"])) if r["block"].isdigit() else r["block"]
    if r["bsuf"]: b += "." + r["bsuf"].lstrip(".")
    l = str(int(r["lot"])) if r["lot"].isdigit() else r["lot"].lstrip("0")
    if r["lsuf"]: l += "." + r["lsuf"].lstrip(".")
    return b + "-" + l
# Valuation date (Oct 28 fix). The 66.69% ratio is the State's average ratio certified Oct 1, 2026 for tax year 2027,
# computed from sales of Jul 2025 - Jun 2026 against the 2026 assessments; 72.82% is the one certified Oct 1, 2025 for
# tax year 2026 (sales Jul 2024 - Jun 2025). Market values are estimated at the midpoint of the 66.69% sample, Jan 1, 2026.
# (Until Oct 28 the model treated 66.69% as the Oct 1, 2025 ratio and valued property at that date.)
AY, AM = 2026, 1
ANCHOR = f"{AY:04d}-{AM:02d}"
def sr_t(dd):   # SR-1A deed date is YYMMDD; months from the valuation date
    return (2000 + int(dd[:2]) - AY) * 12 + (int(dd[2:4]) - AM)
sr_cover = collections.defaultdict(list)        # lot -> SR-1A deed months (any usability)
for r in SR:
    if len(r["deed"]) == 6 and r["deed"].isdigit():
        sr_cover[sr_key(r)].append(sr_t(r["deed"]))
        # every lot on the deed, not just the first: a multi-lot deed the State marked non-market must not come back
        # through the tax list's copy of the sale on its other lots (Oct 2026: 352-364 Montgomery St, sold with
        # 353-81 Montgomery and 33-43 Brunswick for $55M, a deed the State marked non-usable)
        for a in r["addl"]:
            if a[0].strip("0"):
                sr_cover[sr_key(dict(block=a[0][:5], bsuf=a[0][5:].strip(), lot=a[1][:5], lsuf=a[1][5:].strip()))].append(sr_t(r["deed"]))
# County register deeds recorded Jul 1 - Dec 21, 2026, after the State file ends (county_sales.py; user's file, Dec 22, 2026)
COUNTY = json.load(open(W + "reval/county_sales.json")) if os.environ.get("MAYNARD_NO_COUNTY") != "1" else dict(sales=[], all_deeds=[])
def iso_t(s): return (int(s[:4]) - AY) * 12 + int(s[5:7]) - AM
for x_ in COUNTY["all_deeds"]: sr_cover[x_["key"]].append(iso_t(x_["sold"]))
# Dec 23, 2026: the State often lists one lot of a deed, and the tax list then repeats the deed's date and price on its other
# lots. A tax-list sale with the same date and price as a State deed on the same block, or on the same lot number of another
# block (a mistyped block), is that deed: it is skipped when the State marked the deed non-market, or when the State's own
# record of it is already used (e.g. 18502-10, 11405-6, 14203-30.07, 29301-12, 10302-14). It stays when the State's lot no longer exists.
_sr_dp = collections.defaultdict(list)
for r in SR:
    if len(r["deed"]) == 6 and r["deed"].isdigit():
        for p_ in {r["ver"], r["rep"]}: _sr_dp[(r["deed"], p_)].append(r)
def sr_copy(k, dd, p):
    for r in _sr_dp.get((dd[4:6] + dd[:4], p), []):
        qk = sr_key(r); b_, l_ = k.split("-", 1)
        if qk != k and (qk.split("-", 1)[0] == b_ or qk.split("-", 1)[1] == l_) and (r["un"] != "U" or (qk in model and not r.get("addl_unknown"))): return qk
    return None
n_copy = []
raw = collections.defaultdict(list)
for k, r in d.items():
    if r["cls"] not in TAXABLE or r["cls"] == "1" or k not in model or k in pilot or k in MIXED: continue   # vacant-land sales are too mixed to use
    dd = r.get("deed_date") or ""
    if len(dd) != 6: continue
    yy, mm = int(dd[4:6]), int(dd[:2])
    if not (22 <= yy <= 26) or not (1 <= mm <= 12): continue
    p, net = r.get("price") or 0, r.get("net") or 0
    if p < 100000 or net <= 0 or condo_rec(r): continue
    t_ = (2000 + yy - AY) * 12 + (mm - AM)
    if any(abs(t_ - x) <= 3 for x in sr_cover.get(k, [])): continue   # covered by the SR-1A file
    if k not in SEPARATE_DEEDS and sr_copy(k, dd, p): n_copy.append((k, sr_copy(k, dd, p), p)); continue
    # lots sold on one deed share its date and price; the owner's mailing street is used to tell sales apart only
    # under $2M, where two unrelated sales on the same day at the same price are plausible
    raw[(dd, p, (r.get("street") or "").upper() if p < 2_000_000 else "")].append((k, r))
sales = []; n_multi = 0
print("tax-list copies of State deeds skipped:", len(n_copy), n_copy)
# Homes, condo units and apartment buildings: a price far above the assessment is usually a teardown or development
# assemblage (39-45 Van Reipen Ave sold together for $10.3M, 9 West St for $30M) and one far below it a partial or
# distressed transfer the State still marked usable. Their ratios say nothing about what the building is worth, so
# home sales outside 0.25-1.6 (about half to three times the citywide median of ~0.58) are left out (Oct 2026 audit).
RES_G = ("res", "apt", "apt:l", "condo"); RES_BAND = (0.25, 1.6); n_res_band = 0
for (dd, p, _), grp in raw.items():
    net = sum(r["net"] for _, r in grp)
    rt = net / p
    if not 0.15 < rt < 2.5: continue
    if len(grp) > 1: n_multi += 1
    yy, mm = int(dd[4:6]), int(dd[:2]); t = (2000 + yy - AY) * 12 + (mm - AM)
    main_k, main_r = max(grp, key=lambda kr: kr[1]["net"])
    g = TAXABLE[main_r["cls"]]
    gk = "com:" + band(net) if g == "com" else g
    g, _ag = apt_group(g, _hm(main_r), net); gk = _ag or gk
    if gk in RES_G and not RES_BAND[0] < rt < RES_BAND[1]: n_res_band += 1; continue
    sales.append(dict(k=[k for k, _ in grp], g=gk, t=t, r=rt, x=model[main_k]["lon"], y=model[main_k]["lat"], net=net,
                      lk=(main_k, ""), price=p))
# Large sales confirmed in the news, added by hand (Oct 2026 searches). The citywide pools for $10M+ commercial, $10M+
# apartment buildings and $1M+ land had five sales each; these are arm's-length sales of such property that the State
# marked non-usable (package deals, abated or newly finished buildings), that its 2022-2024 files can't place (multi-lot
# deeds), or whose tax-list price is nominal or split. Each one's ratio is its 2026 assessment over the price, as for a
# lot's own sale: several were reassessed after they sold (2 Columbus Dr from $130M to $101M, 185 Hudson St from $265M to
# $199M) or were abated or under construction when sold (160 Morgan St, 100 Tuers Ave), so the at-sale assessment would
# describe a different property. Each replaces any other record of the same sale.
# (keys, price, deed date MMDDYY, group or None for the usual rule, note and source)
NEWS_SALES = [
    (["11603-16", "11603-18.01"], 420_000_000, "040423", None, "Harborside 1-3 (10 Columbus Dr, 150 & 200 Hudson St), Veris to 601W"),
    (["14502-14"], 300_000_000, "021122", None, "70 Hudson St office, PFA / Spear Street to Vision Properties & Hana (RE-NJ, NJBIZ, Mar 2022)"),
    (["11603-13"], 100_175_000, "113022", None, "Hyatt Regency, 2 Exchange Pl / 2 Columbus Dr, Veris to Taconic & HEI (RE-NJ, Dec 2022; State: usable)"),
    (["11603-30"], 85_000_000, "032024", None, "Harborside 5, 185 Hudson St office, Veris to 601W & Northwind (RE-NJ, 2024; State: usable)"),
    (["14205-14.03"], 141_175_000, "062724", None, "The Lenox, 207 Van Vorst St (225 homes), with The Quinn for $221.5M, J.P. Morgan AM to Hines (RE-NJ, NJBIZ, 2024)"),
    (["11506-1.01"], 246_000_000, "100625", None, "The Morgan at Provost Square, 160 Morgan St (417 homes), to Rockpoint (CoStar, Oct 2025)"),
    (["12203-20.01"], 13_700_000, "022224", None, "The Journalist, 96-100 Tuers Ave (38 homes, new), Matthews (RE-NJ, NJBIZ, Apr 2024)"),
    (["24305-1.01", "24305-2", "24305-3", "24305-4", "24305-5", "24305-6", "24305-7"], 92_000_000, "022224", "land:l",
     "125 Theodore Conrad Dr and parking lots (State: usable; 2024 file lists the other lots without values)"),
    # fifth search (Nov 25, 2026): development sites. Both 2026 assessments were set before the sale (Oct 1, 2025 tax list),
    # so the ratio is not the city copying the price. Left out: 107 Morgan St ($53.5M, Apr 2024) and 20 Columbus Dr / Harborside 4
    # ($58M, Oct 2023), assessed at parking-lot value when sold ($5.7M, $13.9M; State codes 30 and 24) and raised afterwards.
    (["11603-27"], 75_000_000, "121125", "land:l", "Harborside 8 & 9 site, 242 Hudson St / 2 Second St (about 4 acres, approved for ~1,250 homes), Veris (Plaza VIII & IX Associates) to Panepinto (HS-8 Holding Co) and GN Management (HS-9 Holding Co); the lot was made a condominium so each buyer took a unit (Jersey Digs, RE-NJ, ROI-NJ, Dec 2025; county register Dec 23 2025, Bk 9951 Pg 869 and 876; no State record yet)"),
    # second pass (Nov 25): State multi-parcel deeds (code 30) whose lots the news reports pin down
    (["21701-18", "21701-19.01"], 14_100_000, "112525", "land:l", "212-230 Culver Ave (1.3 acres, approved for 365 homes), to TAY Investments (ROI-NJ, Dec 2025; State: code 30, both lots on one deed); it also sold for $12.5M in Feb 2024 at the same assessments"),
    (["21501-10", "21501-11", "21501-12", "21501-14.01"], 15_150_000, "072522", None, "78, 84-86 and 100 Forrest St, Canal Crossing (67,518 sq ft, three industrial lots for redevelopment) (B6 / ROI-NJ / RE-NJ, Oct 2022; State: code 30, three deeds the same day, $3.5M + $6.65M + $5.0M)"),
    (["21502-18", "21502-19"], 5_725_000, "052022", None, "106-126 Halladay St, Canal Crossing (27,500 sq ft, one owner, as-of-right 6-8 stories) (Jersey Digs, Jul 2022; State: code 30; the two lots' 2026 assessments add up to the $1,226,100 on the deed)"),
    (["7404-11"], 21_600_000, "011224", None, "55 Van Keuren Ave truck terminal (33,000 sq ft), James G Nicholas II LLC to Old Dominion Freight Line (NJBIZ Q1 2024 industrial report; State: code 26)"),
    (["11001-2"], 7_000_000, "091826", None, "339-345 Newark Ave, Monaco Lock building (12,000 sq ft site, matching this lot; redevelopment site), to a local developer (Jersey Digs, GRID, Sep 2026)"),
    (["11614-1"], 110_800_000, "021225", "land:l", "310 Washington St (about 4 acres, surface parking; planned for three towers, 2,055 homes), to Esen (CoStar via NJBIZ, 2025; State: code 30, deed also lists 1 Evertrust Plaza, whose own $42.2M deed the same day is left out as unexplained)"),
    (["6701-6.01"], 26_000_000, "092226", "land:l", "Bergen Arch Plaza, 416-424 Hoboken Ave (just under 1 acre, cleared, approved 2020 for 524 homes), to Namdar (Jersey Digs, Sep 2026)"),
    # Dec 22, 2026 (user): two new Bergen-Lafayette apartment buildings bought by Tower Management, recorded after the State file ends
    (["17505-17.01"], 23_300_000, "081926", None, "412 Whiton St, Jasmin Terrace II (56 homes, built 2024), GND to Tower Management (deed price; recorded Sep 28, 2026)"),
    (["22704-7.01"], 50_000_000, "121726", None, "829 Garfield Ave (110 homes, 10 affordable, 10,100 sq ft of leased retail, built 2022), TAY Investments to Tower Management (Newmark, RE-NJ, Jersey Digs, Dec 2026; the county records show only the $35,569,586.51 mortgage taken over, which neither supports nor rules out the announced $50M)"),
    # fourth search (Nov 24, 2026): large commercial
    (["7303-6"], 372_000_000, "010920", None, "545 Washington Blvd (Newport Office Center IV), LeFrak to Harbor Group International, 96% leased (RE-NJ, GlobeSt, Commercial Observer, Jan 2020; no State record)"),
    (["24304-8"], 14_750_000, "021020", None, "14-16 Burma Rd warehouses, Capital Moving & Storage sale-leaseback (RE-NJ; State: non-usable, code 03)"),
    (["21508-4"], 9_000_000, "022020", None, "150 Theodore Conrad Dr warehouse, Capital Moving & Storage sale-leaseback with 14-16 Burma Rd, $23.75M together (RE-NJ; State: non-usable, code 30)"),
    # second search (Oct 28): 2021 and later
    (["9605-1"], 25_000_000, "031521", None, "125 Magnolia Ave (94 homes, 5 stores), Excelsior to Spring Management (NJBIZ, Apr 2021)"),
    (["25402-25.01", "25402-25.02", "25402-26"], 24_570_000, "122021", None,
     "192 Stevens Ave nursing home, 190 Stevens Ave and parking (State: usable; 2022 file lists the other lots without values)"),
    (["25501-6"], 16_284_377, "120224", None, "1825 Kennedy Blvd, retail/office (State: non-usable only because the assessment was set by court judgment)"),
    (["12901-5"], 12_500_000, "010824", None, "115 Columbus Dr, office (State: non-usable only because the assessment was set by court judgment)"),
    (["20003-17.01"], 16_000_000, "122221", None, "374-380 Communipaw Ave (40 homes, new), sold before opening (NJBIZ, Jersey Digs; State: added assessment pending)"),
    (["17206-12"], 16_500_000, "111325", None, "475 Communipaw Ave (40 homes, new), record price for the area (Jersey Digs; State: added assessment pending)"),
    # third pass (Oct 28): towers checked against the city's PILOT list
    # Liberty Towers: the State coded the deed 33 because the building (class 15F, $232M) was under a PILOT when sold; it
    # is now fully taxed at $215M and not on the 2025 PILOT list. The PILOT's terms aren't public; built 2002-03, it had at
    # most a few years left, worth a few percent of the price, so the ratio is at most ~3% low.
    (["14504-1.01"], 409_000_000, "092619", None,
     "Liberty Towers, 33 Hudson St (648 homes), to Mack-Cali/Roseland (press release, Jersey Digs, Sep 2019; PILOT then, ended since)"),
    # 295J: no deed; Inland's DST took over the owning LLCs by merger on Aug 28, 2025. Price estimated from the recorded
    # PNC mortgage ($68.75M, Hudson County Register 20250904060085730) plus the DST's equity ($71.7M, Inland, Apr 2026),
    # less about 9% of that $140.5M for selling commissions, fees and reserves (usual for Inland DSTs): about $128M.
    # The ratio (0.58; 0.56-0.59 for $124-132M) is below the towers' median either way.
    (["15802-1.01", "15802-2.01"], 128_000_000, "082825", None,
     "295J, 295 Johnston Ave (309 homes), to Inland Jersey City Multifamily DST (price estimated from mortgage + DST equity)"),
]
# Sales that set only their own lots' values and stay out of every comparables pool (Dec 8, 2026, user-approved).
# 37-45 Van Reipen Ave: five lots assessed as houses and a small apartment lot, bought together as a development
# assembly in the Journal Square 2060 zone. The price is for redevelopment rights, not houses, so its ratio (about 0.23)
# says nothing about how the city assesses other houses or development land; it is evidence only of these lots' worth.
# The price is shared out in proportion to the lots' assessments, and each lot's own-sale weight applies as usual.
OWN_ONLY_SALES = [
    (["7905-15", "7905-16", "7905-17", "7905-18", "7905-19"], 10_300_000, "022525", "res",
     "37-45 Van Reipen Ave, five lots sold together as a development site, to Huda & Hassan LLC (State: code 30, one deed; county index)"),
    # Dec 23, 2026: two more sites one buyer assembled and has since applied to redevelop (same rule as the county sales)
    (["29401-10", "29401-11", "29401-12", "29401-13", "29401-14"], 2_800_000, "071024", "com:m",
     "122-124 Ocean Ave and 87-93 Winfield Ave: five deeds the same day, $800,000 + 4 x $500,000 (Bk 9840 Pgs 549-577); 167 homes proposed in Mar 2026 (P2026-0045)"),
    (["703-29", "703-31", "703-32", "703-33"], 2_450_000, "041125", None,
     "3635 Kennedy Blvd and three lots beside it, one buyer (State: code 30, $200,000 + 3 x $750,000); 24 homes proposed in Nov 2026 (P2026-0185)"),
]
NEWS_SALES += [x for x in OWN_ONLY_SALES]
_own_only_keys = {k for x in OWN_ONLY_SALES for k in x[0]}
news_keys = set()
for keys, price, dd, grp_, note in NEWS_SALES:
    if not set(keys) & _own_only_keys: news_keys.update(keys)   # own-only sales don't displace the lots' other sales from the pools
news_keys -= {"22704-7.01"}   # 829 Garfield: its Jan 2020 sale as vacant land ($6.4M, State: usable) stays a land comparable
sales = [s_ for s_ in sales if not (set(s_["k"]) & news_keys)]
for keys, price, dd, grp_, note in NEWS_SALES:
    net = sum(d[k]["net"] for k in keys)
    yy, mm = int(dd[4:6]), int(dd[:2])
    main = max(keys, key=lambda k: d[k]["net"])
    g_ = grp_ or ("com:" + band(net))
    if not grp_: g_ = apt_group("com" if d[main]["cls"] in ("4A", "4B") else "apt" if d[main]["cls"] == "4C" else "com", _hm(d[main]), net)[1] or g_
    sales.append(dict(k=keys, g=g_, t=(2000 + yy - AY) * 12 + (mm - AM), r=net / price, price=price,
                      x=model[main]["lon"], y=model[main]["lat"], net=net, src="news", note=note,
                      own_only=bool(set(keys) & _own_only_keys)))
# Development-site sales whose lots have since been renumbered and built on (Dec 13, 2026, user-approved): compared
# with the assessment in force when they sold, from the State's record, since today's lots describe the new building.
# (keys for location only, price, deed date MMDDYY, assessment at sale, group, note). They set no lot's own value.
LAND_AT_SALE = [
    (["15906-1"], 21_500_000, "071320", 11_790_000, "land:l",
     "221 Grove St (0.52 acre, vacant), Grand LHN IV U.R. to One Grove Property (Strategic Capital), months after the JCRA "
     "named it redeveloper; now One Grove, about 200 homes (State: code 24, approvals; Jersey Digs; tax records)"),
    (["21801-2"], 6_511_834, "100422", 1_980_000, "com:m",
     "70 Mallory Ave (31,000 sq ft, zoned for 136 homes), to DHA Capital (B6 / RE-NJ, Oct 2022; State: code 24)"),
    (["21701-18"], 12_500_000, "010824", 25_512_000, "land:l",
     "212-230 Culver Ave, estate of Acrilex Inc. to a private group (IPRG / Traded, Feb 2024; the State record shows the "
     "price 100 times over, $689.7M + $560.3M); against the same $25.5M assessment as its Nov 2025 resale"),
    (["6003-1.01"], 70_000_000, "072222", 19_376_600, "land:l",
     "286 Coles St / 258-282 Sixteenth St (1.83 acres, approved for a 670-home tower), Hoboken Brownstone Co. to the Albanese "
     "Organization (RE-NJ, Jersey Digs, Oct 2022; State: code 30, lots 6003-1 and 6003-2.01 on one deed, $3.11M + $16.26M assessed)"),
]
for keys, price, dd, then_, grp_, note in LAND_AT_SALE:
    yy, mm = int(dd[4:6]), int(dd[:2])
    sales.append(dict(k=[], g=grp_, t=(2000 + yy - AY) * 12 + (mm - AM), r=then_ / price, price=price,
                      x=model[keys[0]]["lon"], y=model[keys[0]]["lat"], net=then_, src="news", note=note, lk=(keys[0], "")))
# Sales of PILOT buildings (Oct 28, user-approved). A buyer pays what the building would be worth fully taxed plus the
# value of the tax it saves until the PILOT ends, so the fully taxed value is the price less the present value of
# (full tax - PILOT) over the remaining term. Full tax = the building's own assessment (land plus the exempt building
# record, which the city keeps current just as it does a taxable one: none has been revalued since 2018) x the 2025
# rate; PILOT = the city's PILOT list (2024 billing). Both grow 3% a year, discounted at 8% (the rent-control model's
# rate). The ratio is that assessment over the fully taxed value. Rent control needs no adjustment: PILOT and taxable
# new buildings in redevelopment areas share the same exemption (Ch. 260 A(3)), and Ord. 26-089 postdates the
# valuation date. Affordable-housing PILOTs (restricted rents) and stakes without a reported building value are left out.
# Set MAYNARD_NO_PILOT_SALES=1 to run without them.
PILOT_SALES = [
    # (keys, price, deed date MMDDYY, [(assessment, PILOT 2024, end year)], homes, note)
    (["11603-31.03"], 430_000_000, "042225", [(286_069_300, 2_578_033, 2027 + 2 / 12)], 763,
     "Urby, 200 Greene St: Veris bought Ironstate's 15% for $38.5M at a ~$430M valuation (Bloomberg, MarketScreener, Apr 2025); PILOT to Feb 2027"),
    (["21902.04-4", "21902.02-4"], 121_000_000, "020325", [(48_605_000, 405_716, 2048 + 10 / 12), (56_604_600, 510_071, 2051 + 7 / 12)], 363,
     "Rivet and Rivet 26, 23 & 26 University Place Blvd, Hampshire/Claremont to Sym Investments (Jersey Digs, RE-NJ, NJBIZ, Feb 2025); "
     "PILOTs to 2048 and 2051; the land was bought from NJCU in Dec 2024 (State deeds, code 15), so the sale is fee simple"),
]
def _pv_growing(s0, n, r=0.08, g=0.03):
    q = (1 + g) / (1 + r); return s0 * (1 - q ** n) / (r - g) if n > 0 else 0.0
n_pilot_sales = 0
if os.environ.get("MAYNARD_NO_PILOT_SALES") != "1":
    for keys, price, dd, parts, homes_, note in PILOT_SALES:
        yy, mm, dday = int(dd[4:6]), int(dd[:2]), int(dd[2:4])
        t_yr = 2000 + yy + (mm - 1 + dday / 30) / 12
        av = sum(a for a, _, _ in parts)
        saved = sum(_pv_growing(a * P["tax_rate_2025"] - p * 1.03, end - t_yr) for a, p, end in parts)
        v_full = price - saved
        main = keys[0]
        sales.append(dict(k=keys, g=apt_group("apt", homes_, av)[1] or "apt", t=(2000 + yy - AY) * 12 + (mm - AM), r=av / v_full,
                          price=price, x=model[main]["lon"], y=model[main]["lat"], net=av, src="pilot",
                          note=f"{note}; PV of PILOT savings ${saved / 1e6:.1f}M, fully taxed value ${v_full / 1e6:.1f}M"))
        n_pilot_sales += 1
# Development-site sales (parking lots, vacant land, foundations, proposed buildings) sell on their approvals and are
# assessed as land or partial work, so they say little about operating office towers, hotels and malls: they are left
# out of the large-commercial comparables.
_DEV = re.compile(r"PARKING|VACANT|FOUNDATION|^PROP|^PR\.", re.I)
sales = [s_ for s_ in sales if not (s_["g"] == "com:l" and s_.get("src") != "news" and any(_DEV.search(d.get(k, {}).get("bdesc") or "") for k in s_["k"]))]   # hand-checked sales stay
n_modiv = len(sales)
# SR-1A usable sales (seven State files: deeds from mid-2019 to mid-2026; duplicates across files dropped; the 2020
# and 2021 files were added Oct 28 after checking they share the 2022-2024 layout).
# As in the State's own ratio study, each sale's ratio uses the assessment in force when it sold. (The 2022-2024 files
# order the value fields land, total, improvements; sr1a_parse.py reads them accordingly. An earlier version read the
# improvements as the total, which made old assessments look far lower than today's.) A lot's own current ratio
# (2026 assessment over its price) is kept separately for that lot, when its assessment hasn't changed by more than half
# since (no new building, demolition or split);
# homes and apartment buildings with a bigger change are skipped altogether (see below).
# Property class comes from the 2026 tax list (older files code commercial as "4").
# Lots renumbered since they sold (Dec 13, 2026): a sale on a lot that no longer exists is matched to its successor when
# there is one clear successor (the same house number, or a single commercial lot the old one merged into). The
# successor gives the sale its place and property type; the usual checks still apply (homes and apartment buildings
# whose assessment has since moved by more than half are skipped as rebuilt), and the sale sets no lot's own value.
RENUM_SR = {"18101-1": "18101-1.02", "7902-33": "7902-33.01", "17205-5": "17205-5.01", "20201-90.02": "20201-90.03",
            "27002-14": "27002-14.01", "2503-5": "2503-5.01", "9905-5": "9905-5.01", "13303-16": "13303-16.01",
            "16101-36": "16101-36.02", "703-57": "703-57.01", "24905-2": "24905-2.02", "14602-51": "14602-51.01",
            "29402-14": "29402-14.01", "30104-4": "30104-4.02", "28504-6": "28504-6.01", "1704-14": "1704-14.01"}
# Sales the State counts as market sales that recorded documents show were not sales of the whole property (Dec 22, 2026).
# 55 Jordan Ave, $47M, Apr 14, 2022: a sale and leaseback. The same day the developer (Rabsky) leased the land and building
# to its own company, 55 Jordan Tenant LLC, through Mar 14, 2121 (memorandum of lease, Bk 9665 Pg 225), then sold the
# property subject to that ground lease (deed, Bk 9665 Pg 231). The price is for the right to the ground rent.
NOT_WHOLE = {("13504-10.01", "220414"), ("13504-10", "220414")}
# 189A-191 Claremont Ave ($700,000, Mar 2026): one deed for a two-family house (191, lot 16) and the vacant lot beside it (189A,
# lot 17). The State filed it under the vacant lot but classed it as a house, so it matched neither. Filed under the house here (Dec 22, 2026).
SR_MAIN_FIX = {("23101-17", "260318"): dict(lot="00016", loc="191 CLAREMONT AVE.", tot=303000, addl=[["23101", "00017", "", 25000]])}
n_sr = collections.Counter(); _seen = set(); n_low = []
for r in SR:
    # State code 29 (Dec 8, 2026, user-approved): a market sale the State set aside only because the lot's assessment was
    # set by court judgment. The sale is real evidence for that lot, but a court-set assessment isn't typical of its
    # neighbors, so it sets only its own lot's value (a condo unit's sale, its complex's) and joins no comparables pool.
    # 1825 Kennedy Blvd and 115 Columbus Dr stay as hand-added comparables (NEWS_SALES).
    c29 = r["un"] == "N" and r["nu"].strip() == "29"
    if (r["un"] != "U" and not c29) or r["ver"] < 100000 or not (len(r["deed"]) == 6 and r["deed"].isdigit()): continue
    if int(r["deed"][:2]) < 19 or (int(r["deed"][:2]) == 19 and int(r["deed"][2:4]) < 7): continue
    if (sr_key(r), r["deed"]) in NOT_WHOLE: continue
    sig = (r["block"], r["bsuf"], r["lot"], r["lsuf"], r["qual"], r["deed"], r["ver"])
    if sig in _seen: continue
    _seen.add(sig)
    k = sr_key(r)
    if (k, r["deed"]) in SR_MAIN_FIX:                  # recorded under the wrong lot of the deed: swap the main and listed lots
        r = dict(r, **SR_MAIN_FIX[(k, r["deed"])]); k = sr_key(r)
    _renum = False
    if k not in model and k in RENUM_SR: k, _renum = RENUM_SR[k], True
    if k not in model or k in pilot or k not in d or k in news_keys: continue
    if k in MIXED:
        # a complex that mixes regularly taxed and PILOT / abated units: only sales of units that are regularly taxed
        # today and were assessed about the same when sold (Oct 28; e.g. 1 Shore Lane, 20 Newport Pkwy, 201 Marin Blvd)
        _u = (d[k].get("reg_quals") or {}).get(r["qual"])
        if not (r["qual"].startswith("C") and _u and 0.67 < r["tot"] / _u < 1.5): continue
    if r.get("addl_unknown"): continue                 # multi-lot deed in a 2022-2024 file: other lots' values unknown
    then = r["tot"] + sum(a[3] for a in r["addl"])
    if then <= 0: continue
    own_r = None
    if r["qual"].startswith("C"):
        gk = "condo"
    else:
        keys = [k] + [sr_key(dict(block=a[0][:5], bsuf=a[0][5:].strip(), lot=a[1][:5], lsuf=a[1][5:].strip())) for a in r["addl"] if a[0]]
        if any(kk in pilot for kk in keys): continue
        cl = d[k]["cls"]
        # a lot sold as vacant land and built on since as a condo building still counts as a land sale (Dec 13, 2026:
        # 10 such sales, e.g. 275 Second St, 307 Bergen Ave, 9 Monitor St, had been dropped as condo records)
        if cl not in TAXABLE or (condo_rec(d[k]) and r["cls"] != "1"): continue
        # vacant land: land sold as class 1. A lot built on since (a house or apartment building now) still counts as a
        # vacant-land sale against its land assessment at the time, as in the State's study (Nov 25, 2026: 24 such sales,
        # e.g. 122 New York Ave, 307 Bergen Ave, 124 Glenwood Ave, had been dropped as house sales whose assessment changed).
        sold_land = r["cls"] == "1"
        if cl == "1" and (not sold_land or any((d.get(kk) or {}).get("cls") != "1" for kk in keys)): continue
        cur = sum((d.get(kk) or {}).get("net") or 0 for kk in keys)
        stable = cur > 0 and 0.67 < cur / then < 1.5
        if stable and len(keys) == 1 and not (sold_land and cl != "1") and not _renum: own_r = cur / r["ver"]
        if cl == "1" or sold_land:
            g = "land"; gk = land_group(then)
        else:
            g = TAXABLE[cl]; gk = "com:" + band(then) if g == "com" else g
            g, _ag = apt_group(g, _hm(d[k]), then); gk = _ag or gk
        # Homes and apartment buildings whose assessment has since changed by more than half were usually rebuilt or
        # gut-renovated around the sale, so the old assessment and the new price describe different buildings: skip.
        # Commercial sales are kept either way, since the city raising a sold property's assessment is the very
        # pattern the at-sale ratio guards against.
        if g in ("res", "apt") and not stable: continue
    rt = then / r["ver"]
    # Dec 22, 2026 (user): a price more than 1 / 0.15 times the assessment says nothing about other lots, but it is the best
    # evidence for its own when the lot is one vacant or commercial parcel whose assessment hasn't changed since (e.g. the
    # empty 3037-3041 Kennedy Blvd, $6.75M in May 2026). It sets that lot's value in full and joins no comparables pool.
    if 0 < rt <= 0.15 and own_r and gk not in RES_G:
        sales.append(dict(k=[k], cx=None, g=gk, t=sr_t(r["deed"]), r=rt, own_r=own_r, lk=(k, r["qual"]), price=r["ver"], x=model[k]["lon"],
                          y=model[k]["lat"], net=then, src="sr1a", own_only=True, own_full=True, note="price over 6.7 times the assessment: sets only this lot's value, in full"))
        n_low.append((k, r["ver"], r["deed"])); continue
    if not 0.15 < rt < 2.5: continue
    if gk in RES_G and not RES_BAND[0] < rt < RES_BAND[1]: n_res_band += 1; continue
    sales.append(dict(k=[k] if (gk != "condo" and own_r) else [], cx=k if gk == "condo" else None, g=gk, t=sr_t(r["deed"]), r=rt,
                      own_r=own_r, lk=(k, r["qual"]), price=r["ver"], x=model[k]["lon"], y=model[k]["lat"], net=then,
                      src="sr1a", own_only=c29, note="State code 29 (assessment set by court judgment): own lot only" if c29 else None))
    n_sr["code29" if c29 else gk] += 1
# State code 30 deeds (several parcels on one deed) whose every lot is on the record (Dec 13, 2026, user-approved): the
# State sets them aside because no single lot's price is known, but pooled they are one sale, the deed's price against
# the lots' assessments at the time, as for the multi-lot deeds the State counts. A deed is kept when it lists 2+ lots
# (on one record, or on several records the same day; where those records give different prices, the prices are the
# deed's allocation and are added up), every lot is in today's tax list and none is a PILOT. The property type is the
# biggest lot's today; the usual checks apply (homes and apartment buildings whose assessment has since moved by more
# than half are skipped as rebuilt; ratio limits). Such a sale sets no lot's own value. MAYNARD_NO_CODE30=1 turns it off.
_c30 = collections.defaultdict(list); _c30seen = set()
for r in SR:
    if r["un"] != "N" or r["nu"].strip() != "30" or r["qual"].startswith("C") or not r["deed"].isdigit(): continue
    if int(r["deed"][:2]) < 19 or (int(r["deed"][:2]) == 19 and int(r["deed"][2:4]) < 7) or r.get("addl_unknown"): continue
    _sg = (sr_key(r), r["deed"], r["ver"])
    if _sg in _c30seen: continue
    _c30seen.add(_sg); _c30[(r["deed"], r["rec_date"], r["block"])].append(r)
# records of one deal can sit in different blocks (each listing the other's lots): merge groups of the same day that
# share a lot, adding up their prices where they differ (310 Washington St / 1 Evertrust Plaza: $110.8M + $42.2M)
_c30m = {}
for (dd_, _rd, _bl), rs in _c30.items():
    _ks = {sr_key(r) for r in rs} | {sr_key(dict(block=a[0][:5], bsuf=a[0][5:].strip(), lot=a[1][:5], lsuf=a[1][5:].strip())) for r in rs for a in r["addl"]}
    hit = next((g_ for g_ in _c30m if g_[0] == dd_ and _c30m[g_]["keys"] & _ks), None)
    if hit: _c30m[hit]["rs"] += rs; _c30m[hit]["keys"] |= _ks
    else: _c30m[(dd_, _rd, _bl)] = dict(rs=list(rs), keys=set(_ks))
n_code30 = collections.Counter(); n_equal = []
for (dd_, _rd, _bl), _gv in ([] if os.environ.get("MAYNARD_NO_CODE30") == "1" else _c30m.items()):
    rs = _gv["rs"]
    then_by = {}
    for r in rs:
        then_by[sr_key(r)] = r["tot"]
        for a in r["addl"]:
            then_by.setdefault(sr_key(dict(block=a[0][:5], bsuf=a[0][5:].strip(), lot=a[1][:5], lsuf=a[1][5:].strip())), a[3])
    keys = sorted(then_by)
    if len(keys) < 2 or any(kk not in model or kk not in d or kk in pilot or kk in news_keys or kk in _own_only_keys for kk in keys): continue
    if any(condo_rec(d[kk]) for kk in keys): continue
    # Records of the same price that share a lot are one price listed twice; records of separate lots are the deed's allocation and
    # are all added up, equal amounts included (Dec 23, 2026: equal shares had been counted once, e.g. $500,000 on each of four
    # Winfield Ave lots). Where every record shows the same price, it could be the whole price repeated or each lot's own: left out.
    _un = []
    for r in rs:
        _lk = {sr_key(r)} | {sr_key(dict(block=a[0][:5], bsuf=a[0][5:].strip(), lot=a[1][:5], lsuf=a[1][5:].strip())) for a in r["addl"]}
        _h = next((u for u in _un if u[0] == r["ver"] and u[1] & _lk), None)
        if _h: _h[1].update(_lk)
        else: _un.append((r["ver"], _lk))
    if len(_un) > 1 and len({u[0] for u in _un}) == 1: n_equal.append((keys, _un[0][0])); continue
    price = sum(u[0] for u in _un)
    then = sum(then_by.values())
    if price < 100000 or then <= 0: continue
    main = max(keys, key=lambda kk: d[kk]["net"]); cl = d[main]["cls"]
    if cl not in TAXABLE: continue
    sold_land = all(r["cls"] == "1" for r in rs)
    cur = sum(d[kk]["net"] or 0 for kk in keys); stable = cur > 0 and 0.67 < cur / then < 1.5
    if cl == "1" and not sold_land: continue
    if sold_land: g = "land"; gk = land_group(then)
    else:
        g = TAXABLE[cl]; gk = "com:" + band(then) if g == "com" else g
        g, _ag = apt_group(g, sum(_hm(d[kk]) for kk in keys), then); gk = _ag or gk
        if g in ("res", "apt") and not stable: continue
    if gk in ("com:l", "apt:l"): continue    # $10M+ buildings: those pools stay hand-checked (every $8M+ deed checked against the news)
    rt = then / price
    if not 0.15 < rt < 2.5: continue
    if gk in RES_G and not RES_BAND[0] < rt < RES_BAND[1]: continue
    sales.append(dict(k=[], g=gk, t=sr_t(dd_), r=rt, own_r=None, lk=(main, ""), price=price, x=model[main]["lon"],
                      y=model[main]["lat"], net=then, src="sr1a",
                      note="State code 30, %d lots on one deed (%s), pooled" % (len(keys), "; ".join(keys))))
    n_code30[gk] += 1
print("below the 0.15 cutoff, own lot only:", n_low)
print("code-30 multi-lot deeds pooled:", dict(n_code30), "| left out, one price on every lot:", n_equal)
# County register sales (Dec 22, 2026): deeds of $100,000+ recorded after the State's file ends, screened the way the State
# screens its own (county_sales.py). Assessed at the 2026 tax list, in force when they sold. Many prices are the middle of
# a range up to ~5% wide. Same groups, limits and own-sale weight as the State's sales; sites assembled for redevelopment
# set only their own lots' values. Months to the valuation date use the recording date less 17 days, the State files' median lag.
n_county = collections.Counter(); county_used = {}
for x_ in COUNTY["sales"]:
    ks, then = x_["keys"], x_["net"]; k = max(ks, key=lambda kk: (d.get(kk) or {}).get("net") or 0)
    if any(kk in news_keys and kk not in ("22704-7.01",) or kk in _own_only_keys for kk in ks): county_used[x_["instruments"][0]] = "lot already has a hand-checked sale"; continue
    if then <= 0 or k not in model: continue
    if x_["qual"]: gk = "condo"
    else:
        cl = d[k]["cls"]
        if cl not in TAXABLE or any(condo_rec(d[kk]) for kk in ks): county_used[x_["instruments"][0]] = "condo complex or class the model doesn't rate"; continue
        if cl == "1" and any(d[kk]["cls"] != "1" for kk in ks) and not x_["own_only"]: county_used[x_["instruments"][0]] = "mixed land and buildings"; continue
        if cl == "1": gk = land_group(then)
        else:
            g = TAXABLE[cl]; gk = "com:" + band(then) if g == "com" else g
            gk = apt_group(g, sum(_hm(d[kk]) for kk in ks), then)[1] or gk
        gk = x_.get("group") or gk
    rt = then / x_["price"]
    lim = RES_BAND if gk in RES_G else (0.15, 2.5)
    if not lim[0] < rt < lim[1]:
        for i_ in x_["instruments"]: county_used[i_] = "price out of line with the assessment (ratio %.2f, limits %.2f-%.2f)" % (rt, *lim)
        n_county["outside limits"] += 1; continue
    if gk in ("com:l", "apt:l") and not x_["own_only"]:
        for i_ in x_["instruments"]: county_used[i_] = "$10M+ building: needs a hand check"
        continue
    single = len(ks) == 1 and gk != "condo"
    sales.append(dict(k=ks if (single or x_["own_only"]) else [], cx=k if gk == "condo" else None, g=gk, t=iso_t(x_["sold"]), r=rt, own_r=rt if (single or x_["own_only"]) else None,
                      lk=(k, x_["qual"]), price=x_["price"], x=model[k]["lon"], y=model[k]["lat"], net=then, src="county", own_only=x_["own_only"],
                      note=x_["note"] + ("" if x_["exact"] else "; approximate price"), instruments=x_["instruments"]))
    n_county["own lots only" if x_["own_only"] else gk] += 1
print("county register sales:", dict(n_county))
# Commercial price trend for the months before the last year (Oct 2026 audit): fitted on the small and mid-size
# commercial sales themselves (State SR-1A and tax list, about 290), as the drift of assessment / price over time while
# assessments stay put. It had been fitted on the ~120 tax-list sales of every kind, which moved from about 2.3% to
# 1.2% a year when 8 of them were found to be duplicates of non-market deeds, enough to shift every estimate.
A = np.array([[s["t"], math.log(s["r"])] for s in sales if s["g"] in ("com:s", "com:m") and s.get("src") != "news" and not s.get("own_only")])
slope, icpt = np.polyfit(A[:, 0], A[:, 1], 1)
growth_sales = math.exp(-12 * slope) - 1
# Time index. The State's average ratio fell from 72.82% (sales Jul 2024 - Jun 2025, midpoint Jan 2025) to 66.69% (sales
# Jul 2025 - Jun 2026, midpoint Jan 2026); existing assessments barely moved, so market values rose about
# 72.82/66.69 - 1 = 9.2% over the year to Jan 2026. Sales from the 12 months before Jan 2026 are moved up at that rate,
# and later sales back down at it; older sales add the sales' own trend
# for the earlier months (commercial and apartment sales; homes and condos use Zillow, below).
G_STATE = P["avg_ratio_ty2026"] / P["avg_ratio_ty2027"] - 1
m_state, m_sales = math.log(1 + G_STATE) / 12, -slope
for s in sales:
    back = -s["t"]                                     # months before the valuation date (negative = after)
    lg = (min(back, 12) * m_state + max(back - 12, 0) * m_sales) if back > 0 else back * m_state
    s["ra"] = s["r"] * math.exp(-lg)                   # ratio as if sold on the valuation date
growth = G_STATE
# Zillow Home Value Index by ZIP (middle tier, all homes; user upload Oct 2026). Homes, condos and apartment buildings
# are moved to the valuation date with their own ZIP's index instead of the citywide rate; commercial keeps the citywide rate.
# ZIP of each lot: owner-occupied lots carry their ZIP in the owner's mailing address; every other lot takes the most
# common ZIP among its 15 nearest such lots. 07310 (Newport) has too few owner-occupied lots and a new-condo-driven
# jump in its index after 2025, so it uses 07302's series.
ZH = {x["name"]: {m_[:7]: v for m_, v in x["series"].items()} for x in json.load(open(W + "reval/zhvi_jc.json"))["zip"]}
ZH["07310"] = ZH["07302"]
_lab = json.load(open(W + "reval/zip_labels.json"))
_zt = cKDTree(np.array([(a, b) for a, b, _ in _lab]))
def zip_of(lon, lat):
    _, ii = _zt.query((lon * 0.7577, lat), k=15)
    return collections.Counter(_lab[i][2] for i in np.atleast_1d(ii)).most_common(1)[0][0]
def month_of(t):   # months from the valuation date -> 'YYYY-MM'
    mm = AM + t; yy = AY + (mm - 1) // 12; mm = (mm - 1) % 12 + 1
    return f"{yy:04d}-{mm:02d}"
n_zhvi = 0
# analysis hook: our own sales-based index (hedonic or smoothed) by neighborhood, fiscal-year points at each year's
# January midpoint, log-linear between them (extrapolated past the ends)
def _load_alt():
    fn = {"hedonic": "price_index.json", "smooth": "price_index_rw.json"}.get(os.environ.get("VAL_TIME", "current").split("_")[0])
    if not fn: return None
    pj = json.load(open(W + "reval/" + fn))
    def pts(ser): return [(int(p_["year"]) * 12 + 0, math.log(p_["idx"] / 100)) for p_ in ser if p_.get("idx")]
    out = {}
    for sg in ("all", "house", "condo"):
        seg = pj["segments"][sg]
        o = {h: pts(v["series"]) for h, v in seg["hoods"].items() if sum(1 for p_ in v["series"] if p_.get("idx")) >= 4}
        o["__city"] = pts(seg["city"]); out[sg] = o
    return out
_ALT = _load_alt()
_LH = json.load(open(W + "reval/lot_hood.json")); _HR = json.load(open(W + "reval/hood_rename.json"))
def _alt_index(s, mk):
    h = None
    for k_ in s.get("k", []):
        h = _LH.get(k_)
        if h: break
    A_ = _ALT["house" if s["g"] == "res" else "condo" if s["g"] == "condo" else "all"]   # houses / condo units / apartments
    p = A_.get(h) or A_["__city"]
    def at(m):
        if m <= p[0][0]: (m0, v0), (m1, v1) = p[0], p[1]
        elif m >= p[-1][0]: (m0, v0), (m1, v1) = p[-2], p[-1]
        else:
            j = max(i for i in range(len(p)) if p[i][0] <= m); (m0, v0), (m1, v1) = p[j], p[j + 1]
        return v0 + (v1 - v0) * (m - m0) / (m1 - m0)
    y, mo = int(mk[:4]), int(mk[5:7]); m = y * 12 + mo - 1
    return math.exp(at(m) - at(AY * 12 + AM - 1))      # ratio x I(sale month) / I(Jan 2026), as for Zillow
for s in sales:
    if s["g"] in ("res", "condo", "apt", "apt:l"):
        z = zip_of(s["x"], s["y"]); ser = ZH.get(z)
        mk = month_of(s["t"])
        if ser and mk > max(ser): mk = max(ser)   # sold after the Zillow series ends: latest month available (Dec 22, 2026)
        if ser and mk in ser and ANCHOR in ser:
            s["ra"] = s["r"] * ser[mk] / ser[ANCHOR]; s["zip"] = z; n_zhvi += 1
            if _ALT: s["ra"] = s["r"] * _alt_index(s, mk)
        if os.environ.get("VAL_TIME") == "none": s["ra"] = s["r"]
# Flips. A home, condo unit or apartment building that sold within the previous 24 months for at least 40% less, after
# allowing for the ZIP's price trend, was very likely renovated in between; its assessment still describes the house
# before the work, so the resale would make the area look under-assessed. The resale is skipped (the earlier sale stays
# if it was a market sale). Earlier sales come from every SR-1A deed, market or not, back to mid-2019.
_prior = collections.defaultdict(list)
for r in SR:
    if r["ver"] >= 50000 and len(r["deed"]) == 6 and r["deed"].isdigit():
        _prior[(sr_key(r), r["qual"])].append((sr_t(r["deed"]), r["ver"]))
for x_ in COUNTY["all_deeds"]: _prior[(x_["key"], x_["qual"])].append((iso_t(x_["sold"]), x_["price"]))
def is_flip(s):
    if s["g"] not in ("res", "condo", "apt", "apt:l") or "lk" not in s: return False
    ser = ZH.get(s.get("zip") or "")
    for t0, p0 in _prior.get(s["lk"], []):
        if not (1 <= s["t"] - t0 <= 24): continue
        gr = ser[month_of(s["t"])] / ser[month_of(t0)] if ser and month_of(t0) in ser and month_of(s["t"]) in ser else 1
        if s["price"] >= 1.4 * p0 * gr: return True
    return False
_fl = [s for s in sales if is_flip(s)]
n_flips = collections.Counter(s["g"] for s in _fl)
for s in _fl:
    for i_ in s.get("instruments", []): county_used[i_] = "resold within 24 months for 40%+ more (likely renovated)"
sales = [s for s in sales if not is_flip(s)]
for s in sales:
    for i_ in s.get("instruments", []): county_used[i_] = "used" + (" for its own lots only" if s.get("own_only") else "") + (": " + s["g"])
json.dump(county_used, open(OUT + "county_used.json", "w"))
# Time check on the adjustment (Oct 28, when the 2020 and 2021 State files took the sales back to mid-2019). After the
# adjustments above, sales from any period should show about the same ratio as the latest ones, since assessments barely
# moved. They didn't: home sales from 2019-2021 still came out ~5-15% higher (ZIP-level Zillow values rose less than
# the sold homes' prices), and commercial sales, whose raw ratio fell from ~0.95 in 2019 to ~0.65 by 2021 and then stayed
# flat, were pushed too low for 2021-2022 by the single straight-line trend. So each family of sales (homes, condo units,
# apartment buildings, commercial and land) gets a residual index by half-year: the median adjusted ratio in that
# half-year against the median of the latest sales (Jan 2025 on), taken out of every older sale. A half-year with fewer
# than 15 sales borrows the half-years either side.
_FAM = {"res": "res", "condo": "condo", "apt": "apt", "apt:l": "apt", "com:s": "com", "com:m": "com", "com:l": "com",
        "land": "com", "land:l": "com"}
def _half(t): return (AY * 12 + AM - 1 + t) // 6   # half-year bucket (Jan-Jun / Jul-Dec)
TIME_RESID = {}
for fam in set(_FAM.values()):
    ss = [s for s in sales if _FAM[s["g"]] == fam and s.get("src") not in ("news", "pilot") and not s.get("own_only")]
    ref = [math.log(s["ra"]) for s in ss if s["t"] >= -12]
    if len(ref) < 10: continue
    ref_m = float(np.median(ref))
    byb = collections.defaultdict(list)
    for s in ss:
        if s["t"] < -12: byb[_half(s["t"])].append(math.log(s["ra"]))
    for b in byb:
        pool, w = list(byb[b]), 1
        while len(pool) < 15 and w <= 3:
            pool = [v for bb in range(b - w, b + w + 1) for v in byb.get(bb, [])]; w += 1
        TIME_RESID[(fam, b)] = float(np.median(pool)) - ref_m
# Dec 8, 2026: homes and condo units get the same residual index by ZIP (07310 with 07302, as for its Zillow series),
# because Zillow's ZIP values understate growth by different amounts in different ZIPs: after the citywide step, older
# downtown condo sales still came out ~9% too high against recent ones and Heights condo sales ~12% too low. A ZIP's own
# index is used where it has 10+ recent sales; otherwise the citywide one above.
_ZG = lambda z: "07302" if z == "07310" else z
TIME_RESID_Z = {}
for fam in ("res", "condo"):
    for zg in sorted({_ZG(s.get("zip")) for s in sales if s.get("zip")}):
        ss = [s for s in sales if _FAM[s["g"]] == fam and s.get("zip") and _ZG(s["zip"]) == zg and s.get("src") not in ("news", "pilot") and not s.get("own_only")]
        ref = [math.log(s["ra"]) for s in ss if s["t"] >= -12]
        if len(ref) < 10: continue
        ref_m = float(np.median(ref))
        byb = collections.defaultdict(list)
        for s in ss:
            if s["t"] < -12: byb[_half(s["t"])].append(math.log(s["ra"]))
        for b in byb:
            pool, w = list(byb[b]), 1
            while len(pool) < 15 and w <= 3:
                pool = [v for bb in range(b - w, b + w + 1) for v in byb.get(bb, [])]; w += 1
            TIME_RESID_Z[(fam, zg, b)] = float(np.median(pool)) - ref_m
def _resid(s):
    fam = _FAM[s["g"]]
    if fam in ("res", "condo") and s.get("zip"):
        v = TIME_RESID_Z.get((fam, _ZG(s["zip"]), _half(s["t"])))
        if v is not None: return v
    return TIME_RESID.get((fam, _half(s["t"])), 0.0)
_VT = os.environ.get("VAL_TIME", "current")
for s in sales:
    if _VT in ("noresid", "none", "hedonic_raw", "smooth_raw"): break
    if s["t"] < -12: s["ra"] *= math.exp(-(_resid(s) if _VT != "cityresid" else TIME_RESID.get((_FAM[s["g"]], _half(s["t"])), 0.0)))

# ---- local ratios
# Comparables come from the same kind of property; commercial property is matched by size as well, since storefront
# sales say little about office towers. Search radius widens for the scarcer groups; the large group is citywide.
_KN = int(os.environ.get("VAL_K", 25)); _MIN = int(os.environ.get("VAL_MIN", 8)); _OW = float(os.environ.get("VAL_OWN", 0.5)); _CX = float(os.environ.get("VAL_CXK", 3))
RADIUS = {"land": 2500, "land:l": 1e9, "res": 1200, "apt": 1200, "apt:l": 1e9, "condo": 1200, "com:s": 1200, "com:m": 2500, "com:l": 1e9}
RADIUS = {g_: (v_ * float(os.environ.get("VAL_RAD", 1)) if v_ < 1e8 else v_) for g_, v_ in RADIUS.items()}
by_g = collections.defaultdict(list)
for s_ in sales:
    if not s_.get("own_only"): by_g[s_["g"]].append(s_)          # own-only sales set just their own lots' values
trees = {g: (cKDTree(np.array([xy(s_["x"], s_["y"]) for s_ in v])), v) for g, v in by_g.items()}
city_med = {g: float(np.median([s_["ra"] for s_ in v])) for g, v in by_g.items()}
SZB = {g_: b_ for g_, b_ in (("apt", -0.1312), ("com:m", -0.2764)) if g_ in os.environ.get("VAL_SIZE", "").split(",")}
def _size(ks, grp):
    ks = [k_ for k_ in ks if k_ in model or k_ in d]
    if grp == "apt":
        h_ = sum(_hm(d.get(k_) or {}) for k_ in ks); return h_ if h_ > 0 else None
    fa = sum((model.get(k_) or {}).get("area_sqft") or 0 for k_ in ks) * max(max([((model.get(k_) or {}).get("stories") or 0) for k_ in ks] or [0]), 1)
    return fa if fa > 0 else None
SZMED = {}
for g_ in SZB:
    for s_ in by_g[g_]: s_["sz"] = _size(s_["k"] or [s_["lk"][0]], g_)
    SZMED[g_] = float(np.median([s_["sz"] for s_ in by_g[g_] if s_.get("sz")]))
own = {}
_own_t = {}; own_full = set(); sale_of = {}
for s_ in sorted(sales, key=lambda s: (bool(s.get("own_only")), s["t"] if s.get("own_full") else -1e9)):
    # pooled sales set own values in list order, as before; an own-only sale then replaces a lot's own value unless
    # that lot has a newer pooled sale
    for k_ in s_["k"]:
        if s_.get("own_only") and k_ in own and not _own_t.get(k_, {}).get("oo") and _own_t[k_]["t"] > s_["t"]: continue
        sale_of[k_] = s_
        own[k_] = s_["ra"] * (s_["own_r"] / s_["r"] if s_.get("own_r") else 1); _own_t[k_] = dict(t=s_["t"], oo=bool(s_.get("own_only"))); (own_full.add if s_.get("own_full") else own_full.discard)(k_)
cx_units = collections.defaultdict(list)
for s_ in sales:
    if s_.get("cx"): cx_units[s_["cx"]].append(s_["ra"])

# neighborhoods from the user's polygons with the user's names (hoods.py); the city field otherwise
LOT_HOOD = json.load(open(W + "reval/lot_hood.json"))
# ward: the buildout data, else the city parcel map, else the nearest lot with a ward (Oct 2026 fix: 7 lots had none,
# e.g. 227 Belvidere Ave, 45-47 Country Village Rd, 693 Marin Blvd)
_wk = [x for x in model.values() if x.get("ward")]; _wt = cKDTree(np.array([(x["lon"] * 0.7577, x["lat"]) for x in _wk]))
import sys as _sys; _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ward_grid import LOT_OVERRIDE as _WARD_FIX     # lots in a large parcel split by the ward line (ward_grid.py)
def ward_of(k, x):
    return _WARD_FIX.get(k) or x.get("ward") or (_GP.get(k) or {}).get("ward") or _wk[_wt.query((x["lon"] * 0.7577, x["lat"]))[1]]["ward"]
HOOD_RENAME = json.load(open(W + "reval/hood_rename.json"))
lots = []
# Owners' bills for the "typical home bill" (Oct 28, user request: one view for houses and condos). A house lot is one
# bill; a condo complex contributes each regularly taxed unit's own tax from the tax list (or, where its records
# describe whole buildings, as at Port Liberte, the complex's tax spread evenly over its homes). Apartment buildings
# are left out: tenants get no tax bill.
def _home_bills(r, is_common):
    if r["cls"] != "2" or not (r.get("lasttax") or 0) > 0: return []
    if not is_common: return [r["lasttax"]]
    # A unit's bill is its assessment x last year's rate (2.335%, which is exactly what every house was billed), so
    # units added or reassessed part-way through the year count at a full year. Parking spaces and storage units, also
    # filed as condo units, are left out: under $50,000 or a quarter of the complex's median unit.
    un = [a for a, _ in (r.get("unit_tax") or [])]
    if un:
        cut = max(50_000, 0.25 * float(np.median(un)))
        un = [a for a in un if a >= cut]
    if un: return [a * P["tax_rate_2025"] for a in un]            # in mixed complexes, only the regularly taxed units
    h = r.get("quals") or 0
    return [r["lasttax"] / h] * h if h and not r.get("pilot_part") else []
for k, x in model.items():
    r = d.get(k)
    if not r or r["cls"] not in TAXABLE or (r.get("net") or 0) <= 0: continue
    if k in pilot or (x.get("abated_likely") and k not in FULLTAX): continue
    g = TAXABLE[r["cls"]]
    is_common = condo_rec(r)
    if k in RENTAL_ON_CONDO_LOT: is_common, g = False, "apt"
    gk = "com:" + band(r["net"]) if g == "com" else ("condo" if (is_common and g == "res") else g)
    _ag = apt_group(g, _hm(r), r["net"])[1]; gk = _ag or gk
    # Vacant land, including construction sites the tax list still files as land ("PROP.42S-887U": a planned building,
    # assessed on its land only), is compared with vacant-land sales, citywide within 2.5 km (Oct 2026 fix; it had taken
    # the house ratio). Planned homes are not counted as homes.
    if r["cls"] == "1": gk = land_group(r["net"])
    if cls1_building(r): g, gk = "apt", (apt_group("apt", _hm(r), r["net"])[1])
    tree, v = trees[gk]
    q = xy(x["lon"], x["lat"])
    # Ties at the cut-off (two sales of the same lot, or condo units of one complex, share a location) are broken by
    # distance, then the newer sale first, then the sale's position in the list, so the 25 chosen don't depend on how the
    # search tree happens to be built (Dec 8, 2026: adding one sale had swapped a tied pair 5 km away, moving lots ~12%).
    _ii = tree.query_ball_point(q, RADIUS[gk]) if RADIUS[gk] < 1e8 else range(len(v))
    _xy = tree.data
    _c = sorted(((float(np.hypot(*(_xy[i] - q))), i) for i in _ii), key=lambda p: (round(p[0], 3), -v[p[1]]["t"], p[1]))[:_KN]
    near = [v[i]["ra"] for dd_, i in _c if dd_ <= RADIUS[gk]]; _cm = city_med[gk]
    if gk in SZB:
        _z = _size([k], gk)
        if _z:
            near = [v[i]["ra"] * ((_z / v[i]["sz"]) ** SZB[gk] if v[i].get("sz") else 1) for dd_, i in _c if dd_ <= RADIUS[gk]]; _cm *= (_z / SZMED[gk]) ** SZB[gk]
    if len(near) >= _MIN:
        loc = float(np.median(near))
    else:
        w = len(near) / _MIN
        loc = (w * float(np.median(near)) if near else 0) + (1 - w) * _cm
    rl = own[k] if k in own_full else _OW * own[k] + (1 - _OW) * loc if k in own else loc
    if gk == "condo" and k in cx_units:      # the complex's own unit sales, weighted by how many there are
        u_ = cx_units[k]; w_ = len(u_) / (len(u_) + _CX)
        rl = w_ * float(np.median(u_)) + (1 - w_) * loc
    lots.append(dict(k=k, g=g, cls=r["cls"], net=r["net"], bill=r.get("lasttax") or 0, hb=_home_bills(r, is_common), x=x["lon"], y=x["lat"], loc=loc, own_ra=own.get(k), gk_=gk,
                     hood=LOT_HOOD.get(k) or HOOD_RENAME.get(x.get("hood"), x.get("hood")) or "", ward=ward_of(k, x), addr=x.get("addr") or "", r=rl, n=len(near),
                     common=is_common, gk=gk,
                     # apartment and mixed-use towers the tax list files as commercial (class 4A/4B) but whose records
                     # describe 5+ homes, e.g. 270 Johnston Ave (169), 1 Harborside Pl (296), 31 River Ct (444): counted
                     # as residential in the views and tables (Oct 2026 audit: about 470 lots, 27,000 homes)
                     ru=(r["cls"] in ("4A", "4B") and _hm(r) >= 5) or cls1_building(r),
                     homes=(r.get("quals") or 0) if is_common else 0 if (r["cls"] == "1" and not cls1_building(r)) else max(r.get("homes") or 0, 1 if r["cls"] == "2" else 0),
                     sold=k in own,
                     # sales behind the estimate: the lot's own, plus its condo units' (Oct 28: the area cards counted only the first)
                     ns=(1 if k in own else 0) + len(cx_units.get(k, [])) if gk == "condo" else (1 if k in own else 0)))
# ---- value tiers within a neighborhood (Oct 28, user-approved)
# Each lot takes its neighbors' median ratio, which assumes the city assessed bigger and smaller, plainer and fancier
# homes alike. The standard test (IAAO price-related bias: within a neighborhood, how the sale ratio moves as value
# doubles, with value taken as the average of price and assessment / median ratio so neither side biases it) shows that
# holds citywide (-0.04, inside the +/-0.05 standard) but not everywhere: in Country Village the ratio falls ~22% per
# doubling, i.e. its more valuable (larger, expanded or updated) houses are assessed little above the standard ones.
# Where a neighborhood's own house sales show the pattern clearly (30+ sales, |t| >= 2, the usual 95% test), each house's neighbor ratio
# is tilted by its assessment's position in the neighborhood: ratio x 2^(b x log2(assessment / neighborhood median)),
# with b shrunk toward zero by n / (n + 50) and capped at +/-0.3, and the position held to the range the neighborhood's
# sales cover (so an outsized record, e.g. a $38M building filed as a class 2 house, isn't extrapolated). A house's own sale, where it has one, is left as is.
# The neighborhood's houses are then rescaled to keep their total market value, so the tilt spreads the change within
# the neighborhood rather than adding to it.
TIER_B = {}; TIER_X = {}
_hs = collections.defaultdict(list)
for s_ in sales:
    if s_["g"] != "res" or s_.get("src") in ("news", "pilot") or s_.get("own_only"): continue
    k0 = (s_.get("lk") or (s_["k"][0] if s_["k"] else None, ""))[0]
    hd = LOT_HOOD.get(k0)
    if hd: _hs[hd].append(s_)
for hd, ss in _hs.items():
    if len(ss) < 30: continue
    mr = float(np.median([s_["ra"] for s_ in ss]))
    v = np.array([0.5 * (s_["net"] / mr) + 0.5 * (s_["net"] / s_["ra"]) for s_ in ss])
    xv = np.log2(v / np.median(v)); yv = np.log(np.array([s_["ra"] for s_ in ss]) / mr)
    A_ = np.c_[xv, np.ones_like(xv)]; coef, res_, *_ = np.linalg.lstsq(A_, yv, rcond=None)
    sig2 = float(res_[0]) / (len(xv) - 2) if len(res_) else float(np.var(yv)); se = math.sqrt(sig2 / max(((xv - xv.mean()) ** 2).sum(), 1e-9))
    b_ = float(coef[0])
    if abs(b_ / se) >= 2.0:
        TIER_B[hd] = max(-0.3, min(0.3, b_ * len(ss) / (len(ss) + 50)))
        TIER_X[hd] = (float(np.percentile(xv, 2.5)), float(np.percentile(xv, 97.5)))   # range the sales cover
_byh = collections.defaultdict(list)
for l in lots:
    if l["gk_"] == "res" and l["cls"] == "2" and l["hood"] in TIER_B and os.environ.get("MAYNARD_NO_TIERS") != "1": _byh[l["hood"]].append(l)
for hd, ls in _byh.items():
    medA = float(np.median([l["net"] for l in ls])); b_ = TIER_B[hd]
    before = sum(l["net"] / l["r"] for l in ls)
    for l in ls:
        lo_, hi_ = TIER_X[hd]
        loc_t = l["loc"] * 2 ** (b_ * min(max(math.log2(l["net"] / medA), lo_), hi_))   # no extrapolation past the sales
        l["r"] = _OW * l["own_ra"] + (1 - _OW) * loc_t if l["own_ra"] else loc_t
    f_ = sum(l["net"] / l["r"] for l in ls) / before
    for l in ls: l["r"] *= f_
# sensitivity hook: MAYNARD_COML_RATIO=0.60 sets the large-commercial group's median ratio (scales every com:l lot's ratio)
if os.environ.get("MAYNARD_COML_RATIO"):
    _cl = [l for l in lots if l["gk_"] == "com:l"]
    _m = float(np.median([l["r"] for l in _cl])); _f = float(os.environ["MAYNARD_COML_RATIO"]) / _m
    for l in _cl: l["r"] *= _f
    print("com:l median ratio %.3f scaled by %.3f" % (_m, _f))
# Occupancy adjustment for large offices (Nov 24, 2026). The large-commercial comparables mix full and half-empty towers,
# so a tower with a reported occupancy well below the market's is valued as if typical. Where a current occupancy is
# reported, value is scaled by (occupancy / 85%) ^ 1.3, capped at 1 and floored at 0.25 (land and shell). Checked against
# the sales: Harborside 5 sold at 34.6% leased for $85M, and the rule gives ~$90M from its comparables; Harborside 1-3
# (one vacant, two 80% leased) sold for $420M, and the rule gives ~$410M; 545 Washington Blvd (96% leased) is unchanged.
# Lots valued from their own sale are not adjusted (the sale already reflects occupancy), unless the sale predates the
# reported fall in occupancy (101 Hudson St sold in Sep 2022; its loan went to special servicing in Nov 2026).
OCC_OVER_SALE = {"14501-2"}
OCC_REF, OCC_EXP, OCC_FLOOR = 0.85, 1.3, 0.25
OCCUPANCY = {
    "14502-16": (0.38, "90 Hudson St: 38% occupied; $130M loan in default, foreclosure judgment Mar 2026 (JLL loan-sale listing, Jun 2026)"),
    "14501-2": (0.65, "101 Hudson St: 65% occupied; $231M loan sent to special servicing (Commercial Observer, The Real Deal, Nov 2026)"),
    "7302-54": (0.54, "480 Washington Blvd: 491,831 sq ft of office (floors 21-24, 26-31) on CBRE's listing, Sep 30, 2026, plus 19,000 sq ft of ground-floor retail (Grid, Nov 17, 2026), of 1.1M rentable sq ft; floors 23-31 slated for 288 apartments (Jersey Digs, Apr 2026), which would raise value once done"),
    "11604-1": (0.725, "10 Exchange Pl: 72.5% committed at Mar and Jun 2026 (Manulife US REIT 1H 2026); the REIT's independent valuation was US$211.6M at Dec 2024, down from $234.0M (SGX, Jan 2025), and it may be sold under the REIT's disposition mandate"),
    "11605-1": (0.61, "30 Montgomery St: 61% leased at its Apr 2026 sale, price not disclosed (NJBIZ, Business Wire)"),
}
occ_applied = {}
for l in lots:
    if l["k"] in OCCUPANCY and (not l.get("own_ra") or l["k"] in OCC_OVER_SALE):
        occ, _src = OCCUPANCY[l["k"]]
        m_ = max(OCC_FLOOR, min(1.0, (occ / OCC_REF) ** OCC_EXP))
        l["r"] /= m_; occ_applied[l["k"]] = round(m_, 3)
print("occupancy adjustment", occ_applied)
tot_net = sum(l["net"] for l in lots)
raw_mkt = sum(l["net"] / l["r"] for l in lots)
cal = (tot_net / STATE_RATIO) / raw_mkt          # scale market values to the State's total
for l in lots:
    l["mkt"] = l["net"] / l["r"] * cal
# Buildings finished in 2025-26 (Nov 25, 2026, user-approved: no PILOT unless one is on the city's list or the user gave
# one). Their 2026 assessments describe them part-built on Oct 1, 2025, so assessment / ratio values a half-finished
# building, e.g. 505 Summit Ave at $122k a home. A revaluation puts them on the roll finished, so each is valued at the
# larger of that and its homes x a finished-building value per home from recent new-building sales: $575k downtown and
# Newport (07302, 07310: 160 Morgan St $590k in 2025, the Lenox $627k, Urby $563k), $400k in Journal Square and the Heights
# (07306, 07307), $380k elsewhere (475 Communipaw Ave $412k in 2025, 295J $414k, the Rivet $333k). This is added after the
# calibration: the State's ratio comes from sales of existing property, so these buildings raise the city's market total
# (and lower everyone else's share of the levy) instead of being scaled down to fit it. MAYNARD_NO_FINISHED=1 turns it off.
FINISHED = json.load(open(W + "reval/finished_2025_26.json"))
VPH = {"07302": 575_000, "07310": 575_000, "07311": 575_000, "07306": 400_000, "07307": 400_000}
finished_added = 0.0
if os.environ.get("MAYNARD_NO_FINISHED") != "1":
    for l in lots:
        f_ = FINISHED.get(l["k"])
        if not f_: continue
        full = f_["homes"] * VPH.get(f_["zip"], 380_000)
        if full > l["mkt"]:
            finished_added += full - l["mkt"]; l["mkt"] = full; l["finished"] = True
            l["nb"] = max(l["net"], full * STATE_RATIO)
print("finished 2025-26 buildings: %d lots, +$%.0fM" % (sum(1 for l in lots if l.get("finished")), finished_added / 1e6))
tot_mkt = sum(l["mkt"] for l in lots)
# Bill changes show the revaluation alone (user, Dec 23, 2026). A finished building is reassessed as finished whether or not
# there is a revaluation, so the starting point ("nb") has the 2025-26 buildings already assessed at finished value x the
# State's ratio. Until then the start was their part-built assessment, which mixed in the relief other owners get when new
# buildings join the roll (new_building_relief: what that alone would do to existing bills if the levy didn't grow).
for l in lots: l.setdefault("nb", l["net"])
tot_nb = sum(l["nb"] for l in lots)
city_ratio = tot_nb / tot_mkt
new_building_relief = tot_net / tot_nb - 1
print("start with 2025-26 buildings assessed as finished: +$%.0fM of assessments; existing bills %+.2f%% if the levy didn't grow" % ((tot_nb - tot_net) / 1e6, 100 * new_building_relief))

# ---- hex grid (~280 m across)
R = 160.0   # hex radius in metres
def hex_of(px, py):
    qf = (math.sqrt(3) / 3 * px - py / 3) / R; rf = (2 / 3 * py) / R
    sf = -qf - rf; q, rr, s = round(qf), round(rf), round(sf)
    dq, dr, ds = abs(q - qf), abs(rr - rf), abs(s - sf)
    if dq > dr and dq > ds: q = -rr - s
    elif dr > ds: rr = -q - s
    return q, rr
def hex_center(q, rr): return (R * math.sqrt(3) * (q + rr / 2), R * 1.5 * rr)
H = collections.defaultdict(lambda: dict(net=0.0, mkt=0.0, bill=0.0, n=0, sales=0, res_bills=[], hn=0.0, hm=0.0, hoods=collections.Counter(),
                                         cls=collections.Counter()))
for l in lots:
    if l.get("finished"): continue                 # area figures leave out the 2025-26 buildings (see the neighborhood note)
    px, py = xy(l["x"], l["y"]); h = H[hex_of(px, py)]
    h["net"] += l["net"]; h["mkt"] += l["mkt"]; h["bill"] += l["bill"]; h["n"] += 1; h["sales"] += l["ns"]
    h["hoods"][l["hood"]] += 1; h["cls"][l["g"]] += l["net"]
    if l["hb"]: h["res_bills"].extend(l["hb"]); h["hn"] += l["net"]; h["hm"] += l["mkt"]
hexes = []
for (q, rr), h in H.items():
    if h["n"] < 5: continue
    cx, cy = hex_center(q, rr)
    ratio = h["net"] / h["mkt"]
    ch = city_ratio / ratio - 1
    mb = float(np.median(h["res_bills"])) if len(h["res_bills"]) >= 3 else None
    hch = city_ratio / (h["hn"] / h["hm"]) - 1 if h["hm"] and len(h["res_bills"]) >= 3 else None
    top = max(h["cls"], key=h["cls"].get)
    hexes.append(dict(cx=round(cx / (111320 * K), 6), cy=round(cy / 110540, 6), ratio=round(ratio, 4), chg=round(ch, 6),
                      n=h["n"], s=h["sales"], net=round(h["net"]), mkt=round(h["mkt"]), bill=round(h["bill"]),
                      mb=round(mb) if mb else None, mb2=round(mb * (1 + hch)) if mb and hch is not None else None,
                      hchg=round(hch, 6) if hch is not None else None, hood=h["hoods"].most_common(1)[0][0], mix=top))

# ---- neighbourhoods and property types
def agg(key):
    # An area is rated when it holds a real tax base by any measure: 40+ taxable lots, 200+ homes, or $100M+ of taxable
    # assessment (so tax). Lot counts alone missed areas of a few large buildings: Hudson Exchange (13 lots, $917M),
    # Grove Street (8 lots, 1,100 homes), Society Hill (11 condo lots, 1,400 homes), Exchange Place, Harborside. Its
    # residential figure needs 10+ residential lots, 100+ homes or $50M; its commercial figure 5+ lots or $50M.
    G = collections.defaultdict(lambda: dict(net=0.0, nb=0.0, mkt=0.0, n=0, s=0, bills=[], hn=0.0, hm=0.0, hsn=0.0, hsm=0.0, hsc=0, rn=0.0, rm=0.0, rc=0, cn=0.0, cm=0.0, cc=0, homes=0, rh=0))
    for l in lots:
        g = G[key(l)]; g["net"] += l["net"]; g["nb"] += l["nb"]; g["mkt"] += l["mkt"]; g["n"] += 1; g["s"] += l["ns"]
        g["homes"] += l.get("homes") or 0
        if l["cls"] in ("2", "4C") or l.get("ru"): g["rn"] += l["nb"]; g["rm"] += l["mkt"]; g["rc"] += 1; g["rh"] += l.get("homes") or 0
        elif l["cls"] in ("4A", "4B"): g["cn"] += l["nb"]; g["cm"] += l["mkt"]; g["cc"] += 1
        if l["hb"]: g["bills"].extend(l["hb"]); g["hn"] += l["nb"]; g["hm"] += l["mkt"]          # houses and condo units
        if l["cls"] == "2" and l["bill"] > 0 and not l.get("common"): g["hsn"] += l["nb"]; g["hsm"] += l["mkt"]; g["hsc"] += 1   # houses only
    out = []
    for k, g in G.items():
        if not k or not (g["n"] >= 40 or g["homes"] >= 200 or g["net"] >= 1e8): continue
        ratio = g["nb"] / g["mkt"]; ch = city_ratio / ratio - 1
        mb = float(np.median(g["bills"])) if len(g["bills"]) >= 10 else None
        hch = city_ratio / (g["hn"] / g["hm"]) - 1 if g["hm"] and len(g["bills"]) >= 10 else None
        out.append(dict(name=k, ratio=round(ratio, 4), chg=round(ch, 6), n=g["n"], s=g["s"], net=round(g["net"]), nb=round(g["nb"]),
                        mkt=round(g["mkt"]), mb=round(mb) if mb else None, hchg=round(hch, 6) if hch is not None else None,
                        mb2=round(mb * (1 + hch)) if mb and hch is not None else None,
                        house_chg=round(city_ratio / (g["hsn"] / g["hsm"]) - 1, 6) if g["hsm"] and g["hsc"] >= 10 else None,
                        rchg=round(city_ratio / (g["rn"] / g["rm"]) - 1, 6) if g["rm"] and (g["rc"] >= 10 or g["rh"] >= 100 or g["rn"] >= 5e7) else None,
                        rratio=round(g["rn"] / g["rm"], 4) if g["rm"] and (g["rc"] >= 10 or g["rh"] >= 100 or g["rn"] >= 5e7) else None,
                        cchg=round(city_ratio / (g["cn"] / g["cm"]) - 1, 6) if g["cm"] and (g["cc"] >= 5 or g["cn"] >= 5e7) else None,
                        nc=g["cc"], nr=g["rc"], homes=g["homes"]))
    return sorted(out, key=lambda o: -o["chg"])
# Area figures (neighborhoods, wards, the two named areas, hexes) leave out the buildings finished in 2025-26 (Nov 25,
# 2026, user choice): their assessments describe them part-built, so at finished value they would read as their whole
# area being under-assessed (Hudson Exchange went from -7% to +12% on 99 Provost St alone). Since Dec 23, 2026 they start
# from a finished assessment, but area figures still describe existing property only. They count in the citywide total and
# in the property-type table; each shows on its own parcel.
def _ex(f): return lambda l: None if l.get("finished") else f(l)
hoods = agg(_ex(lambda l: l["hood"]))
wards = agg(_ex(lambda l: "Ward " + l["ward"] if l["ward"] else ""))
types = agg(lambda l: ("Condo buildings (class 2)" if l.get("common") else "Houses, 1-4 family (class 2)") if l["g"] == "res" and l["cls"] == "2"
            else "Apartment buildings (5+ homes, incl. towers filed as commercial)" if (l["cls"] == "4C" or l.get("ru") or l["g"] == "apt")
            else ({"com": "Commercial and industrial (4A/4B)"}.get(l["g"]) if l["cls"] != "1" else "Vacant land (class 1)"))

# two named areas (street lines traced from lot addresses on Communipaw and Garfield Aves)
def _poly(P, a, b, n=12):
    P = P[np.argsort(P[:, a])]; ch = np.array_split(P, n)
    return np.array([np.median(c[:, a]) for c in ch]), np.array([np.median(c[:, b]) for c in ch])
_C = np.array([(x["lon"], x["lat"]) for x in model.values() if "COMMUNIPAW AV" in (x.get("addr") or "").upper()])
_G = np.array([(x["lon"], x["lat"]) for x in model.values() if "GARFIELD AV" in (x.get("addr") or "").upper()])
cxs, cys = _poly(_C, 0, 1); gys, gxs = _poly(_G, 1, 0)
def area_of(l):
    if l["y"] < np.interp(l["x"], cxs, cys) and l["x"] < np.interp(l["y"], gys, gxs): return "South of Communipaw, west of Garfield"
    if l["x"] > -74.050 and 40.711 < l["y"] < 40.736: return "Downtown (east of Jersey Ave, Paulus Hook to Newport)"
    return None
areas = [a for a in agg(_ex(area_of))]
# shift of the levy between types
levy_now = {t["name"]: t["net"] for t in types}
summary = dict(city_ratio=round(city_ratio, 4), new_building_relief=round(new_building_relief, 4), n_finished=sum(1 for l in lots if l.get("finished")), finished_added=round(finished_added), state_ratio=STATE_RATIO, growth=round(growth, 4), growth_sales=round(growth_sales, 4), n_pilot=len(pilot), n_sales=len(sales),
               n_lots=len(lots), tot_net=round(tot_net), tot_mkt=round(tot_mkt), cal=round(cal, 4),
               city_med={g: round(v, 4) for g, v in city_med.items()},
               sales_by_type={g: len(v) for g, v in by_g.items()}, multi_lot_deeds=n_multi,
               n_modiv_sales=n_modiv, n_zhvi_adjusted=n_zhvi, n_sr1a_sales=dict(n_sr), condo_complexes_with_sales=len(cx_units),
               flips_skipped=dict(n_flips), value_tier_b={h: round(v, 3) for h, v in sorted(TIER_B.items())})
json.dump(dict(summary=summary, hexes=hexes, hoods=hoods, wards=wards, types=types, areas=areas, R=R), open(OUT + "reval_data.json", "w"))
print(json.dumps(summary, indent=1)); print("home sales outside the 0.25-1.6 band", n_res_band); print("renumbered parents", len(RENUMBERED), round(sum(d[p]["net"] for p in RENUMBERED)/1e6), "M; fulltax un-flagged", len(FULLTAX))
print("hexes", len(hexes)); print(areas)
for t in types: print(t)
for h_ in hoods[:8] + hoods[-8:]: print(h_["name"], h_["ratio"], h_["chg"], h_["n"], h_["s"], h_["mb"], h_["mb2"])

# ---- parcel map export (geographic view): every parcel outline, colored by its own estimated ratio
O = (-74.12, 40.68); SC = 1e5
LOT = {l["k"]: l for l in lots}
CLS_NAME = {"1": "Vacant land", "2": "Home or condo building", "4A": "Commercial", "4B": "Industrial", "4C": "Apartment building"}
# sale_of: the sale behind each lot's own value, set with own[] above
# The lot card's sale (Dec 22, 2026): the sale the model uses, when the tax list's last deed is older or nominal (about 800
# lots showed an older sale, some a $1 transfer). Flags: 1 approximate price, 2 one price for several lots, 4 value rests on
# this sale alone.
def card_sale(k_, r_):
    p, dd = r_.get("price"), r_.get("deed_date") or ""; s_ = sale_of.get(k_); fl = 0
    if s_:
        mt = (int(dd[4:6]) + (2000 if int(dd[4:6]) < 50 else 1900), int(dd[:2])) if len(dd) == 6 and dd.isdigit() else (0, 0)
        ym = tuple(int(v) for v in month_of(s_["t"]).split("-"))
        if (p or 0) < 100000 or ym > mt:
            p, dd = round(s_.get("price") or s_["net"] / s_["r"]), "%02d01%02d" % (ym[1], ym[0] % 100)
            if s_.get("src") == "county" and "approximate price" in (s_.get("note") or ""): fl |= 1; p = round(p, -3)
            if len(s_["k"]) > 1: fl |= 2
        if len(s_["k"]) > 1 and s_.get("price") == p: fl |= 2
        if s_.get("own_full"): fl |= 4
    return p, dd, fl
feats = []
for f in json.load(open(W + "core/out/lots.geojson"))["features"]:
    p_ = f["properties"]; k_ = f"{p_['block']}-{p_['lot']}"; gm = f["geometry"]
    rings = []
    for po in ([gm["coordinates"]] if gm["type"] == "Polygon" else gm["coordinates"]):
        pts = []; lx = ly = None
        for q in po[0]:
            X, Y = round((q[0] - O[0]) * SC), round((q[1] - O[1]) * SC)
            if (X, Y) != (lx, ly): pts += [X, Y]; lx, ly = X, Y
        if len(pts) >= 6:
            # delta-encode
            enc = [pts[0], pts[1]] + [pts[i] - pts[i - 2] for i in range(2, len(pts))]
            rings.append(enc)
    if not rings: continue
    l = LOT.get(k_)
    if l:
        rr = l["nb"] / l["mkt"]; ch = city_ratio / rr - 1
        r_ = d.get(k_) or {}; cs_ = card_sale(k_, r_) if l["sold"] else (0, "", 0)
        feats.append([rings, round(ch, 3), l["cls"], k_, l["addr"], l["hood"], round(l["net"]), round(l["mkt"]), round(l["bill"]),
                      1 if l["sold"] else 0, cs_[0], cs_[1],
                      1 if l.get("common") else 0, 1 if k_ in MIXED else 0, 1 if l.get("ru") else 0, cs_[2] | (8 if l.get("finished") else 0)])
    else:
        # PILOT and tax-abated lots: drawn with their own marking (a revaluation doesn't change what they pay)
        mx = model.get(k_) or {}; r_ = d.get(k_) or {}
        # the lot's tax status from the shared lot table (core/lots.py): PILOT, abated or exempt-abated housing
        why = _not_rated_reason(k_)
        if why:
            feats.append([rings, "P", k_, mx.get("addr") or r_.get("loc") or "", LOT_HOOD.get(k_) or HOOD_RENAME.get(mx.get("hood"), mx.get("hood")) or "",
                          round(r_.get("lasttax") or 0), r_.get("cls") or "", round(r_.get("net") or 0), why, (r_.get("bdesc") or "")[:40]])
        else:
            feats.append([rings])
json.dump(dict(origin=O, scale=SC, lots=feats), open(OUT + "parcels.json", "w"), separators=(",", ":"))
print("parcels", len(feats), "rated", sum(1 for x in feats if len(x) > 1))
_zz = collections.defaultdict(lambda: [0, 0])
for l in lots:
    if l["cls"] == "2" and not l.get("common"):
        z_ = zip_of(l["x"], l["y"]); _zz[z_][0] += l["net"]; _zz[z_][1] += l["mkt"]
for z_, (a_, m_) in sorted(_zz.items()): print("houses by ZIP", z_, round(a_ / m_, 3), f"{city_ratio / (a_ / m_) - 1:+.1%}")

# ---- lot-level and sales tables (the model's full output; jc_reval_model.py reads these)
import csv
TAX_RATE_2026 = P["tax_rate_2026"]   # 2026 general tax rate per $ of assessment
def _ym(t): return month_of(t)
with open(OUT + "reval_lots.csv", "w", newline="") as f_:
    w_ = csv.writer(f_)
    w_.writerow(["block_lot", "address", "neighborhood", "ward", "zip", "status", "pilot_reason", "class", "type", "comp_group",
                 "homes", "assessed_2026", "bill_2025", "bill_2026", "local_ratio", "comps_in_radius", "own_sale_ratio",
                 "condo_unit_sales", "est_market_jan2026", "lot_ratio", "bill_change_pct", "tax_now_at_2026_rate",
                 "tax_after_reval_same_levy", "sale_price_used", "sale_month", "mixed_pilot_lot", "renumbered_from", "assessed_before_reval"])
    def _type(l):
        if l["k"] in RENTAL_ON_CONDO_LOT: return "Apartment building"
        if l["cls"] == "2": return "Condo building" if l.get("common") else "House (1-4 family)"
        if l["cls"] == "4C" or l.get("ru"): return "Apartment building"
        if l["cls"] in ("4A", "4B"): return "Commercial / industrial"
        return "Vacant land"
    for l in sorted(lots, key=lambda l: l["k"]):
        k_ = l["k"]; r_ = d[k_]; rr = l["net"] / l["mkt"]; ch = city_ratio * l["mkt"] / l["nb"] - 1; s_ = sale_of.get(k_)
        gk = l["gk"]
        w_.writerow([k_, l["addr"], l["hood"], l["ward"], zip_of(l["x"], l["y"]), "rated", "", l["cls"], _type(l), gk,
                     l.get("homes") or 0, round(l["net"]), round(l["bill"]), round(_BILLED.get(k_, 0)), round(l["r"], 4), l["n"],
                     round(own[k_], 4) if k_ in own else "", len(cx_units.get(k_, [])) or "", round(l["mkt"]), round(rr, 4),
                     round(100 * ch, 2), round(l["net"] * TAX_RATE_2026), round(l["nb"] * TAX_RATE_2026 * (1 + ch)),
                     round(s_.get("price") or s_["net"] / s_["r"]) if s_ else "", _ym(s_["t"]) if s_ else "", 1 if k_ in MIXED else 0, ";".join(RENUMBERED.get(k_, [])), round(l["nb"])])
    # PILOT, abated and exempt-abated lots: shown on the map, not revalued (a revaluation doesn't change what they pay)
    for ft in feats:
        if len(ft) > 1 and ft[1] == "P":
            k_ = ft[2]; r_ = d.get(k_) or {}; mx = model.get(k_) or {}
            w_.writerow([k_, ft[3], ft[4], mx.get("ward") or "", "", "PILOT / abated", ft[8], ft[6], "", "", r_.get("homes") or 0,
                         ft[7], ft[5], round(_BILLED.get(k_, 0)), "", "", "", "", "", "", "", "", "", "", "", 0, "", ""])
with open(OUT + "reval_sales.csv", "w", newline="") as f_:
    w_ = csv.writer(f_)
    w_.writerow(["block_lot", "lots_on_deed", "source", "comp_group", "sale_month", "price", "assessed_at_sale", "ratio_at_sale",
                 "ratio_jan2026", "time_adjustment", "zip", "note"])
    for s_ in sorted(sales, key=lambda s: (s["g"], s["t"])):
        main = s_["lk"][0] if s_.get("lk") else (s_["k"][0] if s_["k"] else "")
        w_.writerow([main + (" " + s_["lk"][1] if s_.get("lk") and s_["lk"][1] else ""), ";".join(s_["k"]) if len(s_["k"]) > 1 else "",
                     s_.get("src") or "modiv", "own lots only" if s_.get("own_only") else s_["g"], _ym(s_["t"]), round(s_.get("price") or s_["net"] / s_["r"]), round(s_["net"]),
                     round(s_["r"], 4), round(s_["ra"], 4), "zhvi" if s_.get("zip") else "state+trend", s_.get("zip") or "", s_.get("note") or ""])
print("wrote reval_lots.csv", len(lots), "rated lots; reval_sales.csv", len(sales), "sales")
