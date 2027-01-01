# MAYNARD core: shared data for the three models

The revaluation, rent-control and buildout models answer different questions and stay separate, but they describe the same lots and buildings. This folder holds what they share, so each building is classified once and each constant is typed once.

Models read shared files **only from `core/`**, never from each other's folders. Each standalone package ships a copy of this folder.

## What's here

| File | What it is | Made by |
|---|---|---|
| `params.json`, `params.py` | Shared constants with their sources: tax rates, the State's average ratios for tax years 2026 and 2027, the Chapter 123 band, the levy, the median home bill, the city's share of the rate and of PILOTs, the full-tax test, the ordinance and appeal years. | Edited by hand |
| `lots.py` | The lot table rules: MOD IV records with the class and home-count fixes, lots renumbered after the parcel map was drawn, lot positions, and each lot's tax status (PILOT, mixed, paying full tax, exempt-abated). | Code; used by the revaluation model and the register |
| `register.py` → `out/buildings.csv` | **The building register**: one row per tax lot or parcel (35,815: the 35,718 tax-list lots plus parcel outlines that renumbered lots are spread over), plus 17 rental buildings the rent model counts separately inside a shared lot. Columns: address, class, homes, year built, plan area (from the full zone join, so condo complexes, towers and public land have one too) and the plan's adoption date, ward, neighborhood, assessments, bills, PILOT-list match, **tax status and reason**, approval state, the revaluation model's ratio, and the rent-control model's building list (`rent_*`). | `python3 core/register.py` |
| `out/derived.json` | Figures derived from the register: plan-area rental construction per year and 2026 tax per new home, and the start years the reconciliation changed. | `core/register.py` |
| `reconcile.py` → `out/reconciliation.md` | Status counts, where the models disagreed and how it was settled, and the shared figures that replaced each model's own copy. | `python3 core/reconcile.py` |
| `parse_modiv.py` → `out/jc_modiv.json` | The 2026 MOD IV tax list for Jersey City, one record per lot with its regular, PILOT and exempt parts and each condo unit. Homes: one per residential condo-unit record on condo lots, otherwise from the building description. | `python3 core/parse_modiv.py` (needs the raw file in `data/raw/`) |
| `ward_grid.py` | Ward of every spot of land: parcel wards, with large parcels split along the ward map's line. | Code; used by the revaluation and buildout models |
| `approved.py` | Approved-but-not-started test for "PROP." buildings ($500,000 of building value). | Code; used by the buildout model and the register |
| `INFLATION_METHOD.md` | The method to use when adjusting rent series for inflation (CPI-U less shelter, NY–Newark–Jersey City, with its monthly values, base periods and labeling). The revaluation map's after-inflation price view uses the same deflator. | Reference |
| `mailing.py` → `out/mailing_keys.json` | Each lot's owner mailing address in one standard form (building key and full key with suite), so a landholder's lots match however the address is written. | `python3 core/mailing.py` |
| `address/` | Address tools from the companion addresses-and-owners project: the mailing-address standardizer and the typed-address → lot matcher with its lookup table (see `address/README.md`). | Code and data; used by `mailing.py` and the buildout's PILOT-list matching |
| `owner_names.py`, `redact.py` | Keep private owners' names out of public pages and shared packages: companies and public bodies stay, anyone else becomes a code. The key, `data/owner_code_key.txt`, is never packaged. | Run by `export.py` and `tools/package.sh` |
| `publish.py` | Copies a model's shared outputs into `out/` (catalog below). | `python3 core/publish.py buildout` / `reval` |
| `data/` | Inputs: the ward map (KML), the buildout model's MOD IV extract (`modiv_lots.json`, same values as `jc_modiv.json`), the rent model's plan-area rental extract (`rdp_rentals.json`) and abated-building list with PILOT end years and sources (`abated_add.json`), and redevelopment plan adoption dates from the city's plan-district data (`plan_dates.json`, 43 plans). | Source files |

