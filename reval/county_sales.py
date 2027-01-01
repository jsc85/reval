"""County register deeds recorded Jul 1 - Dec 21, 2026 ($100,000 and up; user's file, Dec 22, 2026), matched to the tax
list and screened the way the State screens its own file. The State's SR-1A files stop at deeds recorded June 30, 2026.
Writes county_sales.json (sales reval.py uses) and county_sales_review.csv (every deed, with its match and the reason
it was used or left out). Prices are exact where the deed was read, else the middle of a range no wider than ~5%."""
import csv, json, re, os, sys, collections, datetime, statistics
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "core"))
from lots import d, model, pilot, MIXED, RENUMBERED
BACK = {n: o for o, ns in RENUMBERED.items() for n in ns}   # today's lot number -> the number the model still uses
mk = lambda k: k if k in model else BACK.get(k, k)
U = json.load(open(os.path.join(H, "condo_units_2026.json")))
C = list(csv.DictReader(open(os.path.join(H, "county_deeds_2026-07-01_to_12-21.csv"), encoding="utf-8-sig")))
# lots corrected from the address (instrument -> lots)
FIX = {}
def fix(addr, lots, why):
    hit = [c for c in C if c["address"].upper().startswith(addr)]
    assert len(hit) >= 1, addr
    for c in hit: FIX[c["instrument"]] = (lots, why)
fix("217 NEWARK AVENUE UNIT 317", "12702-4", "file has 2702-4 (87 Lincoln St); 217 Newark Ave is 12702-4")
fix("172 CULVER AVE UNIT 204 AND PARKING", "22101-12", "file has 2101-12 (101 Paterson St); 172 Culver Ave is 22101-12")
fix("225 SAINT PAULS AVENUE APT 8M", "6502-1", "file has 6602-1 (145 Hopkins Ave); 225 St. Pauls Ave is 6502-1")
fix("164 OGDEN AVENUE UNIT 204", "5103-8", "file has 2103-8 (61 Bleecker St); 164 Ogden Ave is 5103-8")
fix("340 FAIRMOUNT AVENUE UNIT 501", "14906-15", "file has 14906-14 (1 Britton St); 340 Fairmount Ave is 14906-15")
fix("201 ST PAULS AVENUE UNIT 6T", "6502-2", "file has 6502-1 (225 St. Pauls Ave); 201 St. Pauls Ave is 6502-2")
for a in ("55 CATOR", "57 CATOR", "59 CATOR", "61 CATOR", "63 CATOR", "65 CATOR"): fix(a, "28801-4", "new lots 28801-4.01 to 4.06, cut from 28801-4")
# 595 Bramhall Ave (18504-13), 151 Seaview Ave (29602-15) and 1 Whitman Ave (11904-5): the lots are right and the house numbers are typos
# for 585, 161 and 19 (the tax list's owner of each lot is a party to the deed)
fix("79 WARNER AVENUE", "27102-12.01", "file has 27102-13, not a lot; the deed index's own 27102-12.01 is right")
# filed as a six-home apartment building, but the lot is six condos and the price is one home's
for c in C:
    if c["address"].startswith("34 LINDEN AVE"): c["category"] = "Condo unit"
# deals recorded on several deeds: label -> instruments' addresses (pooled: total price over total assessment)
DEALS = collections.OrderedDict()
def deal(name, pred):
    ii = [c["instrument"] for c in C if pred(c) and not (name.startswith("790") and c["address"].startswith("807") and c["recorded"] > "2026-09")]; assert len(ii) > 1, name; DEALS[name] = ii
