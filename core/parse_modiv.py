"""Parse the Hudson County MOD IV file (fixed width, Division of Taxation layout) into per-lot records for Jersey City (0906).
Values are assessed values (2026 tax list). Condo units (qualifiers) are summed into their block-lot."""
import os, json, collections, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data", "raw", "Hudson 26 RE.txt")
F = dict(block=(5, 13), lot=(14, 22), qual=(23, 33), cls=(56, 58), loc=(59, 83), bdesc=(84, 98), ldesc=(99, 118),
         acre=(119, 127), zoning=(168, 171), owner=(176, 210), street=(211, 235), city=(236, 260), zip=(261, 269),
         deed_date=(307, 312), price=(313, 321), epl=(360, 366), statute=(379, 390), facility=(391, 410),
         bclass=(411, 415), yr=(416, 419), land=(421, 429), impr=(430, 438), net=(439, 447), lasttax=(601, 609),
         prior_net=(683, 691), use=(560, 562), excode=(460, 460))
def key_part(s):
    s = s.rstrip()
    base, suf = s[:5].strip(), s[5:].strip()
    base = base.lstrip("0") or "0"
    return base + ("." + suf if suf else "")
def num(s):
    s = s.strip()
    try: return int(s)
    except ValueError: return 0
TAXABLE = ("1", "2", "3A", "3B", "4A", "4B", "4C")
# Limited exemptions and abatements of 1-5 years (N.J.S.A. 40A:21): commercial (G), dwelling (I, J), new dwelling or conversion
# (K, L), multiple dwelling (N, O), enterprise zone (U). `net` leaves the exempt amount out, so it is kept as `abated`: a sale price
# buys the whole property, so sale ratios and market values use net + abated, and bills use net.
LIMITED = set("GIJKLNOU")
out = {}
for line in open(SRC, encoding="latin-1"):
    if not line.startswith("0906"): continue
    g = {k: line[a - 1:b] for k, (a, b) in F.items()}
    k = f'{key_part(g["block"])}-{key_part(g["lot"])}'
    q = g["qual"].strip()
    r = out.get(k)
    if r is None:
        r = out[k] = dict(cls=collections.Counter(), loc=g["loc"].strip(), bdesc=g["bdesc"].strip(), land=0, impr=0, net=0,
                          lasttax=0.0, units=0, quals=0, street=g["street"].strip(), city=g["city"].strip(), zip=g["zip"].strip(),
                          statute=set(), facility=g["facility"].strip(), yr=g["yr"].strip(), acre=num(g["acre"]) / 10000,
                          deed_date=g["deed_date"].strip(), price=num(g["price"]), owner=g["owner"].strip())
    c_ = g["cls"].strip()
    r["cls"][c_] += 1
    lt_ = g["lasttax"].strip()
    r.setdefault("parts", []).append((c_, num(g["land"]), num(g["impr"]), num(g["net"]), q, int(lt_) / 100 if lt_.isdigit() else 0.0,
                                      g["statute"].strip(), g["bdesc"].strip(),
                                      max(0, num(g["land"]) + num(g["impr"]) - num(g["net"])) if g["excode"] in LIMITED and c_ in TAXABLE else 0))
    r["quals"] += 1 if q and q not in ("HM",) else 0
    if g["statute"].strip(): r["statute"].add(g["statute"].strip())