### Shared outputs published by the models

| File in `out/` | Made by | Used by |
|---|---|---|
| `model.json` | buildout (lot attributes: zone, plan, units, stories, year built, 2026 bill, flags) | revaluation, register, ward grid |
| `lots.geojson` | buildout (parcel outlines with 2026 bills and wards) | revaluation, ward grid |
| `pilot_lots.json` | buildout (lots matched to the city's PILOT list or urban-renewal owners) | lot table, register |
| `lot_plan.json` | buildout (redevelopment plan of every lot, from the full zone join) | register |
| `lot_hood.json`, `hood_rename.json` | revaluation (neighborhood of every lot) | buildout export, register |
| `shapes.json` | revaluation (neighborhood and ward outlines) | buildout map |
| `reval_lots.csv`, `reval_data.json` | revaluation (each lot's assessed ÷ market ratio; sales-group medians) | register, rent control, views |

## Tax status (one per building)

| Status | Meaning |
|---|---|
| `taxable` | Pays regular tax on its whole assessment. Reason `ended`: on the PILOT list or coded as a PILOT, but billed full tax (at least 85% of net × rate in 2025 or 2026), so the PILOT is over. |
| `pilot` | Long-term PILOT: on the city's list (`listed`), filed under N.J.S.A. 40A:20 (`statute`), a finished building filed as land (`land`), or approved after the list (`approved PILOT`). |
| `mixed` | A regularly taxed part plus a PILOT or abated part (e.g. 50 Columbus Dr). Only the regular part is revalued. |
| `abated-5yr`, `abated-affordable` | Exempt under the five-year abatement law (40A:21) or the affordable-housing exemptions (55:16, 55:14K). |
| `abated-likely` | Bills far below similar new buildings (the buildout model's test), not cleared by the full-tax test. |
| `exempt` | Other class 15 property (public, nonprofit, religious). |

## Run order

`../run_all.sh` runs everything: mailing keys → buildout lot steps → publish → revaluation → publish → register and reconciliation → buildout export → rent control → cross-model views (`views/`).

## Subsidized housing

`subsidized.py` flags lots with federally subsidized housing and writes `out/subsidized_lots.json` (lot → programs, units, affordability end year, how matched). Its inputs are in `data/subsidy/`: HUD Multifamily Assistance & Section 8 contracts (Oct 2026), FHA insured mortgages, and the HUD LIHTC database (through 2024), all filtered to Jersey City; see `data/subsidy/README.md`.
- Addresses are matched with the shared address matcher: exact first, else the nearest lot on the same side of the street.
- Lots from the rent-control verification are added where a project covers several lots.
- 106 lots are flagged; 15 source rows are unmatched (new or multi-site LIHTC projects).
- The rent model uses it to drop actively subsidized buildings from the No rent control scenario.

## Home counts

`lot_homes.py` counts homes per lot record by record from the raw MOD IV file: taxable, PILOT and exempt records alike. `parse_modiv.py` runs it and stores:
- `homes`: existing homes;
- `homes_pipeline`: proposed and under-construction homes;
- `homes_source`: where each count came from;
- `homes_regular_v1`: an older count that reads only regularly taxed records, kept because the revaluation's comparable groups use the larger of the two (`_hm` in `reval/reval.py`), so development sites keep their groups.

Rules:
- **Condo units:** class-2 condo unit records count one each; PILOT condo towers count one per unit qualifier.
- **Other buildings:** the building-code unit count, once per building.
- **Second description:** an approved building's count counts as existing only if the approved code gives a height that today's building has reached.
- **Uncoded houses:** a typical count by number of stories.

## Keeping documents current

`params.json` is the only place shared constants are typed. Reference documents describe the rules as they stand; history goes in each model's `CHANGELOG.md`. `tools/check_docs.py` in the full package compares the headline figures in the documents with the model outputs.
