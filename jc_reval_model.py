#!/usr/bin/env python3
"""
MAYNARD: Jersey City revaluation model (summaries and what-ifs)
=================================================================

Reads the lot-level output of the revaluation model (reval_lots.csv, written by reval.py) and shows who would pay
more or less if Jersey City reassessed every taxable lot to market value while raising the same total tax.

Standard library only (Python 3.8+). Usage:

    python3 jc_reval_model.py                              # city summary: types, wards, neighborhoods
    python3 jc_reval_model.py --hood "Hilltop"             # one neighborhood, with its biggest movers
    python3 jc_reval_model.py --ward F --type house        # houses in Ward F
    python3 jc_reval_model.py --by zip                     # group by ZIP (or: hood, ward, type, group)
    python3 jc_reval_model.py --find "295 JOHNSTON"        # look up lots by address or block-lot
    python3 jc_reval_model.py --adjust com:l=+20           # what if large commercial is worth 20% more than estimated
    python3 jc_reval_model.py --adjust apt:l=-10 --adjust condo=+5
    python3 jc_reval_model.py --levy +15                   # also show bills after a 15% levy increase
    python3 jc_reval_model.py --hood "Bergen Hill" --export bh.csv

How a lot's change is computed: a revaluation resets every assessment to market value and keeps the levy, so a lot's
bill moves by (city ratio / lot ratio) - 1, where ratio = assessment / estimated market value. The city ratio is the
State's 2026 equalization ratio (66.69%); the model's market values are scaled to match it, so the changes depend only
on how lots compare with each other. An area's change uses its total assessment over its total market value.

Comparable groups (--adjust GROUP=PCT): res (houses, 1-4 family), condo (condo buildings, valued from unit sales),
apt (apartment buildings under $10M assessed), apt:l (apartment towers $10M+), com:s / com:m / com:l (commercial
under $1M / $1M-$10M / $10M+), land / land:l (vacant land and construction sites under / over $1M). An adjustment changes that group's estimated market values; every lot's change is
then recomputed against the new citywide total, so the rest of the city moves the other way.

See README.md for where each lot's estimated market value comes from.
"""
import argparse, collections, csv, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
import json as _json, os as _os
_PJ = _json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "core", "params.json")))   # shared constants
STATE_RATIO = _PJ["avg_ratio_ty2027"]["value"]   # NJ average ratio for Jersey City, tax year 2027 (certified Oct 1, 2026)
TAX_RATE_2026 = _PJ["tax_rate_2026"]["value"]    # 2026 general tax rate
TYPE_ALIASES = {"house": "House (1-4 family)", "condo": "Condo building", "apt": "Apartment building",
                "com": "Commercial / industrial", "land": "Vacant land"}


def num(v):
    try:
        return float(v) if v not in ("", None) else 0.0
    except ValueError:
        return 0.0


def load(path):
    rows = list(csv.DictReader(open(path, newline="")))
    for r in rows:
        for c in ("assessed_2026", "bill_2025", "bill_2026", "est_market_jan2026", "homes", "bill_change_pct",
                  "tax_now_at_2026_rate", "tax_after_reval_same_levy", "assessed_before_reval", "abated_assessment"):
            r[c] = num(r.get(c))
        r["base"] = r["assessed_before_reval"] or r["assessed_2026"]   # 2025-26 buildings start from a finished assessment
        # est_market_jan2026 is the whole property. Bills follow the part that is taxed, so a 1-5 year abatement stays out.
        # (A building valued as finished has no abated part taken out of its value.)
        if r["abated_assessment"] and r["base"] == r["assessed_2026"]:
            r["est_market_jan2026"] *= r["assessed_2026"] / (r["assessed_2026"] + r["abated_assessment"])
    return rows


def recompute(rated, adjust):
    """Apply group adjustments to market values and rescale to the State ratio. Sets r['mkt'] and r['chg']."""
    for r in rated:
        r["mkt"] = r["est_market_jan2026"] * (1 + adjust.get(r["comp_group"], 0.0))
    scale = sum(r["base"] for r in rated) / STATE_RATIO / sum(r["mkt"] for r in rated)
    for r in rated:
        r["mkt"] *= scale
        r["chg"] = r["mkt"] * STATE_RATIO / r["base"] - 1
    return scale


def is_res(r):
    return r["type"] in ("House (1-4 family)", "Condo building", "Apartment building")