deal("2859-2873 Kennedy Blvd (JFK Boulevard Owner)", lambda c: c["buyer"] == "JFK BOULEVARD OWNER LLC")
deal("Summit / Pavonia / Van Reipen corner (555 Summit, 547 Summit)", lambda c: c["buyer"] in ("555 SUMMIT LLC", "547 SUMMIT LLC"))
deal("West Side / Fairmount / Duncan (Brick Bay)", lambda c: c["buyer"] == "BRICK BAY PROPERTIES LLC")
deal("Storms / Nevin (Storms Nevin Holdings)", lambda c: c["buyer"] == "STORMS NEVIN HOLDINGS LLC")
deal("457-463 West Side / 264-266 Virginia (457WS Owner)", lambda c: c["buyer"] == "457WS OWNER LLC")
deal("55-65 Cator Ave (Cator Ave Development)", lambda c: c["buyer"] == "CATOR AVE DEVELOPMENT LLC")
deal("171-175 Bergen Ave (171 Bergen Ave)", lambda c: c["buyer"] == "171 BERGEN AVE LLC")
deal("140-144 Bartholdi Ave", lambda c: c["instrument"] in ("20260810010060620", "20260811010061290"))
deal("201 Hudson St, Tower 2 (two units)", lambda c: c["buyer"].startswith("201 HUDSON"))
deal("790-794, 807 Newark Ave (estate sale)", lambda c: c["instrument"] in ("20260717010053940", "20260820010063680", "20260820010063860", "20260827010065670"))
deal("62 Montgomery St (Montgomery Greene Owner IV)", lambda c: c["buyer"] == "MONTGOMERY GREENE OWNER IV LLC")
# assembled redevelopment sites, and house-and-land packages: evidence only of these lots' own worth (as for 37-45 Van
# Reipen Ave, user-approved Dec 8, 2026), so they stay out of every comparables pool
OWN_ONLY = {n for n in DEALS if n.split(" (")[0] in ("2859-2873 Kennedy Blvd", "Summit / Pavonia / Van Reipen corner", "West Side / Fairmount / Duncan",
            "Storms / Nevin", "457-463 West Side / 264-266 Virginia", "171-175 Bergen Ave", "140-144 Bartholdi Ave")}
# priced and checked by hand elsewhere (NEWS_SALES in reval.py)
HAVE = {"17505-17.01": "already in the model ($23.3M; same price)", "22704-7.01": "already in the model at $50.0M, the reported price; the county shows $35.6M, the assumed mortgage",
        "11001-2": "already in the model ($7.0M; inside the county's range)", "6701-6.01": "already in the model ($26.0M; same price)"}
GROUP = {"9301-4.01": ("land:l", "166 Van Wagenen Ave / 121 Tonnele Ave, approved for 321 homes, to GND JSQ Holdings ($19.95M; Jersey Digs, RE-NJ, Sep 2026)"),
         "7402-10": (None, "195 Howell St industrial outdoor storage, 2.95 acres, to Westcore ($20.4M; RE-NJ, Dec 2026)")}
DEAL_OF = {i: n for n, ii in DEALS.items() for i in ii}
EST = re.compile(r"\bESTATE OF\b|\bTHE ESTATE\b| EXR$| ADM$| TR$| DEC$|REVOCABLE TRUST|LIVING TRUST|DECLARATION OF TRUST|FAMILY TRUST")
PUB = re.compile(r"HOUSING AUTHORITY|SECRETARY OF HOUSING|CITIBANK|BANK OF AMERICA|WELLS FARGO|DEUTSCHE BANK|U\.?S\.? BANK|ROMAN CATHOLIC|BAPTIST CHURCH|CHRISTIAN RATIONALISM|\bREO\b")
LENDER = re.compile(r"ROCKET MORTGAGE|BANK OF NEW YORK|M&T BANK")
# same people on both sides, judged by hand
AFFIL = {"24 BRIGHT STREET LLC": "transfer to the owner's own single-purpose company (24 Bright Street SPE)", "122 HAGUE STREET PARTNERS LLC": "same partnership on both sides",
         }
def reason(c):
    s, b, n = c["seller"].strip(), c["buyer"].strip(), c["check_before_using_price"]
    if not c["price_about"]: return "no price"
    if c["address"].startswith("101 POPLAR"): return "tax list shows vacant land, but the price points to a new house on it"
    if "same owner" in n: return "same owner on both sides"
    if "MONTGOMERY GREENE OWNER" in s: return "same owner group on both sides"
    if s in AFFIL: return AFFIL[s]
    if c["instrument"] in ("20260722010055170", "20260723010055710", "20260806010059590"): return "$100,000 transfer to a company in the seller's own group"
    if "ground lease" in n: return "land only, under a ground lease"
    if "percent share" in n: return "partial share (17.75%)"
    if "Tower 2" in n: return "part of the lot only (Tower 2)"
    if "same first name" in n: return "possible family sale"
    if LENDER.search(b): return "taken back by a lender"
    if PUB.search(s): return "bank, public or nonprofit seller"
    if "estate, trust" in n or EST.search(s): return "estate or trust seller"
    if s.startswith("GARDEN STATE COMMUNITY"): return "nonprofit seller, income-restricted condos"
    if c["instrument"] == "20261204010094020": return "transfer to a company five months after buying, at half the price"
    if c["instrument"] in ("20260916010071940", "20260908010069180"): return "two owners swapping units"
    return ""
