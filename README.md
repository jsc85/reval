> **About this copy.** Private owners' and applicants' names and mailing addresses are replaced with codes (`OWNER 1A2B3C4D`, `MAIL 1A2B3C4D`). Companies and public bodies keep their names.

# MAYNARD: Jersey City Revaluation model

MAYNARD (Model for Assessing Yield, Neighborhood Abatements, Rent & Development) estimates what each taxable lot in Jersey City is worth today. It then estimates how each lot's tax bill would move if the city reassessed every lot to market value and raised the same total levy.

Jersey City's assessments date from the 2018 revaluation. Since then, prices have risen much faster in some places, and for some kinds of property, than in others. The State's average ratio for the city is **66.69%** (certified Oct 1, 2026 for tax year 2027, from sales of Jul 2025 to Jun 2026): on average, a lot is assessed at two-thirds of its market value. A revaluation resets every lot to 100%. Where a lot sits above or below that average decides whether its bill goes up or down.

**Headline results** (2026 tax list; market values as of Jan 1, 2026, the midpoint of the State's sales sample; same total levy):

| Property type | Lots | Homes | Assessed | Bill change |
|---|---:|---:|---:|---:|
| Houses (1–4 family) | 24,869 | 46,427 | $12.09B | **+12.2%** |
| Vacant land (class 1, incl. construction sites) | 1,071 | — | $1.51B | −5.7% |
| Commercial & industrial | 3,664 | — | $10.34B | −0.1% |
| Apartment buildings (5+ homes, incl. towers filed as commercial) | 2,260 | 67,088 | $14.81B | −0.0% |
| Condo buildings | 1,766 | 20,629 | $8.85B | −15.6% |
| **All rated lots** | **33,630** | | **$47.59B** | levy-neutral |

**Two areas stand out:**
- South of Communipaw Ave and west of Garfield Ave: houses **+25%**, the area as a whole +16%. Typical home bill (houses and condos together): $6,926 → $8,379 (+21%).
- Downtown (east of Jersey Ave, Paulus Hook to Newport): **−8%**; houses −11%. Typical home bill: $17,029 → $14,331 (−16%).

**Other results:**
- By ward (all property): A +9.3%, B +9.0%, C +4.6%, D +1.6%, F −0.1%, E −8.8%.
- 78% of rated lots would pay more than 2.5% extra, and 17% at least 2.5% less.
- Bill changes show the effect of a revaluation alone (sales through December 21, 2026): the 35 buildings finished in 2025–26 start out assessed as finished, since that happens with or without a revaluation. Area figures leave those buildings out. As they join the tax roll they would separately lower existing bills by about 2.5% if the levy didn't grow.

Home counts are existing homes, counted record by record from the tax file (`core/lot_homes.py`). PILOT and exempt buildings are included; proposed towers are not.

These are estimates of where a revaluation would land, not a forecast of one. The city has not announced a revaluation.

## Quick start

**Just the numbers (no installs).** `jc_reval_model.py` reads the lot-level results in `reval/reval_lots.csv`. It uses only the Python standard library.

```
python3 jc_reval_model.py                               # city summary: types, wards, rated neighborhoods
python3 jc_reval_model.py --hood "Hilltop"              # one neighborhood: by type, biggest movers
python3 jc_reval_model.py --ward F --type house         # houses in Ward F (types: house, condo, apt, com, land)
python3 jc_reval_model.py --by zip                      # by ZIP (or hood, ward, type, group)
python3 jc_reval_model.py --find "100 MONITOR"          # look up lots by address or block-lot
python3 jc_reval_model.py --adjust com:l=+20            # large commercial worth 20% more than estimated
python3 jc_reval_model.py --adjust apt:l=-10 --adjust condo=+5
python3 jc_reval_model.py --levy 15                     # bills after a 15% levy increase as well
python3 jc_reval_model.py --hood "Bergen Hill" --export bergen_hill.csv
```

**Rebuild everything from the inputs.** You need Python 3.9+ with `numpy scipy opencv-python-headless`:

```
pip install numpy scipy opencv-python-headless
./run_all.sh          # about 30 seconds: neighborhoods → model → outlines → map page, then the summary
```

The map page is `reval/jc-revaluation-map.html`. It is self-contained, so you can open it in any browser.

## What's in the folder

| Path | What it is |
|---|---|
| `jc_reval_model.py` | Summaries and what-ifs from the lot table (standard library only). |
| `reval/reval_lots.csv` | **The model's output.** One row per rated lot (33,630) and per PILOT / abated lot shown on the map (211). Columns are listed below. |
| `reval/reval_sales.csv` | The 11,176 sales the model uses, with ratio at sale, ratio moved to Jan 2026, time adjustment and comparable group. |
| `reval/reval_data.json` | Area results the map uses: neighborhoods, wards, types, the two named areas, hexagons. Per area: `chg` (all property), `rchg` (residential), `cchg` (commercial), `hchg` (homes: houses and condos), `house_chg` (houses only), `mb` / `mb2` (typical home bill now / after). |
| `reval/jc-revaluation-map.html` | The interactive map. A toggle switches its colors between the assessment gap and home price growth since 2019–20 (from `reval/price_index.json`, by neighborhood and ward), keeping the parcel, neighborhood, ward and property filters. |
| `reval/price_index.py` → `reval/price_index.json` | Neighborhood home price indexes, July 2019–June 2026, built from recorded market sale prices only (no Zillow adjustment, no estimated values). Comparable homes are matched on tax-list characteristics: for houses, lot size, families, stories, construction and year built; condo units within their complex. Separate fits for all homes, houses and condos, each with 90% intervals; neighborhoods need 40 sales and 7 in the first year. Separate from the revaluation; feeds the price index dashboard. `python3 reval/price_index.py` |
| `reval/cpi_jul_jun.json` | The dashboard's inflation adjustment: CPI-U less shelter, New York–Newark–Jersey City, averaged over each July–June year, with July 2019–June 2020 = 1 (method in `core/INFLATION_METHOD.md`). |
| `run_all.sh` | Rebuilds every output from the inputs. |
| `CHANGELOG.md` | What changed, when, why and by how much. |
| `METHODOLOGY.md` | **How the model works:** data, which lots are rated, sales and filters, time adjustment, comparables, value tiers, market value and bill change, map details, sensitivity, and open issues. |
| `reval/reval.py` | **The model.** Every rule in `METHODOLOGY.md` is in this file, with a comment saying why. |
| `reval/hoods.py`, `reval/shapes.py` | Neighborhood assignment, and the neighborhood and ward outlines (wards from `core/ward_grid.py`: parcel wards, with large parcels split along the ward map's line). |
| `reval/county_sales.py` → `reval/county_sales.json` | Matches and screens the deeds recorded July 1 – December 21, 2026, after the State's files end. The raw deed list names buyers and sellers, so it stays in the full MAYNARD package only. |
| `reval/condo_units_2026.json` | Each condo unit's 2026 assessment, used to match unit sales. |
| `reval/accuracy_check.py` | Compares the estimates made before the county sales were added with those sales. |
| `reval/sr1a_parse.py`, `core/parse_modiv.py`, `reval/zhvi_prep.py`, `reval/nh_read.py` | Parsers for the raw source files. The parsed results are included, so the parsers are optional. |
| `reval/build.sh`, `reval/page_*` | Assemble the map page. |
| `core/` | **The shared core of all three models** (see `core/README.md`): constants (`params.json`), the lot table rules every model uses to classify lots (`lots.py`: class and home-count fixes, renumbered lots, PILOT / mixed / full-tax status), the building register, the ward grid, the tax list (`out/jc_modiv.json`), and the files the buildout model shares (lot attributes, parcel outlines with 2026 bills, PILOT matches). The model publishes its neighborhoods, outlines and lot ratios back to `core/out/` for the other models. |

### `reval_lots.csv` columns

| Column | Meaning |
|---|---|
| `block_lot`, `address`, `neighborhood`, `ward`, `zip` | Identity and location. The ZIP is inferred from nearby owner-occupied lots. |
| `status` | `rated`, or `PILOT / abated` (shown on the map, not revalued). |
| `pilot_reason` | For PILOT / abated lots, one of: `listed` (city PILOT list), `statute` (40A:20 on the tax list), `land` (class 1 record of a finished building), `short` (40A:21 five-year abatement), `afford` (55:16 / 55:14K affordable housing), `abated` (flagged by the buildout model). |
| `class` | MOD IV property class (1, 2, 4A, 4B, 4C). |
| `type` | House (1–4 family), Condo building, Apartment building, Commercial / industrial, or Vacant land. |
| `comp_group` | Which sales the lot is compared with: `res`, `condo`, `apt`, `apt:l`, `com:s`, `com:m`, `com:l`, `land` or `land:l`. |
| `homes` | Homes on the lot. For condo buildings, the number of unit records. |
| `assessed_2026` | Net taxable assessment, regular part only. |
| `bill_2025`, `bill_2026` | Last year's tax on the MOD IV list, and the 2026 bill on the city's parcel data. |
| `local_ratio`, `comps_in_radius` | Median time-adjusted ratio of nearby comparable sales, and how many were within the search radius. |
| `own_sale_ratio`, `condo_unit_sales` | The lot's own sale ratio when it sold, and the number of unit sales in a condo complex. |
| `est_market_jan2026` | Estimated market value, scaled to the State's citywide total. |
| `lot_ratio` | `assessed_2026 / est_market_jan2026`. |
| `bill_change_pct` | Change from a revaluation alone, in percent: city ratio × `est_market_jan2026` / `assessed_before_reval` − 1, where the city ratio is the sum of `assessed_before_reval` over the sum of market values (0.6663). |
| `abated_assessment` | Assessed value left out of the 2026 bill under a 1–5 year abatement (N.J.S.A. 40A:21). `assessed_2026` is the taxed part; `est_market_jan2026` is the whole property's value; `lot_ratio` and the tax columns cover the taxed part. |
| `tax_now_at_2026_rate`, `tax_after_reval_same_levy` | Regular tax at the 2026 rate (2.657%), on the 2026 assessment and after the revaluation. For the 35 buildings finished in 2025–26 the first is on a part-built assessment, so most of the difference is the building being finished. |
| `sale_price_used`, `sale_month` | The lot's own sale, if one was used. |
| `mixed_pilot_lot` | 1 if the lot also has a PILOT or abated part. Only the regular part is rated. |
| `renumbered_from` | Tax lots whose values were spread onto this parcel outline (see `METHODOLOGY.md`, step 7). |
| `assessed_before_reval` | The assessment the bill change starts from: `assessed_2026`, except for buildings finished in 2025–26, which start at finished value × 0.6669. |

## How it works (summary)

Full detail is in **`METHODOLOGY.md`**.

1. **Rated lots.** Taxable classes 1, 2, 4A, 4B and 4C. PILOT and abated lots are shown but not revalued; ended PILOTs and the regularly taxed part of mixed lots are rated.
2. **Sales.** About 11,200 market sales from mid-2019 to December 2026. Most come from the State's sales files; those after June 30, 2026 come from the county register; the rest are tax-list sales and 18 large sales checked by hand, including two PILOT buildings valued as if fully taxed. Teardowns, flips, rebuilt lots and non-market deeds are filtered out.
3. **Time.** Each sale's ratio is moved to Jan 1, 2026. Homes, condos and apartment buildings use their ZIP's Zillow index; commercial uses the change between the State's last two ratios and the commercial sales' own trend. A half-year check then lines older sales up with the latest ones.
4. **Each lot's ratio.** The median of the 25 nearest sales of the same kind within 1.2 km (2.5 km or citywide for the scarcer groups), blended with the lot's own sale if it has one. Condo complexes use their own unit sales. In eleven neighborhoods, houses are tilted by where their assessment sits (value tiers). Houses, condos, apartment buildings under $10M and small commercial are then scaled so each group's predicted sales add up to what they sold for (group totals).
5. **Bill change.** Market value = assessment ÷ ratio, scaled so the city's total matches the State's; the 35 buildings finished in 2025–26 are then valued as finished. Each lot's bill changes by 0.6664 × its market value ÷ its starting assessment − 1; an area's change uses its total assessment over its total market value. The **typical home bill** on the map is the median bill across an area's houses and condo units together (each unit at its own assessment; parking and storage units and apartment buildings left out), moved by the change for those homes as a group; it is shown where an area has 10+ such homes (40 of 47 rated neighborhoods).

The weakest evidence is large property: 13 large-commercial sales, 14 apartment-tower sales and 21 large-land sales set those groups citywide. `METHODOLOGY.md` has the sensitivity table and the full list of known issues.

## Re-running from raw files (optional)

The parsed inputs (`core/out/jc_modiv.json`, `reval/sr1a_work/jc_sales.json`, `reval/zhvi_jc.json`, `reval/nh_user.json`) are included. To rebuild them:

```
python3 core/parse_modiv.py "path/to/Hudson 26 RE.txt"            # MOD IV, NJ Division of Taxation
python3 reval/sr1a_parse.py path/to/folder_with_Sales2020-2026.txt   # SR-1A, NJ Division of Taxation
python3 reval/zhvi_prep.py path/to/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
python3 reval/nh_read.py path/to/neighborhood_shapefiles reval/nh_user.json
```

`core/out/model.json`, `lots.geojson` and `pilot_lots.json` come from the buildout model. The full MAYNARD repository's `run_all.sh` rebuilds all three models in order.
