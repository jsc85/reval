# MAYNARD: Jersey City Revaluation model — Methodology

How the model estimates each taxable lot's market value and its bill change in a levy-neutral revaluation, written for a reviewer. Results, files and how to run the model are in `README.md`; past changes and their effects are in `CHANGELOG.md`. Every rule here is in `reval/reval.py`, with a comment saying why.

**The idea in one paragraph.** Jersey City's assessments date from the 2018 revaluation. The State's average ratio for the city is 66.69% (certified Oct 1, 2026 for tax year 2027, from sales of Jul 2025 to Jun 2026 against the 2026 assessments): on average, a lot is assessed at two-thirds of its market value. A revaluation resets every assessment to market and keeps the levy, so a lot's bill moves by (citywide ratio ÷ its own ratio) − 1. The model estimates each lot's own ratio from the ratio of assessment to price in nearby sales of the same kind of property, moved to the Jan 1, 2026 valuation date (the midpoint of the State's sales sample), and scales all market values so the city's total matches the State's.

## Method

### 1. Data

| Source | Used for |
|---|---|
| **MOD IV tax list**, Hudson County, 2026 (`Hudson 26 RE.txt`, NJ Division of Taxation) | Every lot's class, assessment (land, improvements, net), last year's tax, deed date and price, building description, statute codes, owner mailing address. |
| **SR-1A sales files**, 2020–2026 (NJ Division of Taxation) | Every Jersey City deed from mid-2019 to mid-2026, with the State's own usable / non-usable flag and the assessment in force at the sale. |
| **Hudson County Register deeds**, Jul 1 – Dec 21, 2026 (user-supplied list) | Every deed of $100,000+ recorded after the State's files end (step 3). |
| **NJ average ratios (Chapter 123 / Table of Equalized Valuations)** | Jersey City: 72.82% for tax year 2026 (certified Oct 1, 2025; sales Jul 2024–Jun 2025) and 66.69% for tax year 2027 (certified Oct 1, 2026; sales Jul 2025–Jun 2026). |
| **Zillow Home Value Index**, by ZIP, middle tier, all homes | Price trends for homes, condos and apartment buildings by ZIP. |
| **City parcel map with 2026 bills** (jct.rbw.sh) | Parcel outlines, wards, and 2026 bills, used to check who pays full tax. |
| **City PILOT list (2025)**, matched to lots by the Buildout Gap model | PILOT lots. |
| **Neighborhood shapefiles** (user-supplied, Neighborhoods3: 53 polygons) | Neighborhood boundaries, with the user's preferred names (see `hoods.py`). |
| News reports (RE-NJ, NJBIZ, CoStar, Jersey Digs), company releases, a recorded mortgage and the State's own non-usable codes | Large sales the State's files leave out or can't place, checked and added by hand (step 3). |
| Ward map (`core/data/ward_map.kml`) | Where the ward line runs through large parcels (step 7). |

### 2. Which lots are rated

These rules live in the shared core (`core/lots.py`), so the rent-control and buildout models classify every lot the same way; each lot's status is in the building register (`core/out/buildings.csv`).

**Taxable classes.** The model rates classes 1, 2, 4A, 4B and 4C with a positive regular assessment.

**PILOTs and abatements are not revalued**, because a revaluation doesn't change what they pay. A lot is treated as a PILOT if:
- it is on the city's PILOT list;
- the tax list files it under the long-term PILOT statute (N.J.S.A. 40A:20); or
- it is a class 1 "vacant land" record whose description is a finished apartment building (a PILOT tower taxed on its land only).

**Ended PILOTs are rated.** The PILOT list keeps old projects. A lot is rated as fully taxed if either:
- its 2026 bill is at least 85% of net × 2.657%, or
- its 2025 tax is at least 85% of net × 2.335%.

This brings back 192 lots worth about $3.6B, among them the River Court towers, 545 Washington Blvd, 185 Hudson St, Journal Squared and 235 Grand St. The same test clears newer buildings that the buildout model flags as likely abated only because their bills are low.

**Mixed lots count only their regular part.** The tax list pairs a PILOT project's taxable land record with an exempt "X" building record, and `parse_modiv.py` keeps them apart. Examples are 50 Columbus Dr and 255 Brunswick St. On the map they are hatched.

**Exempt-abated housing** (class 15 under 40A:21, 55:16 or 55:14K) is drawn hatched and not rated.

**How `parse_modiv.py` reads each lot.** It keeps each lot's separate records. A lot's class is the class holding most of its value, not the most common class among its records. For condo complexes it also keeps each regularly taxed unit's assessment and last year's tax (`unit_tax`), which the typical home bill uses.

### 3. Sales

**Sources**
- **SR-1A usable sales** from Jul 2019 on, priced at $100,000 or more. The 2020–2024 files order the value fields land, total, improvements; the 2025 and 2026 files order them land, improvements, total.
  - Each sale's ratio uses the assessment in force when it sold, as in the State's own ratio study.
  - Duplicates across the yearly files are dropped.
- **Tax-list sales** (the last deed on MOD IV, 2022–2026) not covered by an SR-1A record within 3 months.
  - "Covered" includes every lot on a multi-lot SR-1A deed, so a deed the State marked non-usable can't come back through the tax list's copy. An example is 352–364 Montgomery St, sold with neighboring lots for $55M.
- **County Register sales, 767 of them, Jul 1 – Dec 21, 2026** (`county_sales.py`, `COUNTY` in `reval.py`). The State file ends with deeds recorded June 30, 2026. The user supplied every Jersey City deed of $100,000+ recorded after it (1,180). `county_sales.py` matches each to its lot (eight lot numbers corrected; three more deeds, at 585 Bramhall, 19 Whitman and 161 Seaview, have the right lot and a mistyped house number; 34 Linden Ave, listed as a six-home building, is one condo) and each condo sale to its own unit's assessment, and `county_sales.json` holds the usable ones.
  - **Screened like the State's file:** left out are estate, trust, bank, public and nonprofit sellers, deeds back to lenders, the same or related parties, possible family sales, partial interests and ground-leased land. The county has no equivalent of the State's codes, so some non-market sales may remain.
  - **Prices:** exact where the deed was read (31), else the middle of a range up to ~5% wide. The recording date less 17 days (the State files' median lag) stands in for the deed date.
  - **Not usable yet:** 91 condo units whose building isn't split into units on the 2026 list, 69 units under a PILOT or abatement, and 46 whose unit number couldn't be matched.
  - **One buyer, several deeds:** sites assembled for redevelopment (2859–2873 Kennedy; the Summit/Pavonia/Van Reipen corner; West Side/Fairmount/Duncan; Storms/Nevin; 457–463 West Side) and two mixed packages set only their own lots' values. 55–65 Cator Ave is pooled as one sale.
  - **829 Garfield** stays at the reported $50M. The county shows only the $35,569,586.51 mortgage the buyer took over (Bk 10031 Pg 501), which neither supports nor rules out $50M.
  - `MAYNARD_NO_COUNTY=1` runs without them.
  - **Check against unseen sales** (`accuracy_check.py`): the estimates made before these sales were added came out a median 5.8% low for houses (359 sales), 4.6% low for condo units (328), 5.2% low for apartment buildings (27) and 1.5% low for commercial (40).
- **Large sales confirmed in the news, added by hand** (`NEWS_SALES` in `reval.py`). The State marks most large deals non-usable (package sales, abated or newly finished buildings), and its 2022–2024 files can't place multi-lot deeds. Each added sale's ratio is its **2026 assessment over the price**, as for a lot's own sale, because several were reassessed after they sold or were abated or unfinished when sold:

  | Property | Price | Date | 2026 ratio | Group | Source |
  |---|---:|---|---:|---|---|
  | 70 Hudson St (office) | $300M | Feb 2022 | 0.33 | `com:l` | [RE-NJ](https://re-nj.com/partnership-sells-431000-sq-ft-jersey-city-office-building-for-300-million), [NJBIZ](https://njbiz.com/jersey-city-office-building-sells-for-300m/) |
  | Hyatt Regency, 2 Exchange Pl | $100.2M | Nov 2022 | 1.01 | `com:l` | [RE-NJ](https://re-nj.com/veris-completes-sale-of-hyatt-regency-jersey-city-to-taconic-hei/); State: usable |
  | Harborside 1–3 (10 Columbus Dr, 150 & 200 Hudson St) | $420M | Apr 2023 | 0.87 | `com:l` | CoStar, RE-NJ |
  | Harborside 5, 185 Hudson St (office) | $85M | Mar 2024 | 2.34 | `com:l` | [RE-NJ](https://re-nj.com/veris-under-contract-to-sell-harborside-5-its-final-office-building-for-85-million/); State: usable |
  | The Lenox, 207 Van Vorst St (225 homes) | $141.2M | Jun 2024 | 0.74 | `apt:l` | [NJBIZ](https://njbiz.com/jersey-city-apartments-sell-for-record-221-5m/) (with The Quinn, $221.5M) |
  | The Morgan, 160 Morgan St (417 homes) | $246M | Oct 2025 | 0.67 | `apt:l` | [CoStar](https://www.costar.com/article/1231518225/waterfront-high-rise-sells-in-years-biggest-multifamily-deal-for-new-jersey) |
  | The Journalist, 96–100 Tuers Ave (38 homes, new) | $13.7M | Feb 2024 | 0.78 | `apt:l` | [RE-NJ](https://re-nj.com/new-38-unit-rental-building-in-journal-square-fetches-13-7-million-matthews-says/) |
  | 125 Theodore Conrad Dr and six parking lots | $92M | Feb 2024 | 0.82 | `land:l` | State: usable (2024 file lists the other lots without values) |
  | 125 Magnolia Ave (94 homes, 5 stores) | $25M | Mar 2021 | 0.62 | `apt:l` | [NJBIZ](https://njbiz.com/25m-multifamily-sale-sets-sales-benchmark-emerging-jersey-city-neighborhood) |
  | 192 Stevens Ave nursing home, 190 Stevens Ave, parking | $24.6M | Dec 2021 | 0.80 | `com:l` | State: usable (2022 file lists the other lots without values) |
  | 1825 Kennedy Blvd (retail / office) | $16.3M | Dec 2024 | 0.64 | `com:l` | State code 29: only the assessment (set by court judgment) was the problem |
  | 115 Columbus Dr (office) | $12.5M | Jan 2024 | 0.59 | `com:m` | State code 29, as above |
  | 374–380 Communipaw Ave (40 homes, new) | $16M | Dec 2021 | 0.56 | `apt` | [NJBIZ](https://njbiz.com/multifamily-building-in-jcs-bergen-lafayette-sells-for-16m/); State code 7 (added assessment pending) |
  | 475 Communipaw Ave (40 homes, new) | $16.5M | Nov 2025 | 0.47 | `apt` | [Jersey Digs](https://jerseydigs.com/475-communipaw-jersey-city-sets-record/); State code 7 |
  | Liberty Towers, 33 Hudson St (648 homes) | $409M | Sep 2019 | 0.53 | `apt:l` | [Mack-Cali release](https://www.prnewswire.com/news-releases/mack-cali-realty-corporation-to-complete-over-820-million-of-transactions-300937857.html), [Jersey Digs](https://jerseydigs.com/mack-cali-to-acquire-liberty-towers-jersey-city/); State code 33: the building was under a PILOT when sold (exempt record, $232M), since ended (fully taxed at $215M, not on the PILOT list). Its terms aren't public; with at most a few years left, it was worth a few percent of the price, so this ratio is at most ~3% low |
  | 829 Garfield Ave (110 homes, 10 affordable; 10,100 sq ft of leased retail) | $50M | Dec 2026 | 0.62 | `apt:l` | [Newmark](https://www.nmrk.com/insights/press-releases/newmark-arranges-sale-of-829-garfield-a-newly-constructed-multifamily-property-in-jersey-city-nj), [Jersey Digs](https://jerseydigs.com/829-garfield-sets-jersey-city-record/). The deed shows $10 plus an assumed $35.6M mortgage. The lot's $6.4M sale as vacant land (Jan 2020) stays a `land:l` comparable. Zillow's index ends Sep 2026, so later sales use its last month |
  | 412 Whiton St (56 homes, built 2024) | $23.3M | Aug 2026 | 0.78 | `apt:l` | Deed price, recorded Sep 28, 2026 |
  | 295J, 295 Johnston Ave (309 homes) | ~$128M (est.) | Aug 2025 | 0.58 | `apt:l` | No deed: Inland's trust took over the owning LLCs by merger, so no State record will appear. Price = recorded PNC mortgage ($68.75M, Hudson County Register 20250904060085730) + the trust's equity ($71.7M, [Inland](https://inlandgroup.com/press-room/news-release/inland-completes-717-million-equity-raise-new-jersey-multifamily-dst)) less ~9% of that $140.5M for commissions, fees and reserves. At $124–132M the ratio is 0.56–0.59, below the group median either way |

- **Land sold under a long ground lease is left out** (`NOT_WHOLE`). 55 Jordan Ave's $47M sale (Apr 14, 2022) carries the State's market-sale flag, but it was a sale and leaseback: the same day the developer leased the land and building to its own company through Mar 14, 2121 (memorandum of lease, Bk 9665 Pg 225) and sold the property subject to that lease (deed, Bk 9665 Pg 231). The price reflects the ground rent, not the building. The Sep 2026 resale ($40.45M) is left out for the same reason.
- **State code 29 sales count for their own lot only.** The State sets a sale aside as code 29 when a court judgment set the lot's assessment. The sale is a real market sale, so it counts as that lot's own (a condo unit's sale counts toward its complex). But a court-set assessment isn't typical of the neighbors, so it joins no comparables pool and no time or tier fit. 97 sales on 47 lots, 43 of them units at 99 Hudson St. Where a lot also has a newer ordinary sale, that one stays its own sale. 1825 Kennedy Blvd and 115 Columbus Dr are hand-added comparables (table above).
- **Lots sold as vacant land and built on since** (as houses, apartment buildings or condos) count as land sales against their land assessment at the time.
- **Multi-lot deeds.** Every lot on the deed is read, in all years' files, and pooled into one sale: total assessment over the single price. Zero-filled empty slots are dropped, or single-lot sales would look multi-lot. Under $2M, same-day same-price deeds are also split by the owner's mailing street.
- **State code 30 deeds** (several parcels on one deed; the State sets them aside because no single lot's price is known) are pooled as one sale where every lot is on the record, every lot is in today's tax list and none is a PILOT. The usual rebuilt and ratio checks apply, and they set no lot's own value. 29 count: 9 houses, 11 apartment buildings, 8 commercial, 1 land (e.g. 590 Bergen Ave / 35 Kensington Ave, $12.3M). Buildings of $10M+ stay with the hand-checked pools, because three such deals moved that small group's median by 0.05 and houses by a full point. `MAYNARD_NO_CODE30=1` turns the rule off.
- **Equal prices on one day's deeds.** Separate lots' amounts are added. Where every lot shows the same amount, it could be one total repeated or each lot's own price, so eight such deeds are left out until the county records settle them (`n_equal` in the log).
- **Tax-list copies of State deeds.** The State often lists one lot of a multi-lot deed, and the tax list repeats the date and price on its other lots. A tax-list sale with the same date and price as a State deed on the same block (or on the same lot number of another block, a mistyped block) is that deed. It is skipped when the State marked the deed non-market or its own record is already used.
- **Renumbered lots** (`RENUM_SR`). A sale on a lot that no longer exists goes on its one clear successor (same house number, or a single commercial lot it merged into). It sets no own value. 5 pass the checks.
- **Development sites** confirmed in the news or the records, each against its assessment when it sold (`LAND_AT_SALE` where it has been rebuilt or renumbered since):
  - As $1M+ land: 286 Coles St / 258–282 Sixteenth St ($70M, Jul 2022, approved for a 670-home tower; $19.4M assessed), 221 Grove St ($21.5M, Jul 2020; $11.8M), 212–230 Culver Ave ($12.5M, Jan 2024; the State record shows the price 100 times over) and 310 Washington St (a 4-acre parking lot, $110.8M, Feb 2025; $18.2M).
  - As mid-size commercial, like Halladay St: 78–100 Forrest St ($15.15M, Jul 2022) and 70 Mallory Ave ($6.5M, Oct 2022; $1.98M).
  - Left out: 107 Morgan St ($54M; its assessment was raised after the sale); 195 Hudson St and the Tishman Speyer / Goldman Sachs land (partner transfers); 1 Evertrust Plaza ($42.2M, Feb 2025; no report explains it, and its only other sale is $3.75M); 200 Baldwin Ave ($5.5M; the record lists one lot twice); 20 South Cove ($24M, Oct 2025; State code 24, assessment raised from $3.8M to $17.1M afterwards); 425–435 Summit Ave, 2973 Kennedy Blvd and 58 Water St (other lots' assessments unknown); 819 West Side Ave and 47 Morton Pl (unexplained); 277–301 West Side Ave and 626 Communipaw Ave (no State record); 345 Baldwin Ave and 49–51 Morton Pl (State: not arm's-length); 206 Van Vorst St (an office building).
- **Records corrected by hand.** From the county register: the State's $975,000 sale (Mar 2024) is 88 Hancock Ave, not 148 Sherman Ave, and its $587,000 sale (Oct 2022) is 395 Cator Ave, not 197 Clendenny Ave (`SR_WRONG_LOT`); 121 and 123 Neptune Ave are two separate $750,000 sales. The $700,000 sale of 189A–191 Claremont Ave (Mar 2026), a house and the vacant lot beside it, is filed under the house, 23101-16 (`SR_MAIN_FIX`). Evidence: `projects/changes/county_register_answers_2026-12-23.md` in the full package.
- **Sales that set only their own lots** (`OWN_ONLY_SALES`). Sites one buyer assembled to redevelop say nothing about how the city assesses other houses or land, so each counts only as its lots' own sale (weight 0.5, price shared by assessment):
  - 37–45 Van Reipen Ave ($10.3M, Feb 2025; ratio 0.23, five lots);
  - 122–124 Ocean Ave with 87–93 Winfield Ave ($2.8M, five deeds, Jul 2024; 167 homes proposed);
  - 3635 Kennedy Blvd with three lots beside it ($2.45M, Apr 2025; 24 homes proposed);
  - the county-register assemblies listed above.

- **Sales of PILOT buildings** (`PILOT_SALES` in `reval.py`). A buyer pays what the building would be worth fully taxed plus the value of the tax it saves until the PILOT ends. So the **fully taxed value = price − present value of (full tax − PILOT)** over the remaining term:
  - Full tax is the building's own assessment (land plus the exempt building record) × the 2025 rate. The city keeps that assessment the same way it keeps a taxable one; nothing has been revalued since 2018.
  - The PILOT payment is the city's PILOT list figure (2024 billing).
  - Both grow 3% a year and are discounted at 8%, as in the rent-control model.
  - The ratio is the assessment over the fully taxed value.
  - Rent control needs no adjustment: PILOT and taxable new buildings in redevelopment areas share the same exemption (Ch. 260 A(3)), and Ord. 26-089 came after the valuation date.

  | Property | Price | PILOT | Tax savings (PV) | Fully taxed value | Ratio | Source |
  |---|---:|---|---:|---:|---:|---|
  | Urby, 200 Greene St (763 homes), Apr 2025 | ~$430M valuation | $2.58M vs $6.68M full tax, ends Feb 2027 | $6.8M | $423.2M | 0.68 | Veris bought Ironstate's 15% for $38.5M at a ~$430M valuation ([MarketScreener](https://www.marketscreener.com/quote/stock/VERIS-RESIDENTIAL-INC-12096/news/Veris-Residential-Acquires-Ironstate-Holdings-15-Stake-In-Jersey-City-Urby-For-38-5-Million-49676588/), [Yahoo/Bloomberg](https://finance.yahoo.com/news/veris-buying-whole-tower-betting-154300535.html)) |
  | Rivet and Rivet 26, 23 & 26 University Place Blvd (363 homes), Feb 2025 | $121M | $0.92M vs $2.46M full tax, ends 2048 / 2051 | $21.1M | $99.9M | 1.05 | [Jersey Digs](https://jerseydigs.com/rivet-jersey-city-sells/); the land was bought from NJCU in Dec 2024 (State deeds, code 15), so the sale is fee simple |

  Left out: affordable-housing PILOTs (107 Manning Ave, 259 Van Nostrand Ave, 2595 Kennedy Blvd), where rents are restricted. Also left out: Haus25, which was not sold, and small five-year-abatement sales (211 Baldwin Ave, 60 Cottage St), whose group already has 149 sales. With an 8% discount rate the Rivet's ratio is 1.05; with 6% it is 1.11 and with 10% it is 1.02. Set `MAYNARD_NO_PILOT_SALES=1` to run without these sales.

  How the list was built: every deed of $8M or more since January 2021 in the State's files and the tax list (about 140), and large deeds on lots in the city's PILOT list since mid-2019, were checked against their State code and the news. Kept: arm's-length sales of operating buildings. Left out: development sites and approvals (code 24), affordable-housing sales (code 21, e.g. 2555 and 2540 Kennedy Blvd, 353–381 Montgomery St), sales that include a going business (code 23, e.g. the 178 Ogden Ave nursing home), leasebacks (28), partial interests, government and related-party transfers, multi-parcel packages without a split price (30), PILOT and abated buildings (the Rivet buildings, Urby, Haus25, 280 Fairmount Ave), and buildings still assessed as land or a shell (211 Baldwin Ave).

**Filters**
- **Ratio between 0.15 and 2.5.** For homes, condos and apartment buildings, the ratio must also fall between **0.25 and 1.6**: about half to three times the houses' citywide median of 0.56. A price far above the assessment is usually a teardown or assemblage, and one far below it is a partial or distressed transfer. This removes 37 sales.
- **Below 0.15, a sale can still set its own lot.** The price says nothing about other lots, but it is the best evidence for the lot itself. When the lot is a single vacant or commercial parcel whose assessment hasn't changed since, the sale sets that lot's value in full (not the usual half) and joins no comparables pool. Two lots qualify: 3037–3041 Kennedy Blvd (7803-7, an empty development site assessed at $856,100; $6.75M, May 2026) and 84 Stegman St (25002-24; $150,000, May 2024).
- **Flips:** a resale within 24 months at 40% or more above the earlier price, after the ZIP's price trend, was very likely renovated in between. The resale is dropped. This removes 155 house, 52 condo and 2 apartment sales.
- **Rebuilt lots:** a house or apartment-building sale whose assessment has since changed by more than half, up or down. These are usually new construction or a gut renovation around the sale. Commercial sales are kept either way.
- **Development-site sales** (parking, vacant land, foundations, proposed buildings) are not used as comparables for large commercial.
- **Vacant land:** State and county register sales of lots that were vacant when sold, including lots built on since, each against its land assessment at the time, plus the hand-checked development sites above.
- **Excluded lots:** PILOT lots, mixed lots (except sales of their regularly taxed units, below), and condo complexes (except through their unit sales).
- **Mixed condo complexes.** Where a complex mixes regularly taxed units with PILOT or abated ones, a unit's sale counts if that unit is regularly taxed today and was assessed within a third of today's value when it sold. This adds 76 unit sales, e.g. 15 Enterprise Ct (29), 110 Liberty View Dr (13), 88 Morgan St (13), 122 River St (7), 1 Shore Lane (2), 201 Marin Blvd (1). Most units in 1 Shore Lane, 20 Newport Pkwy and 201 Marin Blvd are abated, so few sales qualify.

**Result: 11,176 sales** (2,752 of them from Jul 2019 to Jun 2021).

| Group | Sales | Median ratio (Jan 2026) |
|---|---:|---:|
| `res` houses | 4,581 | 0.562 |
| `condo` units | 5,725 | 0.787 |
| `apt` apartment buildings, under $10M assessed | 228 | 0.622 |
| `apt:l` apartment buildings, $10M+ | 14 | 0.680 |
| `com:s` commercial, under $1M | 319 | 0.595 |
| `com:m` commercial, $1M–$10M | 101 | 0.631 |
| `com:l` commercial, $10M+ | 13 | 0.658 |
| `land` vacant land, under $1M | 64 | 0.371 |
| `land:l` vacant land, $1M+ | 21 | 0.765 |

Another 110 sales set only their own lots' values.

The fourteen `apt:l` sales are 412 Whiton St, 829 Garfield Ave, 270 Tenth St, 197 and 207 Van Vorst St, 160 Morgan St, 125 Magnolia Ave, 96–100 Tuers Ave, 65 Maple St, 76 Central Ave, Liberty Towers, 295J, Urby and the Rivet. The thirteen `com:l` sales are 95 Greene St ($94.5M, Feb 2020), 101 Hudson St, 15 Exchange Pl, 135 Greene St and 200 Polar Way from the State's files, and eight added by hand: 70 Hudson St, the Hyatt Regency, Harborside 1–3, Harborside 5, 192 Stevens Ave, 1825 Kennedy Blvd, 545 Washington Blvd and 14 Burma Rd.

### 3b. Partly abated property

648 lots (1,285 tax records, $210M of assessed value) have part of their assessment exempt for one to five years under a city abatement (N.J.S.A. 40A:21; tax-list codes G, I, J, K, L, N, O). A buyer pays for the whole property, and the State's sale records use the whole assessment, so:
- **Sale ratios and market values** use the full assessment (taxed part + exempt part).
- **Bills and the levy** use only the taxed part. The exempt share is assumed to carry over unchanged in a revaluation, so an abatement doesn't show up as a revaluation effect.

### 4. Time adjustment (to Jan 1, 2026)

Each sale's ratio is restated as if the sale happened on the valuation date. That date is **Jan 1, 2026**, the midpoint of the sales behind the State's 66.69% (Jul 2025–Jun 2026), so the city total the model is scaled to describes the same date. Sales after it are moved back.

**Homes, condos and apartment buildings** use their ZIP's Zillow index: ratio × ZHVI(sale month) / ZHVI(Jan 2026). The index runs through November 2026; a later sale uses the latest month.
- A lot's ZIP is the most common mailing ZIP among its 15 nearest owner-occupied lots.
- 07310 (Newport) has too few owner-occupied lots and a new-condo-driven jump in its index, so it uses 07302's series.

**Commercial** uses two rates:
- For the 12 months before Jan 2026, and after it: the State's own year-over-year change, 72.82 / 66.69 − 1 = **9.2%**. The two ratios come from sales a year apart (midpoints Jan 2025 and Jan 2026), with assessments that barely moved.
- Before that: the drift of small and mid-size commercial sale ratios over time, fitted on those sales themselves as a straight line.

**Then a check by half-year.** Assessments barely moved over the period, so once adjusted, older sales of each kind should show about the same ratio as the latest ones (Jan 2025 on). They didn't:
- Home sales from 2019–2023 still came out 5–15% high. The Zillow index for the ZIP rose less than the prices of the homes that sold.
- Commercial prices rose fast to 2021 and then went flat (raw ratios about 0.95 in 2019 and 0.65 from 2021 on), which one straight line can't follow.

So each family (homes, condo units, apartment buildings, commercial and land) gets a residual index by half-year: the median adjusted ratio in that half-year against the median of the latest sales. That difference is taken out of every older sale; a half-year with fewer than 15 sales borrows the half-years either side. Afterwards, the median adjusted ratio is flat by year: homes 0.56, condo units 0.80 and small and mid-size commercial 0.61–0.62 in every year from 2019 to 2025. Hand-checked sales get the same correction but don't set it.

**By ZIP for homes and condos.** The same check is then done ZIP by ZIP for homes and condo units (07310 with 07302), because Zillow's index understated growth by different amounts in different ZIPs: after the citywide step, older downtown condo sales (07302) still came out about 9% high against recent ones and Heights condo sales (07307) about 12% low. A ZIP's own residual index is used where it has 10+ recent sales; otherwise the citywide one. Afterwards the adjusted ratios show no trend by year in any ZIP.

### 5. Each lot's ratio

1. **Comparable group.**
   - Class 2 → `res`. A class 2 "common area" record is a condo complex → `condo`. So is a class 2 record with 3+ unit qualifiers and a 5+ home description (Port Liberte's Shearwater Ct buildings, which the tax list doesn't mark "common area").
   - Class 1 → `land`, or `land:l` at $1M+. This includes construction sites the tax list still files as land with a planned building ("PROP.42S-887U"); their planned homes are not counted. A class 1 record describing a finished building ("6S-69U") whose regular part is fully taxed is an apartment building (198 Academy St).
   - Class 4C, and class 4A/4B lots whose records describe 5+ homes (about 470 towers filed as commercial, such as 270 Johnston Ave and 1 Harborside Pl) → `apt`, or `apt:l` at $10M+.
   - Other 4A/4B → `com:s`, `com:m` or `com:l` by assessment.
   - A class 2 record of $5M+ whose building is under 5% of its value is land (25 Van Reipen Ave, 9 West St). Two rental towers whose descriptions give stories but no home count (505 and 626 Summit Ave) are set as apartment towers by hand (`HOMES_FIX`). Four mixed-use buildings whose records hide their homes (566–68 Newark Ave, 210 Ninth St, 10 South St and 725–41 Secaucus Rd) are set the same way.
   - A building finished in 2025–26 with 5+ homes counts as an apartment building even where the tax list still files it as commercial or vacant land (25 Cottage St, 189 Phillip St, 70 Mallory Ave, 136 Delaware Ave, 46 Cottage St).
   - The home counts shown for lots and areas are the population handoff's checked counts (`core/out/homes_by_lot.json`). The tax record's own count only decides which comparables a building uses. A few new two- and three-family houses still assessed as land stay in vacant land until the tax list describes them.
2. **Local ratio** = median of the 25 nearest sales in the group within the search radius. Ties at the cut-off (two sales of one lot, or units of one condo complex, at the same spot) go to the newer sale, so the choice doesn't depend on how the search tree is built:
   - 1.2 km for `res`, `condo`, `apt` and `com:s`;
   - 2.5 km for `com:m` and `land`;
   - citywide for `apt:l`, `com:l` and `land:l`.

   With fewer than 8 sales in range, the local median is blended with the group's citywide median in proportion (n / 8).
3. **Own sale.** A lot that sold itself is half its own sale ratio and half its neighbors'.
4. **Value tiers within a neighborhood.** Steps 2–3 assume the city assessed bigger and smaller, plainer and fancier homes alike. The standard check is the IAAO price-related bias: within a neighborhood, how the sale ratio moves as value doubles, with value taken as the average of the price and the assessment ÷ median ratio, so neither side biases it.
   - **Citywide** the bias is −0.04, inside the ±0.05 standard.
   - **In eleven neighborhoods** with 30+ house sales the pattern is clear (|t| ≥ 2; refit on every run): Van Vorst Park, Journal Square, Paulus Hook, Bergen Hill, Harsimus Cove, State College, Jackson Hill North and Hamilton Park (more valuable houses assessed relatively lower), and Western Slope, the Hilltop and Hudson City (the reverse). The list moves as sales are added, because several neighborhoods sit close to |t| = 2, so treat the tilt as approximate.
   - There each house's neighbor ratio is multiplied by 2^(b × log2(its assessment ÷ the neighborhood's median house assessment)). The slope b is shrunk toward zero by n ÷ (n + 50), capped at ±0.3, and the position is held to the range the neighborhood's sales cover. A house's own sale is left as is.
   - The neighborhood's houses are then rescaled to keep their total market value, so the tilt moves the change between houses without changing the neighborhood's figure.

   | Neighborhood | b | Lowest fifth | Middle | Highest fifth |
   |---|---:|---|---|---|
   | Van Vorst Park | −0.18 | −12% → −17% | −11% → −11% | −9% → −6% |
   | Journal Square | −0.13 | +19% → +13% | +21% → +20% | +19% → +24% |
   | Paulus Hook | −0.12 | −12% → −14% | −12% → −12% | −12% → −9% |
   | Bergen Hill | −0.10 | 0% → −4% | +1% → 0% | −1% → +3% |
   | Harsimus Cove | −0.09 | −13% → −16% | −12% → −12% | −11% → −9% |
   | State College | −0.09 | +40% → +37% | +37% → +36% | +34% → +37% |
   | Jackson Hill North | −0.06 | +20% → +15% | +19% → +18% | +17% → +19% |
   | Hamilton Park | −0.06 | −10% → −12% | −12% → −12% | −12% → −11% |
   | Hudson City | +0.05 | +13% → +15% | +13% → +14% | +11% → +9% |
   | Hilltop | +0.09 | +11% → +17% | +13% → +13% | +11% → +8% |
   | Western Slope | +0.09 | +16% → +21% | +17% → +18% | +15% → +11% |

   The figures are each fifth's median bill change (fifths by assessment), without → with the tilt (`MAYNARD_NO_TIERS=1` runs without it). The State's sales files can't give price per square foot (their living-area field doesn't hold real values) and the tax list has no living area, so size is handled through the assessment rather than directly.
5. **Condo complexes** are valued from their own unit sales, weighted n / (n + 3) against the local condo ratio. 1,168 complexes have unit sales.
6. **Group totals** (`reval/group_totals.py`). The median is the right ratio for one lot, but a group's share of the levy depends on its total value. New Jersey's own class ratios are total assessments over total prices for the same reason. So every sale is predicted from other lots' sales the way step 5 values a lot, and each group's neighbor ratios are multiplied by F = total predicted ÷ total sold for:

   | Group | Sales | F | Effect on the group's value |
   |---|---:|---:|---:|
   | Houses | 4,581 | 1.015 | −1.5% |
   | Condo units | 5,725 | 0.992 | +0.8% |
   | Apartment buildings under $10M | 228 | 0.990 | +1.0% |
   | Commercial under $1M | 319 | 0.977 | +2.4% |

   - F moves the group's total and leaves the spread between its lots alone. A lot's own sale is left as is.
   - Only these four groups get one: they have 200+ sales, and the factor holds up on later sales it wasn't fitted to. Mid-size commercial comes out about 16% low, but only because of a few redevelopment sites, and the $10M+ and land groups have too few sales, so those keep the median.
   - One factor per group covers the city. By ward, houses are within 0–3.6% of it, and separate regional factors predicted later sales no better.
   - `MAYNARD_NO_GROUP_TOTALS=1` runs without it (houses +13.7%, condos −16.4%).

### 6. Market value and bill change

1. **Market value** = assessed / ratio. All values are then scaled by a common factor (0.982) so the city's total matches the State: $47.59B assessed / 0.6669 = $71.37B.
2. **Buildings finished in 2025–26** were assessed part-built on Oct 1, 2025, so 35 lots are valued as finished instead (`reval/finished_2025_26.json`): homes × $575,000 downtown and in Newport, $400,000 in Journal Square and the Heights and $380,000 elsewhere, unless the estimate was already higher. Either way the lot counts as finished. None is assumed to get a PILOT. The largest is 55 Hudson St (1,017 homes, $585M; temporary certificate of occupancy CO-2026-000555, Dec 15, 2026). They add $1.88B, for a city total of **$73.26B**.
3. **Bill change** = 0.6664 × market value / starting assessment − 1, where 0.6664 is the sum of starting assessments over the sum of market values. The levy stays the same, so the changes net to zero in dollars across rated lots.
   - **Starting assessment** is the 2026 assessment, except for those 35 lots, which start at finished value × 0.6669 (or their 2026 assessment, if higher). A finished building is reassessed with or without a revaluation, so this leaves the effect of the revaluation alone.
   - **New buildings joining the roll** would separately lower existing bills by about 2.5% if the levy didn't grow. For both effects together on an existing lot: (1 + change) × 0.9752 − 1. `new_building_relief` in `reval_data.json` holds the 2.5%; `assessed_before_reval` in `reval_lots.csv` holds each lot's starting assessment.
4. **Areas.** An area's change uses its total assessment over its total market value, so large buildings weigh in proportion to their value. The 35 finished buildings are left out of area figures.
   - Example: Hilltop is +0.9% overall even though 90% of its lots pay more. Its houses are +14%, but two apartment towers assessed at $111M and $91M (32 Oakland Ave, 532 Summit Ave) are at −3.7%.
5. **Rating thresholds.**
   - An area is rated if it has 40+ lots, 200+ homes or $100M+ assessed.
   - Its residential figure needs 10+ residential lots, 100+ homes or $50M.
   - Its commercial figure needs 5+ commercial lots or $50M.
   - Its home figure and typical home bill need 10+ homes counting houses and condo units together (step 7). The house-only figure, kept in the data as `house_chg`, needs 10+ houses.

### 7. Map details

- **Typical home bill** (on the area cards and tables): the median 2025 bill across an area's houses (1–4 family) and condo units together. Each condo unit counts at its own assessment × the 2025 rate (2.335%, exactly what every house was billed), so units added part-way through the year count at a full year; parking spaces and storage units (under $50,000 or a quarter of the complex's median unit) are left out, and in complexes that mix taxed and abated units only the taxed units count. Apartment buildings are left out because tenants get no bill. Shown where an area has 10 or more such homes (3 for a hexagon). After a revaluation it moves by the change for those houses and condos as a group ("Bills, homes"). 40 of the 47 rated neighborhoods qualify; the other seven have no homes (Hackensack Riverfront, Croxton, LSP Industrial, Exchange Place), only apartments (Grove Street), or fewer than 10 houses and no condos (Canal Crossing, Greenville Yards). House-only changes are kept in `reval_data.json` as `house_chg`.
- **Renumbered lots.** 30 groups of tax lots that were split or merged after the parcel map was drawn have no outline of their own. They are matched to unused outlines with the same block and lot base, and their values are spread by area. Examples are 72 Montgomery St and 16 Van Keuren Ave.
- **Neighborhoods** come from the user's polygons, cut to land, with these renames:
  - Paulus Hook (from Palus Hook), Lackawanna (Van Leer and Hoboken Yards), Hilltop (St. Joe's), County Plaza (St. Aedan's; named for the county-owned County Plaza site at 257 Cornelison Ave inside it), Reservoir, Greenville (St. Paul's);
  - West Bergen (St. Pete's), Grove Street (Gregory Park), Liberty Harbor (Harbor Place), Hudson Exchange (Metroplaza);
  - Powerhouse Arts District, The Village, Hackensack Riverfront;
  - Riverview (Washington Village), Croxton (Meadowlands); Our Lady of Mercy (west of Kennedy Blvd) is merged into Country Village.

  Jackson Hill is split at the district line (Claremont Ave): Jackson Hill North in Bergen-Lafayette, Jackson Hill South in Greenville.
- **Wards** come from each parcel's ward on the city parcel map, which is exact along streets. A parcel carries one ward even where the ward line runs through it, though, so parcels of about 6,000 sq m or more (rail and highway corridors, Route 440 and Bayfront tracts, park land, the Newport piers) are split along the ward map's line wherever the two disagree (`core/ward_grid.py`). Slivers a few metres wide join the ward around them. Each lot's ward is the result at its centre.
- **Color scale.** 19 bins from −50% to +50%. Changes between −2.5% and +2.5% are yellow. There is a color-blind palette option.

## Sensitivity

Accuracy and robustness tests: `tests/run_tests.sh`, results in `tests/valuation_tests_2026-12-23.md`.

The thinnest evidence is the three citywide groups: large commercial (13 sales), apartment towers (14) and large vacant land (21). Together they carry about $20B of assessment. `--adjust` shows how much rides on them:

| Case | Houses | Condos | Apartments | Commercial | Vacant land |
|---|---:|---:|---:|---:|---:|
| Base | +12.2% | −15.6% | −0.0% | −0.1% | −5.7% |
| Large commercial worth 20% less | +15.6% | −13.1% | +2.5% | −10.4% | −2.9% |
| Large commercial worth 20% more | +9.1% | −18.0% | −2.4% | +9.6% | −8.3% |
| Apartment towers worth 15% less | +16.5% | −12.4% | −7.8% | +3.7% | −2.1% |
| Apartment towers worth 15% more | +8.3% | −18.6% | +7.2% | −3.6% | −9.0% |
| Condos worth 10% less | +14.0% | −22.9% | +1.5% | +1.5% | −4.2% |
| Houses worth 5% more | +16.2% | −16.8% | −1.4% | −1.5% | −7.0% |
| Large land worth 25% less | +12.9% | −15.1% | +0.5% | +0.5% | −23.6% |
| Large land worth 25% more | +11.6% | −16.1% | −0.6% | −0.7% | +12.1% |

Setting the large-commercial group's median ratio directly (`MAYNARD_COML_RATIO=0.60` or `0.90` when running `reval/reval.py`; base 0.66):

| Large-commercial ratio | Typical home bill, south of Communipaw / west of Garfield | Houses citywide | Downtown houses |
|---|---:|---:|---:|
| 0.60 | +19.3% | +10.7% | −12.2% |
| **0.66 (base)** | **+21.0%** | **+12.2%** | **−11.0%** |
| 0.90 | +25.8% | +16.8% | −7.4% |

Drawing the 27 large-apartment and large-commercial sales again at random 4,000 times gives a 90% range for houses of about +9% to +15%, condos −18% to −14%, apartments −4% to +5% and commercial −5% to +6%.

**The direction holds in every case:** houses pay more and condos pay less. How much commercial and apartment towers move depends on their few sales. The large-commercial sales range from 0.29 (70 Hudson St) to 2.3 (Harborside 5), so that median of 0.66 is the most fragile number in the model.

## Known issues (not yet fixed)

1. **Large property still rests on few sales** (see Sensitivity): 13 large-commercial, 14 apartment-tower and 21 large-land sales.
   - **Should large commercial borrow from smaller commercial?** Its median (0.664) has a bootstrap 80% range of 0.60–0.73, which now includes the $1–10M commercial median (0.631), so the sales alone don't show that the two groups differ. It is kept separate because office values have fallen since 2020, a plausible reason for a higher ratio. Apartment towers are close to the line too: their 80% range, 0.62–0.72, just reaches the smaller buildings' 0.622.
   - **295J's price is an estimate** (step 3). It changed hands by merger, so no deed or State record will appear. If Inland's offering memorandum or a later filing gives the actual price, replace the estimate.
   - **Liberty Towers' remaining PILOT at sale is unknown** (step 3); the ratio may be up to ~3% low.
   - **30 Montgomery St** (368,000 sq ft office, 61% leased; Real Capital Solutions and Lamar, 2026): the sale price isn't known. The county register shows an October 2026 deed for about $16.75M, but the same owner is on both sides, so it isn't used.
   - **Settled tax appeals could test the office group.** The city council authorizes each Tax Court settlement by resolution, listing the property, tax years and settled assessment; under Chapter 123 a settled assessment ÷ the year's average ratio gives the market value both sides accepted. Those are negotiated values, not sales, so they would check the office ratio rather than replace it. The resolutions sit in the city's council records, which this workspace can't reach.
2. **The added sales use their 2026 assessment.** Where the city reassessed a property right after it sold, its ratio partly reflects the sale itself, so these sales may look closer to the city average than other property of their kind.
3. **Large land is valued on very little evidence.** The biggest sites, such as 108 and 16–60 Sixth St, 808 Pavonia Ave and 242 Hudson St, all get the same citywide ratio.
4. **The ward map is approximate along ordinary streets.** Lots there keep the parcel map's ward. Where the two sources disagree on a whole block of ordinary lots, the parcel ward is kept; there are about 140 such lots, mostly in Jackson Hill, Waverly, Greenville and Van Vorst Park.
5. **PILOT and abated lots are not revalued.** Their payments are set by agreement or statute. If they paid full tax, the burden on everyone else would fall. The rent-control workbook covers that question.

## Also noted

- Renovations by owners that never changed the assessment can't be seen in this data. The city's building-permit records would show them: flag sales within two years after an alteration permit and compare.