def area_stats(rows):
    """Area figures, with the same thresholds the map uses."""
    net = sum(r["assessed_2026"] for r in rows); mkt = sum(r["mkt"] for r in rows)
    homes = sum(r["homes"] for r in rows)
    res = [r for r in rows if is_res(r)]; com = [r for r in rows if r["type"] == "Commercial / industrial"]
    houses = [r for r in rows if r["type"] == "House (1-4 family)" and r["bill_2025"] > 0]
    ch = lambda rs: STATE_RATIO / (sum(r["base"] for r in rs) / sum(r["mkt"] for r in rs)) - 1
    rn = sum(r["assessed_2026"] for r in res); cn = sum(r["assessed_2026"] for r in com)
    out = dict(n=len(rows), homes=int(homes), net=net, mkt=mkt, chg=ch(rows) if mkt else None,
               rated=len(rows) >= 40 or homes >= 200 or net >= 1e8,
               rchg=ch(res) if res and (len(res) >= 10 or sum(r["homes"] for r in res) >= 100 or rn >= 5e7) else None,
               cchg=ch(com) if com and (len(com) >= 5 or cn >= 5e7) else None,
               hchg=ch(houses) if len(houses) >= 10 else None,
               mb=statistics.median(r["bill_2025"] for r in houses) if len(houses) >= 10 else None,
               up=sum(1 for r in rows if r["chg"] > 0.025) / len(rows) if rows else 0,
               down=sum(1 for r in rows if r["chg"] < -0.025) / len(rows) if rows else 0)
    return out


def pct(v, w=7):
    return f"{v:+{w}.1%}" if v is not None else " " * (w - 1) + "–"


def money(v):
    return f"${v / 1e9:,.2f}B" if v >= 1e9 else f"${v / 1e6:,.1f}M" if v >= 1e6 else f"${v:,.0f}"


def table(groups, title, only_rated=False, levy=0.0):
    print(f"\n{title}")
    print(f"  {'':38} {'lots':>6} {'homes':>7} {'assessed':>10} {'all':>7} {'resid.':>7} {'comm.':>7} {'houses':>7}"
          f" {'med. house bill':>16} {'% lots up / down':>17}")
    rows = []
    for name, rs in groups.items():
        a = area_stats(rs)
        if only_rated and not a["rated"]:
            continue
        rows.append((name, a))
    for name, a in sorted(rows, key=lambda t: -(t[1]["chg"] or 0)):
        mb = f"${a['mb']:,.0f}→${a['mb'] * (1 + a['hchg']) * (1 + levy):,.0f}" if a["mb"] and a["hchg"] is not None else ""
        print(f"  {name[:38]:38} {a['n']:6,} {a['homes']:7,} {money(a['net']):>10} {pct(a['chg'])} {pct(a['rchg'])}"
              f" {pct(a['cchg'])} {pct(a['hchg'])} {mb:>16} {a['up']:8.0%} / {a['down']:<5.0%}")


