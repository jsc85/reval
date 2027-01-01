"""Homes per lot for the population handoff (Nov 2026), counted record by record from the raw MOD IV file.

Why not core/out/jc_modiv.json's `homes`: that figure (used by the revaluation model) counts only regularly taxed records,
reads unit codes with a pattern that misses house codes such as "4UNH", "2UHGAC", "D2UH" and "1UH-CBG1", and mixes
proposed buildings (PROP / PR. / FOUND records) into existing stock.

Rules here:
  - Every record on the lot counts, taxable or exempt (PILOT buildings, public housing and dorms sit on exempt records).
  - Condo unit records (qualifier C..., class 2, not commercial) are one home each; other records on a condo lot add their
    unit count only when it differs from the complex's own count (as in parse_modiv.py).
  - Other records: the unit count in the building code, once per distinct code. PROP / PR. / FOUND codes are pipeline.
  - Class-2 records with no unit code but a building (improvement value > 0, a story code, not a garage or shed) get the
    median unit count of coded class-2 records with the same number of stories ("imputed").
  - A building copied onto several lots (same code and count; same block unless 50+ homes) is split across them.
Writes out/lot_homes.json: block_lot -> {existing, pipeline, source, group, dorm}.
"""
import os, re, json, collections, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "data", "raw", "Hudson 26 RE.txt")
F = dict(block=(5, 13), lot=(14, 22), qual=(23, 33), cls=(56, 58), bdesc=(84, 98), desc2=(128, 160), impr=(430, 438), net=(439, 447))
def key_part(s):
    s = s.rstrip(); base, suf = s[:5].strip(), s[5:].strip(); base = base.lstrip("0") or "0"
    return base + ("." + suf if suf else "")
UNIT = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,4})\s*-?U(?!NIT|RBAN)")   # a period after a digit is a decimal; after a word ("MISC.330U", "PROP.8U") it is not
PROP = re.compile(r"^(PROP|PR\.|FOUND)", re.I)
STORY = re.compile(r"^(\d+(?:\.\d)?)\s*S")
NONHOME = re.compile(r"GAR|SHED|VAC|LAND|PARK|LOT\b|BILLBOARD|ANT", re.I)
def units(d):
    m = [int(x) for x in UNIT.findall(d or "")]
    return max(m) if m else 0

lots = collections.defaultdict(list); D2 = collections.defaultdict(list); NET = collections.Counter()
for line in open(SRC, encoding="latin-1"):
    if not line.startswith("0906"): continue
    g = {k: line[a - 1:b] for k, (a, b) in F.items()}
    k = f'{key_part(g["block"])}-{key_part(g["lot"])}'
    imp = g["impr"].strip(); nt = g["net"].strip()
    lots[k].append((g["cls"].strip(), g["qual"].strip(), g["bdesc"].strip(), int(imp) if imp.isdigit() else 0))
    D2[k].append((g["bdesc"].strip(), g["desc2"].strip(), int(imp) if imp.isdigit() else 0)); NET[k] += int(nt) if nt.isdigit() else 0

# median units of coded class-2 records by stories, for uncoded houses
by_st = collections.defaultdict(list)
for recs in lots.values():
    for c, q, d, imp in recs:
        n = units(d); s = STORY.match(d or "")
        if c == "2" and not q.startswith("C") and 1 <= n <= 4 and s: by_st[float(s.group(1))].append(n)
MED = {s: statistics.median(v) for s, v in by_st.items() if len(v) >= 20}