# which part of the address is the unit
def unit_qual(c, k):
    """tax-list unit record(s) for a condo sale: (qualifier, how) or (None, why not)"""
    recs = [u for u in U.get(k, []) if not u[0].endswith("X")]
    if not recs: return None, "the building's units aren't on the 2026 tax list yet"
    Q = {u[0]: u for u in recs}
    a = re.sub(r"\s*JER+S*E?Y?\s+CI?TY?\s*$", "", re.sub(r"\s*Qualifier:.*", "", c["address"].upper())).replace("JERSSEY CITY", "").strip()
    m = re.search(r"Qualifier: (C\w+)", c["address"])
    if m: return (m.group(1), "qualifier on the deed") if m.group(1) in Q else (None, "unit not on the tax list")
    m = re.search(r"SHEARWATER", a)
    if m:
        t = re.search(r"\b\d{3}-(\d+)\b", a) or re.search(r"(?:UNIT|APT)\s*(\d+)", a)
        q = t and "C%04d" % int(t.group(1)); return (q, "unit number") if q in Q else (None, "unit not found on the tax list")
    m = re.search(r"\b(?:UNIT|APT|APARTMENT|PENTHOUSE UNIT)\s+(?:PH\s*)?([A-Z]?-?\d+-?[A-Z]?\d?|[A-Z])\b", a) or re.search(r"(?:STREET|ST|AVENUE|AVE|WAY|DRIVE SOUTH|BOULEVARD|BLVD)\s+([A-Z]?\d+[A-Z]?)$", a)
    if not m:
        # whole-address match (Society Hill and similar: each unit has its own street address)
        num = re.match(r"(\d+)", a); st = re.sub(r"[^A-Z]", "", re.sub(r"^\d+\s*", "", a))[:5]
        hit = [q for q, u in Q.items() if num and re.match(num.group(1) + r"\b", u[2]) and re.sub(r"[^A-Z]", "", u[2])[:5] == st]
        return (hit[0], "street address") if len(hit) == 1 else (None, "no unit number on the deed")
    t = m.group(1).replace("-", "")
    cand = []
    if t.isdigit(): cand = ["C%04d" % int(t)]
    elif re.fullmatch(r"\d+[A-Z]", t):
        f, l = int(t[:-1]), t[-1]
        if l not in "LRF" or len(recs) > 12: cand = ["C%02d%02d" % (f, ord(l) - 64)]
    elif re.fullmatch(r"[A-Z]\d+", t): cand = ["C%02d%02d" % (ord(t[0]) - 64, int(t[1:]))] 
    elif re.fullmatch(r"[A-Z]", t): cand = ["C%04d" % (ord(t) - 64)]
    if re.fullmatch(r"\d{3}[A-D]", t) and k.split("-")[0] in ("12608", "12707"): cand = ["C%04d" % int(t[:-1])]   # Dixon Mills: the letter is the building
    for q in cand:
        if q in Q: return q, "unit number"
    return None, "unit not found on the tax list"