def key_fn(by):
    return {"hood": lambda r: r["neighborhood"] or "(none)", "ward": lambda r: "Ward " + (r["ward"] or "?"),
            "zip": lambda r: r["zip"] or "?", "type": lambda r: r["type"], "group": lambda r: r["comp_group"]}[by]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=next((p for p in (os.path.join(HERE, "reval", "reval_lots.csv"), os.path.join(HERE, "reval_lots.csv")) if os.path.exists(p)), "reval_lots.csv"))
    ap.add_argument("--hood", help="neighborhood name (substring, case-insensitive)")
    ap.add_argument("--ward", help="ward letter A-F")
    ap.add_argument("--type", help="house, condo, apt, com or land")
    ap.add_argument("--find", help="address or block-lot substring: list matching lots")
    ap.add_argument("--by", choices=["hood", "ward", "zip", "type", "group"], help="group the selection this way")
    ap.add_argument("--all-areas", action="store_true", help="list areas below the map's rating thresholds too")
    ap.add_argument("--adjust", action="append", default=[], metavar="GROUP=PCT",
                    help="change a comparable group's market values, e.g. com:l=+20 (repeatable)")
    ap.add_argument("--levy", type=float, default=0.0, metavar="PCT", help="levy change applied to bills, e.g. 15")
    ap.add_argument("--top", type=int, default=10, help="biggest increases / decreases to list for a selection")
    ap.add_argument("--export", metavar="FILE", help="write the selected lots, with recomputed changes, to CSV")
    a = ap.parse_args()

    adjust = {}
    for s in a.adjust:
        g, _, v = s.partition("=")
        adjust[g.strip()] = float(v) / 100
    levy = a.levy / 100

    allrows = load(a.csv)
    rated = [r for r in allrows if r["status"] == "rated"]
    pilots = [r for r in allrows if r["status"] != "rated"]
    groups_known = {r["comp_group"] for r in rated}
    for g in adjust:
        if g not in groups_known:
            sys.exit(f"unknown group {g!r}; use one of {sorted(groups_known)}")
    recompute(rated, adjust)

    sel = rated
    if a.hood: sel = [r for r in sel if a.hood.lower() in r["neighborhood"].lower()]
    if a.ward: sel = [r for r in sel if r["ward"].upper() == a.ward.upper()]
    if a.type:
        t = TYPE_ALIASES.get(a.type.lower(), a.type)
        sel = [r for r in sel if r["type"] == t]
    filtered = bool(a.hood or a.ward or a.type)

    if a.find:
        q = a.find.upper()
        hits = [r for r in allrows if q in r["address"].upper() or q == r["block_lot"].upper() or r["block_lot"].upper().startswith(q + "-")]
        print(f"{len(hits)} lots matching {a.find!r}")
        for r in hits[:60]:
            if r["status"] != "rated":
                print(f"  {r['block_lot']:14} {r['address'][:30]:30} {r['neighborhood'][:22]:22} PILOT/abated ({r['pilot_reason']}),"
                      f" not revalued; 2026 bill ${r['bill_2026']:,.0f}")
                continue
            print(f"  {r['block_lot']:14} {r['address'][:30]:30} {r['neighborhood'][:22]:22} {r['type'][:18]:18}"
                  f" assessed {money(r['assessed_2026']):>9}  market {money(r['mkt']):>9}  ratio {r['assessed_2026'] / r['mkt']:.3f}"
                  f"  bill {pct(r['chg'])}  ${r['tax_now_at_2026_rate']:,.0f} → ${r['tax_now_at_2026_rate'] * (1 + r['chg']) * (1 + levy):,.0f}"
                  + (f"  (sold {r['sale_month']} ${num(r['sale_price_used']):,.0f})" if r["sale_month"] else ""))
        return

    tot = area_stats(rated)
    print("Jersey City revaluation model (MAYNARD), 2026 tax list, market values as of Jan 1, 2026")
    print(f"  rated lots {len(rated):,}   assessed {money(tot['net'])}   est. market {money(tot['mkt'])}   ratio {STATE_RATIO:.2%} (State)")
    print(f"  PILOT / abated lots shown but not revalued: {len(pilots):,}")
    if adjust: print("  adjustments: " + ", ".join(f"{g} {v:+.0%}" for g, v in adjust.items()))
    if levy: print(f"  bills include a {levy:+.0%} levy change")
    print(f"  lots paying more (>+2.5%): {tot['up']:.0%}   about the same: {1 - tot['up'] - tot['down']:.0%}   less (<-2.5%): {tot['down']:.0%}")

    if filtered:
        s = area_stats(sel)
        print(f"\nSelection: {len(sel):,} lots, {s['homes']:,} homes, assessed {money(s['net'])}, market {money(s['mkt'])}")
        print(f"  bill change: all {pct(s['chg']).strip()}  residential {pct(s['rchg']).strip()}  commercial {pct(s['cchg']).strip()}"
              f"  houses {pct(s['hchg']).strip()}")
        if s["mb"] and s["hchg"] is not None:
            print(f"  median house bill (2025) ${s['mb']:,.0f} → ${s['mb'] * (1 + s['hchg']) * (1 + levy):,.0f} at the same levy" + (" plus the levy change" if levy else ""))
        print(f"  lots paying more {s['up']:.0%}, about the same {1 - s['up'] - s['down']:.0%}, less {s['down']:.0%}")
        if not s["rated"]: print("  (below the map's rating threshold: fewer than 40 lots, 200 homes and $100M assessed)")
        table({k: v for k, v in _group(sel, key_fn(a.by or "type")).items()}, f"By {a.by or 'type'}:", levy=levy)
        movers = sorted(sel, key=lambda r: -r["chg"] * r["tax_now_at_2026_rate"])
        print(f"\nBiggest dollar increases:")
        for r in movers[:a.top]:
            print(f"  {r['block_lot']:14} {r['address'][:30]:30} {r['type'][:18]:18} {pct(r['chg'])}  ${r['tax_now_at_2026_rate'] * r['chg']:+,.0f}")
        print(f"Biggest dollar decreases:")
        for r in movers[::-1][:a.top]:
            print(f"  {r['block_lot']:14} {r['address'][:30]:30} {r['type'][:18]:18} {pct(r['chg'])}  ${r['tax_now_at_2026_rate'] * r['chg']:+,.0f}")
    else:
        table(_group(rated, key_fn("type")), "By property type:", levy=levy)
        table(_group(rated, key_fn("ward")), "By ward:", levy=levy)
        if a.by and a.by not in ("type", "ward"):
            table(_group(rated, key_fn(a.by)), f"By {a.by}:", only_rated=not a.all_areas, levy=levy)
        else:
            table(_group(rated, key_fn("hood")), "By neighborhood (rated areas, most increase first):", only_rated=not a.all_areas, levy=levy)

    if a.export:
        cols = list(allrows[0].keys())
        with open(a.export, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols + ["market_adjusted", "bill_change_adjusted", "tax_after_adjusted_and_levy"])
            for r in sel:
                w.writerow([r[c] for c in cols] + [round(r["mkt"]), round(r["chg"], 4),
                                                   round(r["tax_now_at_2026_rate"] * (1 + r["chg"]) * (1 + levy))])
        print(f"\nwrote {len(sel):,} lots to {a.export}")


def _group(rows, key):
    g = collections.defaultdict(list)
    for r in rows:
        g[key(r)].append(r)
    return g


if __name__ == "__main__":
    main()