res = {}
for k, recs in lots.items():
    ex = pi = 0; src = set(); dorm = False
    # condo unit records: qualifier C + unit number. Ordinary condos are class 2; units in PILOT condo towers are a class-1
    # land record plus an exempt "X" building record (70 Greene St, 2 Second St), so count distinct qualifiers, X stripped.
    # Commercial and parking units (C8..., "COMMERCIAL", "PARKING", 4A/4B) are left out.
    cu = [r for r in recs if re.match(r"C\d", r[1]) and r[0] in ("2", "1", "15F") and not re.match(r"C8", r[1])
          and not re.search(r"COMMERCIAL|PARKING|GARAGE|RETAIL|STORE|VACANT|LAND|COMMON|ANT\.", r[2])]
    # but a C-qualified record can also be a whole tower ("56S-540U", one record per tower at Journal Squared): records
    # sharing a unit count are unit records only if there are at least half as many of them as that count
    byn = collections.defaultdict(set)
    for r in cu:
        if r[0] != "2": byn[units(r[2])].add(r[1].rstrip("X"))   # class-2 C records are always single units
    towers = {n for n, qs in byn.items() if n and len(qs) < 0.5 * n}
    cu = [r for r in cu if r[0] == "2" or units(r[2]) not in towers]
    own = {units(r[2]) for r in cu}
    ncu = len({r[1].rstrip("X") for r in cu})
    if cu: ex += ncu; src.add("condo unit records")
    seen = set()
    for c, q, d, imp in recs:
        if (c, q, d, imp) in cu: continue
        n = units(d)
        if n:
            if cu and any(abs(n - m) <= 1 for m in own if m): continue
            pr = bool(PROP.match(d))
            if any(abs(n - m) <= 1 and pr == q_ for m, q_ in seen): continue   # the same building on a PILOT pair of records
            seen.add((n, pr))                                                  # (land + "X"), or a one-unit typo (269U / 268U)
            if PROP.match(d): pi += n; src.add("proposed building code")
            else: ex += n; src.add("building code")
            if "DORM" in d.upper(): dorm = True
    if not ex and not pi:   # a finished building whose main code lost its unit count; the second description keeps the
        for d, d2, imp in D2[k]:   # approval's ("53S-B" with "PROP.53S-607U-C": 505 Summit Ave, built)
            n2 = units(d2); s1 = STORY.match(d or ""); s2 = re.search(r"(\d+)\s*S", d2 or "")
            if not n2: continue
            # built only if the approved code gives a height and today's building has reached it; with no story count in the
            # approved code ("PROP.51U-C" over a 2-story 1929 store at 163 Newark Ave) completion can't be shown: pipeline
            if imp > 0 and s1 and s2 and not PROP.match(d) and float(s1.group(1)) >= 0.8 * int(s2.group(1)):
                ex = n2; src.add("second description (built to the approved height)")
            else:   # the approved building isn't up yet (main code is the old or partial structure)
                pi = n2; src.add("second description (approved, not yet at height)")
            break
    if not ex and not pi:
        for c, q, d, imp in recs:
            s = STORY.match(d or "")
            if c == "2" and imp > 0 and s and not NONHOME.search(d) and not PROP.match(d):
                ex = MED.get(float(s.group(1)), MED.get(min(MED, key=lambda x: abs(x - float(s.group(1)))))); src.add("imputed from stories"); break
    res[k] = dict(existing=ex, pipeline=pi, source="; ".join(sorted(src)), dorm=dorm, code=recs[0][2])

# Two buildings on one lot. One tax record can describe both ("4SB-7U&4SB-4U"), and units() reads only the larger. The two
# parts are added only on these lots, where the State registry of multiple dwellings (Nov 12, 2026) gives the same total. It is
# not a general rule: on other lots with such codes the registry supports the lower count (28802-1, 212-216 Ocean Ave: 6) or
# has no entry.
TWO_BUILDINGS = {"806-11": 4, "1506-33": 4, "1508-33": 8, "2104-55": 3, "2305-51": 3, "3001-1": 9, "4801-13": 4, "5101-33": 4,
                 "5903-24": 4, "11201-30": 8, "14401-19": 11, "15102-28": 6}
for k, n in TWO_BUILDINGS.items():
    parts = [int(x) for x in UNIT.findall(res[k]["code"])]
    if "&" not in res[k]["code"] or sum(parts) != n or res[k]["existing"] != max(parts): raise SystemExit(f"{k}: the tax code changed; check its home count")
    res[k]["existing"] = n; res[k]["source"] = "building code, two buildings (matches the State registry)"

# split buildings copied onto several lots
grp = collections.defaultdict(list)
for k, r in res.items():
    for kind in ("existing", "pipeline"):
        n = r[kind]
        if n >= 20 and "condo unit records" not in r["source"]:
            codes = [d for c, q, d, imp in lots[k] if units(d) == n] + [d2 for d, d2, imp in D2[k] if units(d2) == n]
            if not codes: continue
            # proposed buildings: one approval copied onto every lot it spans. Existing buildings: only a record copied
            # onto neighboring lots with the same assessment (100 Dudley / 115 Morris), not look-alike twins elsewhere.
            if kind == "pipeline": grp[(kind, codes[0], n) if n >= 50 else (kind, k.split("-")[0], codes[0], n)].append(k)
            else: grp[(kind, k.split("-")[0], codes[0], n, NET[k])].append(k)
gi = 0
for key, ks in grp.items():
    if len(ks) < 2: continue
    gi += 1
    for k in ks:
        if key[0] == "pipeline": res[k][key[0]] = round(res[k][key[0]] / len(ks), 2); res[k]["group"] = "MLB%04d" % gi
        else: res[k]["possible_copy"] = "PC%04d" % gi   # twins or a copied record: flagged, not split (check by hand)
json.dump(res, open(os.path.join(HERE, "out", "lot_homes.json"), "w"))
print("lots", len(res), "existing", round(sum(r["existing"] for r in res.values())), "pipeline", round(sum(r["pipeline"] for r in res.values())),
      "imputed lots", sum("imputed" in r["source"] for r in res.values()), "groups", gi, "median units by stories", MED)