# A lot can hold several records: condo units, or a taxable building plus an exempt unit (e.g. 295 Johnston Ave: a
# common-area record (15F, $0), the 309-home apartment unit (4C, $73.7M) and a library unit (15C, $4.0M)). Oct 2026 fix:
# the lot takes the class of its taxable records with the most value (exempt classes only if nothing is taxable), and
# land / improvement / net count only the taxable records, with exempt value kept apart. Before, the most frequent class
# won (ties went to the first record, often the exempt common area) and every record's value was added in.
# PILOT and abated projects are split into two records: the taxable part (usually the land, class 1) under a qualifier,
# and the exempt building under the same qualifier plus "X" (class 15F, N.J.S.A. 40A:20 or 40A:21). The taxable record
# of such a pair is the project's land tax, not regular taxable property.
for r in out.values():
    parts = r.pop("parts"); r["cls_count"] = r["cls"].most_common(1)[0][0]
    quals = {p[4] for p in parts}
    paired = lambda p: (p[4] + "X") in quals or p[4].endswith("X")
    reg = [p for p in parts if p[0] in TAXABLE and not paired(p)]          # regular taxable property
    pl = [p for p in parts if p[0] in TAXABLE and paired(p)]               # PILOT / abatement land records
    exm = [p for p in parts if p[0] not in TAXABLE]
    r["pilot_part"] = bool(pl) or any(p[4].endswith("X") for p in parts)
    use = reg or pl or exm
    byv = collections.Counter()
    for p in use: byv[p[0]] += p[3]
    r["cls"] = byv.most_common(1)[0][0] if sum(byv.values()) > 0 else collections.Counter(p[0] for p in use).most_common(1)[0][0]
    r["land"] = sum(p[1] for p in reg); r["impr"] = sum(p[2] for p in reg); r["net"] = sum(p[3] for p in reg)
    r["lasttax"] = round(sum(p[5] for p in reg), 2)
    r["abated"] = sum(p[8] for p in reg)
    if r["quals"] and r["abated"]: r["unit_abated"] = {p[4]: p[8] for p in reg if p[4] and p[8]}
    r["net_pilot_land"] = sum(p[3] for p in pl); r["net_exempt"] = sum(p[3] for p in exm)
    r["net_all"] = sum(p[3] for p in parts); r["land_all"] = sum(p[1] for p in parts); r["impr_all"] = sum(p[2] for p in parts)
    r["statute"] = sorted(r["statute"])
    # in lots that mix regular and PILOT / abated records: each regularly taxed unit and its assessment, so sales of
    # those units can be used (Oct 28: e.g. 1 Shore Lane, 20 Newport Pkwy, 201 Marin Blvd condo complexes)
    if r["pilot_part"]: r["reg_quals"] = {p[4]: p[3] + p[8] for p in reg if p[4] and p[3] > 0}
    # homes described on the regularly taxed records ("24S-RC-169U-C-P" -> 169). Condo complexes (Oct 29 fix): each
    # residential condo-unit record (qualifier C..., class 2) is one home. Their descriptions give the whole building's
    # count on every unit, spelled several ways ("25-3S-D594U(24)", "25-3S594U-D(24)"), so counting each distinct spelling
    # once overcounted: 266 Willow St (Society Hill, 163 unit records) came out as 2,986 homes, and 252 complexes held
    # 40,035 homes on 7,589 unit records. Other records on a condo lot add their building's count once per distinct
    # count, unless it is the complex's own count (the base record, parking and commercial units of the same building):
    # 100 Columbus Dr's 458-home rental tower (a 4A unit on a condo lot) still counts.
    _units = lambda d: int(m_.group(1)) if (m_ := re.search(r"(\d+)\s*U(?![A-Z])", d)) else None
    cu = [p for p in reg if p[4].startswith("C") and p[0] == "2" and "COMMERCIAL" not in p[7]]
    if cu:
        own = {_units(p[7]) for p in cu}
        r["homes"] = len(cu) + sum({n for p in reg if p not in cu and (n := _units(p[7])) and n not in own})
    else:
        _seen = {p[7]: n for p in reg if (n := _units(p[7]))}
        r["homes"] = sum(_seen.values())
    # each regularly taxed condo unit's assessment and last year's tax (qualifier C...), for the typical home bill (Oct 28)
    if r["quals"]: r["unit_tax"] = [(p[3], p[5]) for p in reg if p[4].startswith("C") and p[3] > 0]
# Nov 4 2026: homes recounted record by record (core/lot_homes.py). The count above read only regularly taxed records and
# missed house codes such as "4UNH" / "2UHGAC" (about 1,500 lots) and PILOT / exempt buildings (200 Greene St: 763),
# and it mixed proposed buildings into existing stock. `homes` is now existing homes; proposed and under-construction
# homes are in `homes_pipeline`; the old figure is kept as `homes_regular_v1`.
import runpy
_LH = runpy.run_path(os.path.join(HERE, "lot_homes.py"))["res"]
for k, r in out.items():
    h = _LH.get(k)
    r["homes_regular_v1"] = r["homes"]
    if h is not None:
        r["homes"] = int(round(h["existing"])) if h["existing"] >= 1 or h["existing"] == 0 else 1
        r["homes_pipeline"] = h["pipeline"]; r["homes_source"] = h["source"]
json.dump(out, open(os.path.join(HERE, "out", "jc_modiv.json"), "w"))
print("lots", len(out))
c = collections.Counter(r["cls"] for r in out.values()); print(c.most_common(20))
print("statutes", collections.Counter(s for r in out.values() for s in r["statute"]).most_common(15))
print("yr filled", sum(1 for r in out.values() if r["yr"].strip("0 ")), "owner filled", sum(1 for r in out.values() if r["owner"]))