LAG = 17   # median days from deed to recording in the State's 2025-26 records; the county file has only the recording date
out, rev = [], []
seen_unit = {}
rows = []
for c in C:
    lots = [x.strip() for x in (FIX.get(c["instrument"], (c["block_lots"], ""))[0]).split(";")]
    if c["instrument"] in FIX: note = FIX[c["instrument"]][1]
    else: note = ""
    if lots == ["11608-1", "11608-3105"]: lots, note = ["11608-1"], "11608-3105 is unit C3105 of 11608-1, not a lot"
    price = float(c["price_on_deed"] or c["price_about"] or 0)
    sold = datetime.date.fromisoformat(c["recorded"]) - datetime.timedelta(days=LAG)
    r = dict(c=c, lots=lots, note=note, price=price, exact=bool(c["price_on_deed"]), sold=sold, why="", qual="", net=0, use="")
    missing = [k for k in lots if k not in d]
    cat = c["category"]
    unitlike = cat == "Condo unit" and c["address"][:13] != "790 NEWARK AV" and not c["address"].startswith("6,12,14")
    if missing: r["match"] = "not on the tax list"; r["why"] = "lot not on the 2026 tax list"
    elif unitlike:
        q, how = unit_qual(c, lots[0])
        if q: r["qual"], r["match"] = q, "matched to the unit (%s)" % how; r["net"] = next(u[5] for u in U[lots[0]] if u[0] == q); r["ucls"] = next(u[1] for u in U[lots[0]] if u[0] == q)
        else: r["match"] = "matched to the building only"; r["why"] = how
    else:
        r["match"] = "matched"; r["net"] = sum(d[k]["net"] or 0 for k in lots)
    r["why"] = reason(c) or r["why"]
    if not r["why"] and unitlike:
        if (r["qual"] + "X") in {u[0] for u in U[lots[0]]}: r["why"] = "unit is under a PILOT or abatement"
        elif r["ucls"] != "2": r["why"] = "unit isn't regularly taxed as a home (class %s)" % r["ucls"]
        elif mk(lots[0]) in pilot: r["why"] = "building is under a PILOT"
    elif not r["why"]:
        if any(mk(k) in pilot for k in lots): r["why"] = "PILOT or abated lot"
        elif not r["net"]: r["why"] = "tax-exempt lot, no taxable assessment"
        elif any(mk(k) not in model for k in lots): r["why"] = "lot has no map position in the model"
        elif cat == "1-4 family house" and (re.search(r"(?:STREET|AVENUE|AVE)\s+\d\s+JERSEY", c["address"]) or re.search(r"PART OF|P/O|PORTION", c["legal_description"])):
            r["why"] = "one unit of a house the tax list still shows whole"
        elif cat == "1-4 family house" and any(u[0].startswith("C") for k in lots for u in U.get(k, [])): r["why"] = "condo lot sold as a house"
    rows.append(r)
# repeat recordings: same lot and unit, same buyer -> keep the first; same-day resale -> keep the last
byk = collections.defaultdict(list)
for r in rows: byk[(tuple(r["lots"]), r["qual"] or r["c"]["address"])].append(r)
for v in byk.values():
    for a, b in zip(v, v[1:]):
        if a["c"]["buyer"] == b["c"]["buyer"] and a["c"]["seller"] == b["c"]["seller"] and a["qual"]: b["why"] = b["why"] or "same sale recorded twice (first deed kept)"
        elif a["c"]["recorded"] == b["c"]["recorded"] and a["qual"]: a["why"] = a["why"] or "resold the same day (second deed kept)"
for r in rows:
    c = r["c"]; r["deal"] = DEAL_OF.get(c["instrument"], "")
for n, ii in DEALS.items():
    rs = [r for r in rows if r["c"]["instrument"] in ii]; bad = [r["why"] for r in rs if r["why"]]
    if bad:
        for r in rs: r["why"] = r["why"] or "part of a deal with a deed that can't be used"
        continue
    ks = sorted({k for r in rs for k in r["lots"]})
    out.append(dict(own_only=n in OWN_ONLY, group=None, keys=[mk(k) for k in ks], qual="", price=sum(r["price"] for r in rs), sold=max(r["sold"] for r in rs).isoformat(), exact=all(r["exact"] for r in rs), net=sum(d[k]["net"] for k in ks),
                    note="County register: %s, %d deeds pooled" % (n, len(rs)), instruments=[r["c"]["instrument"] for r in rs]))
for r in rows:
    h = next((HAVE[k] for k in r["lots"] if k in HAVE), None)
    if h: r["use"] = h; continue
    if r["why"] or r["deal"]: continue
    g_, n_ = GROUP.get(r["lots"][0], (None, ""))
    out.append(dict(own_only=False, group=g_, keys=[mk(k) for k in r["lots"]], qual=r["qual"], price=r["price"], sold=r["sold"].isoformat(), exact=r["exact"], net=r["net"], note="County register" + (": " + n_ if n_ else ""), instruments=[r["c"]["instrument"]]))
json.dump(dict(sales=out, all_deeds=[dict(key=mk(r["lots"][0]), qual=r["qual"], sold=r["sold"].isoformat(), price=r["price"]) for r in rows if r["price"]]), open(os.path.join(H, "county_sales.json"), "w"))
import pickle; pickle.dump(rows, open("/tmp/county_rows.pkl", "wb"))
if __name__ == "__main__":
    print(len(rows), "deeds;", len(out), "candidate sales")
    print(collections.Counter(r["match"].split(" (")[0] for r in rows)); print(collections.Counter(r["why"] for r in rows).most_common())
