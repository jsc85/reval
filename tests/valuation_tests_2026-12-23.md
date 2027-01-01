# How the reval values property without a sale: tests, Dec 23, 2026

All tests rerun on the model as of December 23, 2026 (11,179 sales, 55 Hudson St valued as finished, bill changes showing the revaluation alone). The test copy reproduced the current results exactly before any test was run. Scripts: `maynard/reval/tests/` (`run_tests.sh`, about 30 minutes).

## 1. Accuracy on sales the model didn't see

| Group | Sales | Median | COD | PRD | PRB | Within 10% of price |
|---|---|---|---|---|---|---|
| Houses (1–4 family) | 4,584 | 1.00 | 18.6 | 1.030 | −0.020 | 36% |
| Condo units, from neighbors only | 5,725 | 1.01 | 13.9 | 1.029 | −0.016 | 44% |
| Condo units, with own complex's sales | 5,725 | 1.00 | 11.4 | 1.018 | −0.013 | 54% |
| Apartment buildings (5+ homes) | 228 | 1.01 | 24.5 | 1.071 | −0.030 | 29% |
| Commercial, small | 319 | 1.00 | 25.4 | 1.063 | −0.036 | 25% |
| Commercial, mid-size | 101 | 1.06 | 35.7 | 1.307 | −0.176 | 21% |
| Large apartment buildings (leave-one-out) | 14 | 1.00 | 20.4 | 1.065 | −0.029 | 36% |
| Large commercial (leave-one-out) | 13 | 0.99 | 42.7 | 1.220 | +0.041 | 15% |
| Vacant land | 64 | 1.11 | 69.4 | 1.049 | +0.376 | 8% |
| Large vacant land (leave-one-out) | 21 | 1.02 | 45.7 | 1.313 | +0.002 | 29% |

- Houses and condos meet the IAAO standards (20 for older stock, 15 for condos). By ward, COD runs from 13.2 to 18.0. By value fifth, medians run from 0.99 to 1.03.

## 2. Settings (full reruns)

| Variant | Houses | Condos |
|---|---|---|
| Published | +13.7% | −16.3% |
| 10 / 60 comparables | +14.0% / +14.0% | −16.0% / −16.2% |
| Radius ×0.5 / ×2 | +13.7% / +13.8% | −16.3% / −16.3% |
| Own-sale weight 0.25 / 0.75 | +13.9% / +13.5% | −16.3% / −16.4% |
| Condo complex weight c = 1 | +13.7% | −16.2% |
| Minimum comparables 4 / 15 | +13.7% / +13.7% | −16.3% / −16.3% |
| No value tiers | +13.7% | −16.3% |

## 3. Moving sales to January 2026

| Time adjustment | Houses | Condos |
|---|---|---|
| Zillow + correction by ZIP (published) | +13.7% | −16.3% |
| Zillow + citywide correction | +14.3% | −17.1% |
| Own index + correction by ZIP | +13.0% | −16.6% |
| Smoothed index + correction by ZIP | +13.6% | −16.1% |
| Own index, no correction | +12.1% | −18.8% |
| Smoothed index, no correction | +12.8% | −18.4% |
| Zillow, no correction | +8.1% | −17.1% |
| None | +3.4% | −18.6% |

## 4. The thin groups: 27 sales behind 39% of value

Resampled 2,000 times. Median ratio: large apartments 0.680, large commercial 0.658.

| Area | Published | 90% range |
|---|---|---|
| Houses | +13.7% | +9.3% to +16.5% |
| Condo buildings | −16.3% | −19.6% to −14.3% |
| Apartment buildings | −0.4% | −5.0% to +5.9% |
| Commercial and industrial | −0.6% | −6.1% to +5.4% |

Setting the large-commercial ratio to 0.60 or 0.90: houses +12.2% or +18.3%.

Pooled ratio-versus-size line: no better for large commercial (typical error 14.4% against 12.5% for the median; 6% low on average). For large apartments the two are about equal (12.9% against 13.3%; 8% low). Used for both groups, houses would be +16.1%.

## 5. Alternatives

| | Current | Alternative | Houses' bill change |
|---|---|---|---|
| Gaussian process, location only | Houses COD 18.6, condos 13.9 | 18.3, 13.7 | +14.0% |
| Gaussian process, with assessment | Houses PRB −0.020 | −0.098 (fails) | – |
| Size-adjusted, apartments (13 sales of 25–99 homes) | COD 24.5, PRB −0.030 | 24.8, +0.021 | +12.9% |
| Size-adjusted, small commercial | COD 25.4, PRB −0.036 | 25.7, −0.045 | – |
| Size-adjusted, mid-size commercial (90 sales with a known size) | COD 35.7, PRB −0.176 | 33.5, −0.025 | +11.8% |
| Income check, all scenarios | – | multiples 10–13 | +7.5% to +12.9% |

## 6. Vacant land with planning or zoning cases

16 lots with a case have a median ratio of 0.43; 48 without have 0.32. The 90% range of the difference is −0.12 to +0.53, so there is no clear difference.
