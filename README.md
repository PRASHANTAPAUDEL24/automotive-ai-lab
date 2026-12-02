# Automotive AI Lab

[![CI](https://github.com/PRASHANTAPAUDEL24/automotive-ai-lab/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/PRASHANTAPAUDEL24/automotive-ai-lab/actions/workflows/ci.yml)

Portfolio project building the data and analytics foundation for AI-powered
automotive dealer operations using a fully synthetic dataset for the fictional
brand **Vertex Motors**.

No real company data is used.

## Business Problem

Regional managers need to quickly identify underperforming dealers,
sales gaps, aging inventory, and potential stock risks.

This project starts with dealer analytics and progressively adds databases,
APIs, LLMs, RAG, agents, and cloud deployment.

## Dataset

Synthetic automotive data for 40 dealers across 24 months.

The dataset includes:

- Dealer information
- Vehicle models
- Monthly sales
- Dealer targets
- Monthly leads and test drives
- Inventory snapshot

## Progress

> “Day” labels represent project milestones rather than consecutive calendar days.

- [x] Day 1: September dealer performance vs. target using pandas
- [x] Day 2: Same analysis using plain Python and the `csv` module, with data-integrity checks
- [x] Day 3: Inventory aging, months of supply, and inventory-risk flags
- [x] Day 4: Combined dealer scorecard with sales and inventory risk flags
- [x] Day 5: PostgreSQL schema, CSV data load, and September dealer performance queries
- [x] Day 6: Inventory aging, months of supply, and inventory-risk analysis in PostgreSQL
- [x] Day 7: Combined dealer scorecard in PostgreSQL
- [x] Day 8: Read the PostgreSQL scorecard into pandas with SQLAlchemy and validate counts
- [x] Day 9: Reusable, parameterized scorecard queries in Python
- [x] Day 10: FastAPI health and dealer endpoints with safe filtering and automated tests
- [x] Day 11: Pytest coverage for database queries and FastAPI endpoints
- [x] Day 12: Single-dealer API endpoint with 404/422 handling and NaN-safe records
- [x] Day 13: Pydantic `Dealer` response model with nullable-field handling, response validation, and OpenAPI documentation
- [x] Day 14: Region summary endpoint (`GET /regions/summary`) with SQL, database function, response model, and tests
- [x] Day 15: Ranked at-risk dealers endpoint (`GET /dealers/at-risk`) with SQL ranking, `RankedDealer` response model, optional `limit`, and tests
- [x] Day 16: Pinned dependencies, separate dev requirements, and a clean-clone install test
- [x] Day 17: Monthly dealer performance SQL view across 24 months, with September compatibility preserved
- [x] Day 18: Month-aware Python query and FastAPI endpoint (`GET /performance?month=YYYY-MM`) with validation, response model, and tests
- [x] Day 19: Dealer monthly performance history (`GET /dealers/{dealer_id}/performance`) with query, dedicated 404 handling, response validation, and tests
- [x] Day 20: Optional inclusive `start` and `end` month filters for `GET /dealers/{dealer_id}/performance`, with empty-window handling, validation, and tests
- [x] Day 21: GitHub Actions CI that rebuilds PostgreSQL from the repository's SQL scripts and tracked CSV files on a fresh runner, then runs Black, Ruff and the full test suite on every push and pull request
- [x] Day 22: Regional monthly performance history (`GET /regions/{region}/performance`) with weighted achievement, inclusive month ranges, dedicated 404 handling, response validation, and tests
- [x] Day 23: Single-source strict ASCII `YYYY-MM` month validation in `src/db.py`, reused across the original five FastAPI month parameters, with contract tests that prevent regex drift or duplicated literals
- [x] Day 24: Network-wide monthly performance trend (`GET /performance/trend`) with weighted achievement, inclusive month ranges, nullable target handling, response validation, and tests
- [x] Day 25: Month-aware dealer performance ranking (`GET /performance/ranking`) with deterministic raw-achievement ranking, bounded limits, non-null ranked responses, mutation testing, and CI
- [x] Day 26: Cross-region monthly performance snapshot (`GET /performance/regions?month=YYYY-MM`) with weighted achievement, missing/zero-target handling, shared response-model reuse, mutation testing, and CI
- [x] Day 27: Shared monthly performance rollup using PostgreSQL `GROUPING SETS`, with regional/network grain contracts, exact before/after regression comparison, planner-statistics protection, mutation testing, and CI
- [x] Day 28: Fix legacy `/dealers/at-risk` large-limit overflow with a PostgreSQL `bigint` cast, FastAPI upper-bound validation, regression tests, mutation checks, and CI
- [x] Day 29: Monthly vehicle-model performance (`GET /performance/models?month=YYYY-MM`) with catalog attributes, network sales share, unit-weighted average sale price, null/zero handling, mutation testing, and CI
- [x] Day 30: Regional lead funnel analytics (`GET /performance/funnel?month=YYYY-MM`) with ratio-of-sums conversion rates, regional completeness rules, null/zero handling, mutation testing, and CI
- [x] Day 31: Dealer-level funnel drill-down (`GET /dealers/{dealer_id}/funnel?start=&end=`) with a canonical `dealer_monthly_funnel` view, inclusive history bounds, null/zero semantics, required-but-nullable response fields, mutation testing, and CI
- [x] Day 32: Network-wide lead funnel trend (`GET /performance/funnel/trend?start=&end=`) with optional inclusive bounds, ratio-of-network-sums conversion rates, established lead/sales completeness semantics, required-but-nullable metrics, mutation testing, and CI
- [x] Day 33: Dealer funnel ranking (`GET /performance/funnel/ranking?month=YYYY-MM`) with raw lead-to-sale conversion, deterministic ties, inclusive minimum-leads filtering, bounded limits, response validation, mutation testing, and CI
- [x] Day 34: Dealer funnel opportunities (`GET /performance/funnel/opportunities?month=YYYY-MM`) with complete regional benchmarks, estimated additional units, deterministic ranking, mutation testing, and CI
- [x] Day 35: Dealer funnel movement (`GET /performance/funnel/movement?month=YYYY-MM`) with adjacent-month comparison, signed percentage-point ranking, two-month eligibility, deterministic precision, mutation testing, and CI
- [x] Day 36: Dealer funnel scorecard (`GET /dealers/{dealer_id}/funnel/scorecard?month=YYYY-MM`) with one flat 22-field record composed from the funnel history, regional benchmark, ranking, opportunity and movement reads, dealer-first 404 precedence, a dedicated consistency error mapped to 500, mutation testing, and CI
- [x] Day 37: Dealer action plan — pure rule engine, validated database composition and nested API response (`GET /dealers/{dealer_id}/funnel/actions?month=YYYY-MM`), targeted mutation testing and CI
- [ ] Day 38: Design and contract first; scope to be decided
- [x] Week 3: FastAPI
- [ ] Week 4: Automotive Dealer Analytics API
- [ ] Later: LLM APIs, RAG, agents, Docker, Azure

## Project Structure

- `scripts/generate_dealer_data.py` generates the synthetic dataset
- `data/` contains generated CSV files and the dealer scorecard output
- `src/` contains the analysis scripts, pure action engine (`actions.py`), reusable database module (`db.py`), Pydantic response models (`models.py`), and FastAPI app (`api.py`)
- `sql/` contains the PostgreSQL schema, loader, views, and SQL analysis queries
- `tests/` contains pytest coverage for the database/query layer and FastAPI endpoints
- `pytest.ini` configures pytest discovery and adds `src/` to the Python import path
- `requirements.txt` pins the runtime dependencies; `requirements-dev.txt` adds the test and lint tools

## How to Run

This project was developed and tested with Python 3.12.7. Create and activate a virtual environment, then install the development dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

`requirements.txt` contains pinned runtime dependencies. `requirements-dev.txt` includes the runtime file and adds pytest, httpx2, Black, and Ruff for testing and development. To run only the analyses and the API, install `requirements.txt` instead.

If another Python environment (for example Conda) is also active, run tools through `python -m` (for example `python -m pytest`) so the virtual environment's copy is used.

Generate the synthetic dataset:

```bash
python scripts/generate_dealer_data.py --out data
```

Run the analyses:

```bash
python src/day1_dealer_performance.py
python src/day2_python_basics.py
python src/day2_dealer_totals.py
python src/day3_inventory_aging.py
python src/day4_dealer_scorecard.py
```

Day 4 generates:

```text
data/dealer_scorecard.csv
```

## PostgreSQL

Run the schema first, then the loader, in that order.

> Re-running `sql/01_schema.sql` resets the database because it drops and recreates the tables.

```bash
psql automotive_ai_lab -f sql/01_schema.sql
psql automotive_ai_lab -f sql/02_load.sql
psql automotive_ai_lab -f sql/03_views.sql
psql -P pager=off automotive_ai_lab -f sql/day5_dealer_performance.sql
psql -P pager=off automotive_ai_lab -f sql/day5_dealer_status_cte.sql
psql -P pager=off automotive_ai_lab -f sql/day6_inventory_aging.sql
psql -P pager=off automotive_ai_lab -f sql/day7_dealer_scorecard.sql
```

`sql/03_views.sql` now creates `dealer_monthly_performance`, with one row per dealer and month for sales and target performance, plus `monthly_performance_rollup`, which uses `GROUPING SETS` to produce both regional `(region, month)` rows and whole-network `(month)` rows from one weighted-aggregation definition. The rollup contains 120 regional rows plus 24 network rows; `region IS NULL` identifies the network grain because `dealers.region` is `NOT NULL`. `sql/02_load.sql` now finishes with `ANALYZE;` so fresh databases have planner statistics before these queries run. The existing `dealer_performance` view remains a September 2026 compatibility view so the downstream inventory and scorecard logic is unchanged.

Export the SQL flags and compare them with the Day 4 pandas scorecard. Run `src/day4_dealer_scorecard.py` first so `data/dealer_scorecard.csv` exists.

```bash
psql automotive_ai_lab -c "\copy (SELECT dealer_id, sales_risk, inventory_risk, combined_risk, early_overstock_watch FROM dealer_scorecard ORDER BY dealer_id) TO 'data/dealer_scorecard_sql.csv' CSV HEADER"
python src/day7_compare_scorecards.py
```

## Python and PostgreSQL

Set the PostgreSQL connection string in the environment before running Python code that connects to PostgreSQL:

```bash
export DATABASE_URL="postgresql+psycopg://<user>@localhost:5432/automotive_ai_lab"
python src/day8_read_scorecard.py
```

## API

With the virtual environment active, set the database connection:

```bash
export DATABASE_URL="postgresql+psycopg://<user>@localhost:5432/automotive_ai_lab"
```

The `export` only lasts for the current terminal window, so run it again in each new terminal.

The PostgreSQL database must be built first (see the PostgreSQL section above).

Start the API (press Ctrl+C to stop it):

```bash
uvicorn api:app --reload --app-dir src
```

Interactive documentation is available at http://127.0.0.1:8000/docs.

| Endpoint | Description |
|---|---|
| `GET /health` | Confirms the API is running |
| `GET /dealers` | Returns the dealer scorecard. Optional filters: `region` (for example `West`) and `risk` (`sales_risk`, `inventory_risk`, `combined_risk` or `early_overstock_watch`) |
| `GET /dealers/{dealer_id}` | Returns one dealer scorecard. An unknown dealer id returns HTTP 404. A non-numeric id returns HTTP 422. |
| `GET /regions/summary` | Returns one row per region, ordered by region: dealer count and the number of sales-risk, inventory-risk, combined-risk and early-overstock-watch dealers |
| `GET /regions/{region}/performance` | Returns one region's monthly sales and target history, oldest first. Optional `start` and `end` parameters use strict `YYYY-MM` format and are inclusive. Unknown regions return 404; malformed or reversed bounds return 422. A valid region with no rows in the requested window returns `200 []`. |
| `GET /performance/trend` | Returns network-wide monthly sales and target history, oldest first. Optional `start` and `end` parameters use strict `YYYY-MM` format and are inclusive. Achievement is weighted from total units divided by total target. Malformed or reversed bounds return 422, and a valid window with no rows returns `200 []`; the network has no not-found state. |
| `GET /performance/ranking` | Ranks dealers for one required `month=YYYY-MM` by raw, unrounded achievement percentage. Dealers with missing or zero targets are excluded before ranking; ties are broken by `dealer_id`, ranks are contiguous, and optional `limit` is bounded from 1 through `2**63 - 1` while preserving global ranks. A malformed month or invalid limit returns 422, a well-formed month with no data returns 404, and an existing month with no rankable dealers returns `200 []`. |
| `GET /performance/regions` | Compares all five regions for one required `month=YYYY-MM`, ordered by region. Achievement is weighted from regional total units divided by regional total target. A missing dealer target keeps the region in the response with null target and achievement; a zero regional target remains `0` with null achievement. Malformed months return 422 and well-formed months with no data return 404. |
| `GET /performance/models` | Returns one row per vehicle model with sales rows for one required `month=YYYY-MM`, ordered by units sold descending with model as the deterministic tie-break. Includes segment, MSRP, total units sold, share of network units, and unit-weighted average sale price using only priced units. Models with no sales rows for the month are omitted; models with rows but zero total units remain present. Network-zero share and zero priced-unit average are null where undefined. Malformed months return 422 and well-formed months with no sales data return 404. |
| `GET /performance/funnel` | Returns one row per dealer region for one required `month=YYYY-MM` with leads, test drives, units sold and three ratio-of-sums funnel rates. Incomplete regional lead or sales data remains represented through required-but-nullable fields. Malformed months return 422 and a well-formed month with no lead data returns 404. |
| `GET /dealers/{dealer_id}/funnel` | Returns oldest-first monthly lead-funnel history for one dealer with optional inclusive `start` and `end` bounds. Missing lead or sales data remains represented as null, real zeros remain zero, unknown dealers return 404, and malformed or reversed month ranges return 422. |
| `GET /performance/funnel/trend` | Returns the network-wide monthly lead-funnel trend, oldest first, with optional inclusive `start` and `end` bounds. Missing lead data nulls leads, test drives and all three rates; missing sales data nulls units sold and the two sale rates. Valid empty windows return `200 []`; malformed or reversed bounds return 422. |
| `GET /performance/funnel/ranking` | Ranks eligible dealers for one required `month=YYYY-MM` by raw lead-to-sale conversion descending, then `dealer_id` ascending. Undefined rates and dealers below `min_leads` are excluded before ranking. Optional `min_leads` defaults to 0 and accepts 0 through `2**63 - 1`; optional `limit` accepts 1 through `2**63 - 1` and applies after ranking. An existing month with no eligible dealers returns `200 []`; a well-formed month with no lead data returns 404; invalid parameters return 422. |
| `GET /performance/funnel/opportunities` | Ranks dealers strictly below their complete regional lead-to-sale benchmark for a required `month=YYYY-MM`, by estimated additional units descending then dealer ID ascending. Inclusive `min_leads` (default 0) filters before ranking; optional `limit` trims afterward. Both filters are bounded by signed PostgreSQL `bigint` maximum; `limit` must be positive. Invalid parameters return 422, absent lead months return 404, and existing months without eligible dealers return `200 []`. |
| `GET /performance/funnel/movement` | Compares lead-to-sale conversion with the immediately preceding calendar month for a required `month=YYYY-MM`. Both months must have lead rows; eligible dealers need positive leads and aggregated sales in both months. Inclusive `min_leads` (default 0) applies to both months before ranking by signed percentage-point change ascending, then dealer ID ascending. Optional `limit` trims after ranking; both bounds use signed PostgreSQL `bigint` maximum. Invalid parameters return 422; absent reporting or prior months return 404; existing months without comparable dealers return `200 []`. |
| `GET /dealers/{dealer_id}/funnel/scorecard` | Returns one flat 22-field scorecard for one dealer and one required `month=YYYY-MM`: funnel counts and rates, network conversion rank, regional benchmark gap, estimated opportunity units and rank, and month-over-month movement with its rank. Six fields are never null; sixteen are required but nullable. A malformed month or non-integer dealer id returns 422 before the database; an unknown dealer returns 404 (checked before the month); a month with no lead rows returns 404; an internal consistency failure returns 500 without exposing details. |
| `GET /dealers/{dealer_id}/funnel/actions` | Returns one nested `DealerActionPlan` for required `month=YYYY-MM`, with two stage assessments and up to five ordered investigation actions (schema bound; current rules produce at most three). No limit or minimum-leads filter. Invalid input returns 422; unknown dealer or absent lead month returns 404 (dealer first); consistency and unexpected errors return 500 without internal details. Missing prior month is valid. |
| `GET /dealers/at-risk` | Returns the 20 sales-risk or inventory-risk dealers, ranked from most to least urgent. Optional `limit` accepts values from 1 through `2**63 - 1` and keeps the global ranks; zero, non-integers, or values above the PostgreSQL `bigint` maximum return 422 |
| `GET /performance` | Returns dealer sales and target performance for the required `month` (`YYYY-MM`), for any month from 2024-10 to 2026-09. A malformed month returns 422, a well-formed month with no data returns 404, and target and achievement stay nullable. |
| `GET /dealers/{dealer_id}/performance` | Returns one dealer's monthly sales and target history, oldest first. Optional `start` and `end` parameters use `YYYY-MM` and are inclusive. With no bounds, all 24 months are returned. An unknown dealer returns 404; malformed bounds, `start > end`, or a non-integer dealer id return 422. A valid dealer with no rows in the requested window returns `200 []`. |

Example:

```bash
curl "http://127.0.0.1:8000/dealers?region=West&risk=early_overstock_watch"
```

An unsupported `risk` value returns HTTP 400. An unknown `region` returns an empty list.

### Response model

`GET /dealers` and `GET /dealers/{dealer_id}` return records validated by the `Dealer` model in `src/models.py`. All 17 fields are always present. Five can be `null`:

| Field | Null when |
|---|---|
| `target_units` | The dealer has no target row for the month |
| `achievement_pct` | The target is missing or zero |
| `avg_days_available` | The dealer has no available units |
| `aged_pct` | The dealer has no available units |
| `months_of_supply` | The dealer has stock but no sales that month |

If the data layer ever returns a value that does not match the model, the API returns HTTP 500 instead of sending malformed data. The schema is shown in the interactive docs at `/docs`.

`GET /regions/summary` returns `RegionSummary` records. All six fields are required and non-nullable. For example, the Northeast row has 8 dealers, 3 sales-risk, 2 inventory-risk, 1 combined-risk and 0 early-overstock-watch dealers.

`GET /dealers/at-risk` returns `RankedDealer` records: every `Dealer` field plus `rank` (1 is the most urgent dealer) and `risk_tier` (1 = combined risk, 2 = early overstock watch, 3 = sales risk only, 4 = inventory risk only). Dealers are ordered by risk tier, then months of supply (highest first, NULL first), then dealer ID as the tie-breaker. The optional `limit` applies after ranking, so `limit=5` returns ranks 1 to 5.

`GET /performance?month=YYYY-MM` returns `MonthlyPerformance` records with six fields: `dealer_id`, `dealer_name`, `month`, `units_sold`, `target_units` and `achievement_pct`. The month is required and must match `YYYY-MM`. Malformed values return 422, while a well-formed month with no data returns 404. `target_units` is null when the dealer has no target row for the month; `achievement_pct` is null when the target is missing or zero (a zero target is returned as `0`). The response is ordered by `dealer_id`.

`GET /dealers/{dealer_id}/performance` returns the same `MonthlyPerformance` records for one dealer, ordered oldest first, with the same nullable `target_units` and `achievement_pct`. Optional `start` and `end` query parameters use strict `YYYY-MM` format and are inclusive. With neither bound, all 24 months are returned; `start` alone runs through the latest month, `end` alone begins at the earliest month, and equal bounds return one month. A valid dealer with no rows in the requested window returns `200 []`. An unknown dealer returns 404 (for example `Dealer 999 not found`), while malformed bounds, `start > end`, and a non-integer dealer id return 422.

`GET /regions/{region}/performance` returns `RegionMonthlyPerformance` records with six fields: `region`, `month`, `dealer_count`, `units_sold`, `target_units` and `achievement_pct`. Regional achievement is weighted as total units sold divided by total target, not as the average of dealer percentages. `target_units` and `achievement_pct` are null when any contributing dealer is missing a target; a zero regional target keeps `target_units` as `0` and makes `achievement_pct` null. Region names are exact and case-sensitive, and an unknown region returns 404 (for example `Region Atlantis not found`). This differs from `GET /dealers?region=`, which returns an empty list for an unknown region. With no bounds, all 24 months are returned; `start` and `end` are inclusive when supplied. A valid region with no rows in the requested window returns `200 []`, while malformed or reversed bounds return 422.

`GET /performance/trend` returns `NetworkMonthlyPerformance` records with five fields: `month`, `dealer_count`, `units_sold`, `target_units` and `achievement_pct`. Network achievement is weighted as total units sold divided by total target, not as the average of dealer percentages. `target_units` and `achievement_pct` are null when any contributing dealer is missing a target; a zero network target keeps `target_units` as `0` and makes `achievement_pct` null. With no bounds, all 24 months are returned; `start` and `end` use the shared strict ASCII `YYYY-MM` rule and are inclusive when supplied. A valid window with no rows returns `200 []`; there is no network not-found state. Malformed or reversed bounds return 422.

`GET /performance/ranking` returns `RankedMonthlyPerformance` records with seven required, non-null fields: `dealer_id`, `dealer_name`, `month`, `units_sold`, `target_units`, `achievement_pct` and `rank`. Ranking is computed from raw, unrounded achievement percentage with `dealer_id` as the deterministic tie-break. Dealers whose achievement is undefined because the target is missing or zero are excluded before `ROW_NUMBER()` is assigned, so returned ranks are contiguous. The optional `limit` is applied after ranking and therefore preserves global ranks. The endpoint reuses the shared strict ASCII `YYYY-MM` query pattern and caps `limit` at PostgreSQL bigint maximum.

`GET /performance/regions?month=YYYY-MM` returns five `RegionMonthlyPerformance` records for one required month, ordered by region. Regional achievement is weighted as total units sold divided by total target, not as the average of dealer percentages. If any dealer in a region is missing a target, that region remains in the response with `target_units` and `achievement_pct` null; a zero regional target remains `0` with null achievement. The endpoint reuses the existing regional response model and shared strict ASCII `YYYY-MM` query pattern. A malformed month returns 422, while a well-formed month with no data returns 404.

`GET /performance/funnel?month=YYYY-MM` returns five `RegionalFunnel` records, ordered by region, with leads, test drives, units sold and three raw ratio-of-sums conversion rates. All six metrics are required but nullable. Missing lead data nulls the lead metrics and rates while complete sales totals remain available; missing sales data nulls `units_sold` and the two sale rates while complete lead metrics remain available. Zero denominators produce null only where a rate is undefined. The route reuses the shared strict ASCII month pattern; malformed months return 422 and a well-formed month with no `leads_monthly` rows returns 404.

`GET /performance/funnel/trend` returns `NetworkMonthlyFunnel` records, oldest month first, with seven fields: `month`, `leads`, `test_drives`, `units_sold` and three raw ratio-of-sums rates. The six metrics are required but nullable. The month spine is defined by `leads_monthly`, so a month with sales rows but no lead rows is absent rather than zero-filled. Completeness is by row existence: if any dealer lacks a lead row for a month, network leads, test drives and all three rates are null; if any dealer lacks an aggregated sales dealer-month, network units sold and the two sale rates are null. With no bounds all 24 months are returned; `start` and `end` use the shared strict ASCII `YYYY-MM` rule and are inclusive when supplied. A valid window with no rows returns `200 []`; there is no network not-found state. Malformed or reversed bounds return 422.

`GET /performance/funnel/ranking` returns `RankedDealerFunnel` records with eleven required fields: `dealer_id`, `dealer_name`, `region`, `month`, `leads`, `test_drives`, `units_sold`, `test_drive_rate_pct`, `drive_to_sale_pct`, `lead_to_sale_pct` and `rank`. Only `drive_to_sale_pct` is nullable. Dealers with missing lead or sales dealer-month rows or zero leads are excluded; positive leads with zero sales units remain eligible at 0% conversion, and zero test drives do not exclude a dealer with a defined lead-to-sale rate. The query reuses `dealer_monthly_funnel`, ranks by the unrounded rate with ascending dealer ID as the tie-break, and assigns contiguous ranks after the inclusive minimum-leads filter and before applying the limit. The API delegates to the database query and shared `to_records()` serializer without recalculating rates or ranks.

Example:

```bash
curl "http://127.0.0.1:8000/performance/funnel/ranking?month=2026-09&limit=10&min_leads=50"
```

### Dealer funnel opportunities

`GET /performance/funnel/opportunities` returns `RankedDealerOpportunity` records. All eleven fields are required and non-null. The regional benchmark is `100 * regional units / regional leads`, including the evaluated dealer and independent of candidate filters. The conversion gap is regional minus dealer conversion in percentage points; estimated opportunity units are `dealer leads * regional units / regional leads - dealer units`. Only strictly positive opportunities qualify. Missing lead or aggregated sales rows exclude the whole region; regional total leads must be positive. The database ranks by opportunity descending and dealer ID ascending, after `min_leads` and before `limit`. The API preserves database order and ranks.

```bash
curl "http://127.0.0.1:8000/performance/funnel/opportunities?month=2026-09&limit=5&min_leads=50"
```

Illustrative response (constructed values, not an observed September result):

```json
[
  {
    "dealer_id": 101,
    "dealer_name": "Example Dealer",
    "region": "West",
    "month": "2026-09",
    "leads": 100,
    "units_sold": 30,
    "dealer_lead_to_sale_pct": 30.0,
    "regional_lead_to_sale_pct": 50.0,
    "conversion_gap_pp": 20.0,
    "estimated_opportunity_units": 20.0,
    "rank": 1
  }
]
```

### Dealer funnel movement

`GET /performance/funnel/movement` returns `RankedDealerMovement` records with thirteen required non-null fields: `dealer_id`, `dealer_name`, `region`, `month`, `prior_month`, `leads`, `prior_leads`, `units_sold`, `prior_units_sold`, `conversion_pct`, `prior_conversion_pct`, `conversion_change_pp` and `rank`. The database compares the exact preceding calendar month, not the previous available observation. Positive leads and an aggregated sales row are required in both months; zero sales are valid, and test drives do not determine eligibility. The inclusive minimum-leads threshold applies to both months before ranking; `limit` applies afterward. Both negative and nonnegative changes remain eligible. Rank 1 represents the largest deterioration (or the smallest improvement if all changes are positive). The API preserves authoritative database order and delegates to `to_records()` without rounding or recomputing movement. The first data month, 2024-10, returns 404 with `Month 2024-09 not found`; 23 comparison months run from November 2024 through September 2026.

```bash
curl "http://127.0.0.1:8000/performance/funnel/movement?month=2026-09&limit=5&min_leads=50"
```

### Dealer funnel scorecard

`GET /dealers/{dealer_id}/funnel/scorecard?month=YYYY-MM` returns one `DealerFunnelScorecard` object (not a list) with 22 required fields, in this order: `dealer_id`, `dealer_name`, `region`, `month`, `leads`, `test_drives`, `units_sold`, `test_drive_rate_pct`, `drive_to_sale_pct`, `lead_to_sale_pct`, `conversion_rank`, `ranked_dealers`, `regional_lead_to_sale_pct`, `lead_to_sale_gap_pp`, `estimated_opportunity_units`, `opportunity_rank`, `opportunity_dealers`, `prior_month`, `prior_lead_to_sale_pct`, `lead_to_sale_change_pp`, `movement_rank` and `movement_dealers`. Six fields are never null (`dealer_id`, `dealer_name`, `region`, `month`, `ranked_dealers`, `opportunity_dealers`); the other sixteen are always present and null where the underlying value is undefined.

The database function `get_dealer_funnel_scorecard` composes existing reads instead of recomputing them: the dealer funnel history for the month and the preceding calendar month, the regional snapshot, and the ranking, opportunity and movement queries. Checks run in a fixed order: month format (422), dealer existence from `dealers` (404), then month existence from `leads_monthly` (404). Population counts (`ranked_dealers`, `opportunity_dealers`, `movement_dealers`) are network-wide with `min_leads=0`, including for dealers that are not themselves ranked. There are no client-selectable minimum-leads or limit filters. `movement_dealers` is null when the prior month has no lead rows and 0 when nobody is comparable. A qualifying dealer keeps the opportunity gap, units and rank exactly; a non-qualifying dealer has null units and rank and a gap clamped to `min(0.0, regional - dealer)` when both rates exist. The first month in the data has no prior-month lead rows, so its prior and movement fields are null.

A not-found error raised by a composed read after the existence checks, a duplicate component row or a missing required component raises `ScorecardConsistencyError`, which propagates as HTTP 500 rather than 404. The route returns exactly one serialized record; an empty or multi-row result is also a 500.

```bash
curl "http://127.0.0.1:8000/dealers/101/funnel/scorecard?month=2026-09"
```

### Dealer action plan

`GET /dealers/{dealer_id}/funnel/actions?month=YYYY-MM` turns the composed
funnel scorecard into a deterministic set of managerial investigations.
It is rule-based decision support, not an LLM, a causal diagnosis or a
forecast. The pure `build_action_plan(ActionInputs(...))` engine in
`src/actions.py` uses frozen inputs and results, an immutable action catalog
and exact `Fraction` arithmetic. It has no database or framework dependencies.
`get_dealer_funnel_actions(dealer_id, month)` in `src/db.py` composes the
scorecard and regional snapshot, validates consistency and calls the engine
once. Authoritative displayed rates, opportunity units and prior-month change
are passed through rather than recomputed. The API calls this function once
and returns its JSON-native dictionary, without `to_records()` or duplicated
business rules.

```bash
curl "http://127.0.0.1:8000/dealers/101/funnel/actions?month=2026-09"
```

The response is one object, not a list. All fields are required even when
nullable; there are no response-model defaults or cross-field validators.

| Model | Required fields (nullable fields included) |
|---|---|
| `DealerActionPlan` (13; 6 nullable) | `dealer_id`, `dealer_name`, `region`, `month`, `conversion_status`, `lead_to_sale_pct`, `regional_lead_to_sale_pct`, `estimated_opportunity_units`, `prior_lead_to_sale_pct`, `lead_to_sale_change_pp`, `stage_diagnosis`, `stages`, `actions` |
| `StageAssessmentItem` (6; 4 nullable) | `stage`, `dealer_rate_pct`, `regional_rate_pct`, `relative_rate`, `assessment`, `reason` |
| `DealerAction` (13; 6 nullable) | `sequence`, `code`, `category`, `stage`, `title`, `investigation_prompt`, `dealer_value`, `comparison_value`, `comparison_basis`, `missing_fields`, `scenario_units`, `scenario_status`, `scenario_reason` |

Exactly two stage assessments are returned in funnel order (`test_drive`,
`sale`), and at most five actions (schema bound; current rules produce at
most three), with consecutive sequences starting at 1.
The overall conversion status is `conversion_undefined` if the dealer rate
is undefined, `benchmark_unavailable` if only the regional benchmark is
undefined, otherwise `below_benchmark` or `at_or_above_benchmark`.
Stages are assessed independently: `below_benchmark`,
`at_or_above_benchmark` or `not_assessable`. Relative rate is the dealer
stage rate divided by the regional stage rate (not a percentage-point gap).
A defined zero regional rate is at-or-above benchmark with null relative
rate. Missing or zero denominators are not treated as zero conversion.
`stage_diagnosis` identifies the below-benchmark stage with the lowest
relative rate, `both` for an exact tie, or null when neither stage is below.
A stage can be below its benchmark even when overall conversion is not.

| Action code | Trigger |
|---|---|
| `DATA_REPORTING_CHECK` | Dealer lead or sales records missing |
| `LEAD_ACTIVITY_CHECK` | Dealer leads are zero |
| `TEST_DRIVE_CONVERSION_REVIEW` | Lead-to-test-drive stage below benchmark |
| `SALE_CONVERSION_REVIEW` | Test-drive-to-sale stage below benchmark |
| `CONVERSION_DECLINE_REVIEW` | Authoritative adjacent-month conversion change is negative |

Reporting checks precede lead-activity checks, then stage reviews ordered
by worst relative shortfall (funnel order breaks ties), then the decline
review. An empty action list is valid. Missing inputs and undefined scenarios
have explicit reason codes; missing fields are reported in funnel order.
The month-format/dealer-existence/reporting-month precedence is inherited from the scorecard;
invalid parameters return 422, unknown dealer or absent lead month 404,
and consistency failures (including `ActionPlanConsistencyError`) return
plain HTTP 500. Missing prior month does not prevent a plan. The two stage assessments
are always present; missing data is not interpreted as poor performance.

#### Worked example (constructed counts, not observed data)

| Metric | Dealer | Region |
|---|---:|---:|
| Leads | 100 | 1000 |
| Test drives | 20 | 300 |
| Units sold | 4 | 150 |
| Lead-to-test-drive | 20% | 30% |
| Test-drive-to-sale | 20% | 50% |
| Lead-to-sale | 4% | 15% |

Relative rates are 2/3 and 2/5, so the sale stage is diagnosed as the
larger relative shortfall. Review sale conversion first, then test-drive
conversion. If the prior-month change is negative, append a decline review.
The overall benchmark opportunity is `100 * 0.15 - 4 = 11` units. The
single-stage test-drive scenario holds the dealer's close rate fixed:
`100 * 0.30 * 0.20 - 4 = 2` units. The sale scenario holds test drives fixed:
`20 * 0.50 - 4 = 6` units. These are separate what-if estimates; they must
not be summed as a decomposition of the overall opportunity (the joint
scenario has an interaction of 3 units). Scenario status is `estimated`,
`undefined` or `not_applicable`; zero test drives or missing sales can
make the test-drive scenario undefined. Non-stage actions have no scenario.
All ratios are same-month operational measures, not cohort probabilities,
and can exceed 100%. The actions identify questions to investigate, not
proven causes or promised additional sales.

## Testing

The pytest suite covers the reusable PostgreSQL query layer, FastAPI endpoints, response models, shared validation contracts and regression behavior. Day 30 added 44 regional-funnel database tests and 21 API/model tests covering 24-month oracle parity, aggregation grain, regional completeness, ratio-of-sums rates, JSON types, OpenAPI contracts, month validation, null handling, response coercion and existing-route regressions. Day 29 added 19 database tests for monthly vehicle-model aggregation and 17 API/model tests covering database parity, JSON types, OpenAPI contracts, month validation, null handling, response validation, NaN-to-null serialization and transactional zero-unit behavior. Day 30 database mutation testing killed all 29 implemented non-equivalent mutants and API/model mutation testing killed all 17 mutants with no survivors. For Day 29, database mutation testing killed all 10 non-equivalent mutants with one equivalent survivor; API/model mutation testing killed all 13 non-equivalent mutants with one equivalent raw `to_dict("records")` survivor because Pydantic normalizes NaN to JSON null. Day 28 added 8 focused `/dealers/at-risk` large-limit regression tests covering three valid values above the former 32-bit ceiling, API parity with the unbounded ranking, the one-above-`bigint` 422 boundary, and the SQL `bigint` cast contract. Day 27 added 12 direct `monthly_performance_rollup` view-contract tests, 1 consumer-contract test, 1 load-script statistics guard and 1 JIT-aware plan-cost guard. Day 32 added network-wide funnel query and API coverage for inclusive range filtering, valid empty windows, ratio-of-network-sums behavior, lead/sales completeness, required-but-nullable response validation, NaN-to-null serialization, OpenAPI contracts and shared month validation. Database mutation testing killed all 31 focused non-equivalent mutants after one initial survivor, the removed `bigint` cast, was closed by a count-column dtype test. For the API/model layer, 36 route/model mutants plus two inline-regex contract probes were killed; one initial survivor, the 422 `detail` text, was closed with exact assertions, while removing exception chaining was treated as behaviorally equivalent. Day 31 added dealer-funnel view, query-layer and API coverage, including missing-data semantics, inclusive range filtering, required-but-nullable response validation, NaN-to-null serialization and OpenAPI contracts. Day 32 finished with 1138 local passes and 1 JIT-only skip; CI passed all 1139 tests.

Day 33 added 229 database ranking tests, 154 API ranking tests and one centralized month-contract case. The database oracle uses exact `Fraction` arithmetic over the CSVs, with rolled-back fixtures for missing rows, zeros, ties and precision boundaries. The API tests cover delegation, HTTP errors, query bounds, JSON types, required fields, nullability and OpenAPI. The database campaign killed 54 of 56 mutants (96.43% raw, 100% adjusted after two justified equivalent survivors). The API campaign killed 63 of 63 primary mutants and 4 of 4 supplementary probes after a serializer-delegation structural test closed M32. Bypassing the serializer preserved HTTP behavior for the tested inputs; the structural test protects the shared-helper convention. All final campaigns had zero execution errors and no unresolved survivors. The Day 33 local suite finished with 1522 passed with 1 JIT-only skip; CI #46 passed all 1523 tests across the project.

Day 34 added 238 database opportunity tests, 159 API tests and one centralized month-contract case (398 new tests). The final database campaign killed 41/44 mutants with three justified equivalents; the API campaign killed 74/74 (71 behavioral-classified, three structural), with no equivalents. Combined: 115/118 killed, 97.46% raw and 100% adjusted, zero unresolved survivors and zero execution errors. Both isolated campaigns restored protected files and focused baselines. Final local regression: 1920 passed, one JIT-only skip; CI #49 passed all 1921 tests.

Day 35 added 196 database movement tests, 175 API tests and one centralized month-contract case (372 new tests). The final database campaign killed 49/50 mutants (43 behavioral-classified, six structural); M14 replacing `ROW_NUMBER()` with `RANK()` is equivalent under the unique complete ordering keys. The API campaign killed 48/49 (44 behavioral-classified, including B06/B14 serialized field-order changes, three OpenAPI contract-only and one structural A17); E01 removing exception chaining is equivalent for the public HTTP status/body, not traceback observability. Combined: 97/99 killed, 97.98% raw and 100% adjusted after two justified equivalents. No unresolved survivors or execution errors were reported. API RED: 171 failed, 24 passed; GREEN and restored controls: 195 passed. Final local regression: 2292 passed, one JIT-only skip; CI #52 passed all 2293 tests in 24.72s. These are targeted mutation scores, not exhaustive coverage.

Day 36 added 119 database scorecard tests, 198 API tests and one centralized month-contract case (318 new tests). The database suite checks the 960 dealer-months against an independent Fraction oracle and reconciles composed metrics; the API oracle covers 40 dealers across two months, with separate database parity checks for three sampled dealers across 24 months. Final targeted campaigns: DB 41/41 and API 104/104 (99 behavioral-classified, two contract-only and three structural-only); combined 145/145 (100%), zero survivors or execution errors. API RED: 191 failed, 28 passed; GREEN and restored controls: 219 passed. Final local regression: 2610 passed, one JIT-only skip; CI #54 passed 2412 tests and CI #55 passed 2611 tests in 62.35s. These are targeted scores, not exhaustive defect coverage.

Day 37 added the pure dealer action engine (169 cases), database composition
(292 cases), and API/model contracts (338 new API cases plus one shared
month-contract case), for 800 new tests. Official local regression: 3410 passed,
one authorized JIT-only skip; CI #59 passed all 3411 tests in 110.95s.

| Phase | Code commit | CI | New tests | Targeted kills / executed |
|---|---|---|---:|---:|
| 37A: pure engine | `efc24b3` | #57: 2780 | 169 | 63/63 |
| 37B: database composition | `6700cad` | #58: 3072 | 292 | 67/76 |
| 37C: API and models | `e583931` | #59: 3411 | 339 | 164/164 |
| Total | | | 800 | 294/303 |

The combined formal campaigns produced 286 behavioral kills and eight
accepted exception-only kills (all in 37B), with nine justified equivalent
or unreachable 37B mutants, no unresolved survivors and no execution errors.
Raw targeted score: 97.03%; adjusted: 100% (294/294). These scores apply only
to the selected mutation definitions and their documented assumptions.
The official 37C campaign used an isolated database and disposable checkout;
all 164 mutants were killed by designated behavioral tests, and both
558-test controls passed. All four integrity audits passed. Independent
review of the candidate, installer and mutation runner approved the changes.
The independent Linux full campaign used runner Rev1; the official macOS
campaign used Rev2, which passed all 32 safety tests. Evidence is preserved
outside the repository, including 46 sealed RED entries and 580 sealed
GREEN entries for 37C. No SQL schema, view, or dataset changes were made.

The PostgreSQL database, tables, data, and views must be built before running the integration tests.

Activate the virtual environment and set the database connection:

```bash
source .venv/bin/activate
export DATABASE_URL="postgresql+psycopg://<user>@localhost:5432/automotive_ai_lab"
```

Run the full test suite from the repository root:

```bash
pytest -v
```

The current test suite covers:

- database queries and expected business-rule results
- region and risk filtering
- combined filters
- API endpoints and response behavior
- single-dealer lookup by ID
- client and server error handling
- injection-safety checks
- JSON-safe missing-value conversion
- exact response field set for a dealer record
- null values accepted for the five nullable fields
- invalid data from the data layer returns HTTP 500
- region summary counts for every region, plus network totals
- ranked at-risk list: tier counts, continuous ranks, within-tier ordering, anchor positions and `limit` handling
- dealer monthly history across all 24 months
- inclusive `start` and `end` dealer-history range filtering
- empty history windows for valid dealers versus 404 for unknown dealers
- strict month-format validation and reversed-range handling
- regional monthly performance across all 5 regions and 24 months
- independent CSV-to-database checks for all regional monthly results
- weighted regional achievement versus average dealer percentages
- inclusive regional history ranges and empty-window handling
- unknown-region 404 behavior and strict query-bound validation
- nullable regional target and achievement serialization
- response-model enforcement and JSON numeric type guarantees
- network-wide monthly aggregation matched independently against the source CSVs and reconciled to the sum of the five regional rows
- network trend range filtering, empty-window behavior, strict query-validation locations, nullable target serialization and existing `/performance` route regression
- month-format contract tests: the centralized contract covers all twenty FastAPI month parameters using the same shared strict ASCII `YYYY-MM` pattern, and the rule's values are pinned
- monthly dealer-ranking tests: all 24 months are checked against an independent CSV oracle using exact `Fraction` arithmetic; limit behavior, raw-versus-rounded ordering, deterministic ties, missing/zero-target exclusion, SQL structure, API validation/error mapping, non-null response fields and regression behavior are pinned
- dealer funnel ranking tests: all 24 months, exact ties, raw conversion precision, inclusive minimum-leads filtering, bigint bounds, eligibility and empty-result semantics, response validation and shared serializer delegation
- dealer funnel opportunity tests: independent Fraction oracle, complete regional benchmarks, missing rows, zero counts, precision and tie ordering, threshold reranking, post-rank limits, exact HTTP forwarding, response validation and OpenAPI contracts
- dealer funnel movement tests: independent exact CSV oracle across 23 comparisons, adjacent-month existence precedence, both-month thresholds, missing and zero counts, signed precision, authoritative ordering, response validation and OpenAPI contracts
- dealer funnel scorecard tests: independent exact CSV oracle over 960 dealer-months, reconciliation with the Day 30 to 35 functions, composed-read contradictions mapped to 500, exact forwarding, malformed-month and dealer-first precedence, single-record cardinality, precision of tiny signed and positive values, response validation and OpenAPI counts
- dealer action plan tests: pure exact-arithmetic rules and ordering, database consistency and authoritative passthrough, nested required/nullability contracts, HTTP precedence, real database parity and unchanged existing routes
- cross-region snapshot tests: all 24 months are checked against an independent CSV oracle and reconciled to the regional-history and network-trend queries; weighted achievement, alphabetical region ordering, missing/zero-target states, integer JSON types, OpenAPI model reuse, error translation and regression behavior are pinned
- single-source protection: the month regex literal must appear exactly once in `src/`, in `src/db.py`

### Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request and can also be started manually. On a fresh `ubuntu-24.04` runner it installs Python 3.12.7 and `requirements-dev.txt`, starts a `postgres:18.6` service container, builds the database from `sql/01_schema.sql`, `sql/02_load.sql` and `sql/03_views.sql` (the loader reads the CSV files committed in `data/`), then runs Black, Ruff and the full pytest suite. The Ubuntu release, PostgreSQL version and Python version are pinned to reduce environment drift. Black and Ruff check `src/db.py`, `src/api.py`, `src/models.py`, `src/actions.py` and `tests`; the old Day 1-4 scripts are not linted in CI.

## Definitions

- **Available inventory:** vehicles with status `"In Stock"`; excludes `In Transit` and `Hold`
- **Aged inventory:** available vehicles with more than 90 days in stock
- **Months of supply:** available units divided by September units sold. If both are zero, months of supply is 0.
- **Zero-sales inventory rule:** if a dealer has available inventory but zero September sales, months of supply is undefined (`NULL` in SQL, infinity in Python) and the dealer is treated as high supply. It is flagged as inventory-risk only if more than 30% of its available units are also aged. No dealer in the current dataset triggers this case.
- **Sales risk:** achievement below 80% of the September sales target
- **Inventory risk:** more than 4 months of supply and more than 30% aged inventory
- **Combined risk:** both sales risk and inventory risk
- **Early overstock watch:** sales risk and more than 4 months of supply, but not yet inventory risk
- **At-risk dealer:** a dealer with sales risk or inventory risk (20 of 40 in this dataset)
- **Risk tier:** the urgency group used to rank at-risk dealers: 1 = combined risk, 2 = early overstock watch, 3 = sales risk only, 4 = inventory risk only
- **Rank:** position in the at-risk list, ordered by risk tier, then months of supply (highest first, `NULL` first), then dealer ID; 1 is the most urgent dealer

## Key Findings

For September 2026 synthetic data:

- 12 of 40 dealers are classified as sales-risk.
- 9 dealers meet the inventory-risk rule.
- 1 dealer, Buffalo Sunset Vertex Automotive, has both sales risk and inventory risk.
- 3 additional dealers are on the early-overstock watch list: Orlando, San Diego, and Seattle.
- 8 inventory-risk dealers are not sales-risk; in this dataset, all 8 are at or above 100% of their September target.
- Inventory-risk dealers are 5 Medium, 2 Large, and 2 Small, compared with a network mix of 20 Medium, 10 Large, and 10 Small.
- Dealer size does not appear to explain inventory risk in this dataset.
- The ranked at-risk list has 20 dealers: 1 in tier 1 (Buffalo Sunset), 3 in tier 2 (Orlando, San Diego, and Seattle), 8 in tier 3, and 8 in tier 4.

## Validation

The PostgreSQL scorecard was cross-checked against the Day 4 pandas scorecard. All four risk flags matched for all 40 dealers.

The Day 17 `dealer_monthly_performance` view was also cross-checked independently against the source CSV files. SQL matched pandas for all 960 dealer-months across 40 dealers and 24 months. The September 2026 scorecard was exported before and after the refactor and matched byte-for-byte.

The cross-check is now automated: `tests/test_monthly_performance.py` recomputes all 960 dealer-months from the source CSV files in pandas and compares them with `get_monthly_performance` for every month.

`tests/test_dealer_performance.py` extends the cross-check to dealer-level history. It recomputes each dealer's 24-month history from the source CSV files in pandas and compares it with `get_dealer_performance_history` for all 40 dealers, and compares the September rows with `get_scorecard`.

The Day 36 database scorecard tests independently check all 960 dealer-months and reconcile the composed component queries. The API tests independently check two months across all dealers and separately compare sampled dealer histories to database records.

## Limitations

- All data is synthetic, so the findings demonstrate the analytical method, not real-world conclusions.
- Months of supply currently uses September sales only.
- The 80%, 90-day, 4-month, and 30% thresholds are business-rule assumptions and should be validated and tuned with stakeholders in a real deployment.
- Month-aware performance analytics are available through SQL, the Python query layer, `GET /performance?month=YYYY-MM` (all dealers for one month), `GET /dealers/{dealer_id}/performance` (one dealer's monthly history), `GET /regions/{region}/performance` (weighted regional monthly history), `GET /performance/trend` (weighted network-wide monthly history), `GET /performance/ranking?month=YYYY-MM` (ranked dealers for one month), `GET /performance/regions?month=YYYY-MM` (all five regions for one month), `GET /performance/models?month=YYYY-MM` (network vehicle-model performance for one month), `GET /performance/funnel?month=YYYY-MM` (regional lead funnel performance for one month), `GET /performance/funnel/trend?start=&end=` (network-wide monthly lead-funnel trend), `GET /dealers/{dealer_id}/funnel?start=&end=` (one dealer's monthly lead-funnel history), `GET /performance/funnel/ranking?month=YYYY-MM` (dealer conversion ranking), `GET /performance/funnel/opportunities?month=YYYY-MM` (regional benchmark opportunities), `GET /performance/funnel/movement?month=YYYY-MM` (adjacent-month conversion movement) and `GET /dealers/{dealer_id}/funnel/scorecard?month=YYYY-MM` (one dealer's composed funnel scorecard) and `GET /dealers/{dealer_id}/funnel/actions?month=YYYY-MM` (one dealer's action plan). Dealer, regional and network history can be limited with inclusive `start` and `end` bounds; ranking has its own optional bounded `limit`. The month-aware analytical data cover October 2024 through September 2026.
- `inventory_supply`, `dealer_scorecard` and the endpoints built on them (`GET /dealers`, `GET /dealers/{dealer_id}`, `GET /dealers/at-risk` and `GET /regions/summary`) remain fixed to September 2026. Inventory is a single snapshot as of September 30, 2026, so historical inventory and risk analysis is not yet month-aware.
- Dealer, regional and network history range filters are limited to month precision (`YYYY-MM`); daily or arbitrary-date filtering is not implemented.
- `GET /performance/funnel` defines sales completeness at dealer-month grain: an aggregated sales dealer-month is enough, so completeness does not require all eight vehicle-model rows.
- Funnel rates are same-month operational approximations rather than cohort measures; the current endpoint does not model lead-to-sale lag or attribution across months.
- Funnel analytics now cover five-row regional snapshots through `GET /performance/funnel`, dealer-level monthly history through `GET /dealers/{dealer_id}/funnel`, the network-wide monthly trend through `GET /performance/funnel/trend`, dealer conversion ranking through `GET /performance/funnel/ranking`, regional benchmark opportunities through `GET /performance/funnel/opportunities`, adjacent-month movement through `GET /performance/funnel/movement`, the composed dealer scorecard through `GET /dealers/{dealer_id}/funnel/scorecard`, and the action plan through `GET /dealers/{dealer_id}/funnel/actions`.
- `GET /dealers/{dealer_id}/funnel` returns raw, unrounded rates for every dealer-month, including months with very small lead counts; that history endpoint has no minimum-leads threshold.
- `GET /performance/funnel/trend` defines its month spine by `leads_monthly`: a month with sales rows but no lead rows is absent rather than zero-filled.
- `GET /performance/funnel/trend` computes network completeness by row existence: if any dealer lacks a lead row, that month's network leads, test drives and all three rates are null; if any dealer lacks an aggregated sales dealer-month, network units sold and the two sale rates are null. Rates are raw, unrounded ratios of network sums with no minimum-leads threshold, and a zero denominator yields null.
- Dealer funnel ranking is available through `GET /performance/funnel/ranking?month=YYYY-MM`. Unlike dealer history, ranking supports an inclusive `min_leads` threshold; the default of 0 adds no minimum-volume business rule. The threshold is bounded by signed PostgreSQL `bigint` rather than a business-specific cap, so thresholds above all dealer lead counts return `200 []`.
- The ranking query assumes nonnegative operational counts; Day 33 does not add database check constraints for that assumption. A missing individual vehicle-model sales row is not treated as a missing aggregated sales dealer-month.
- The month-existence check and ranking read are separate SQL statements. Concurrent changes to lead data between those reads can affect the distinction between a missing month and an existing month with no eligible dealers; the query does not guarantee a shared snapshot across both reads.
- A real dealer with no lead or sales rows returns one row with all six funnel metrics null per funnel month, not a 404; only an unknown dealer ID returns 404. Funnel months are defined by `leads_monthly`, so a month that exists only in sales data does not create a funnel month.
- The ratio-of-sums contract is independently pinned by a 24-month oracle and a deliberately divergent transactional fixture. A dedicated mean-of-dealer-rates source mutant was not generated because that alternative requires a structural SQL rewrite rather than a safe local substitution.
- The strict ASCII `YYYY-MM` rule is centralized in `src/db.py` as `MONTH_FORMAT`; `MONTH_QUERY_PATTERN` and the compiled database regex are derived from it. All twenty FastAPI month parameters now use the shared query pattern and are enumerated by the centralized month-format contract. Required-month and optional-bound validators still keep their different existing error messages by design.
- Regional history, network trend and cross-region snapshots now share `monthly_performance_rollup`, a single `GROUPING SETS` definition for weighted achievement and missing/zero-target handling. The view intentionally contains both regional and network grains, so consumers must filter them explicitly; `region IS NULL` means the whole network and relies on `dealers.region` remaining `NOT NULL`. Region-specific filtering is applied to the rollup result, and the implementation does not rely on PostgreSQL pushing that predicate beneath the aggregate. At the current 960 dealer-month base rows, the extra aggregation work is negligible.
- Fresh loads explicitly run `ANALYZE;` after the final `\copy`. Without planner statistics, the representative rollup query's estimated cost was about 584k; after analysis it fell to about 12.9k. The earlier CI slowdown is consistent with a JIT-enabled server treating the un-analyzed rollup query as an expensive compilation candidate; JIT time was not measured directly.
- `get_at_risk_dealers()` has no Python-side limit validation, unlike `get_monthly_dealer_ranking()`: a direct call with a limit above `2**63 - 1` raises a database error. The API is protected by the `le=MAX_LIMIT` bound and returns 422.
- The at-risk ranking order (risk tier, then months of supply) is a prioritization heuristic, not a validated predictive metric. Within the sales-risk-only tier, months of supply is a weak signal because all of those dealers are under 3.2 months.
- Opportunity estimates are same-month benchmark scenarios, not forecasts, causal estimates or guaranteed recoverable sales. The regional benchmark includes the evaluated dealer and all other dealers, not just eligible candidates. A missing lead or aggregated sales dealer-month excludes the entire region; a region with zero total leads is excluded. An individual missing model row is not itself a completeness failure. Operational counts are assumed nonnegative; no new check constraints enforce this. Positive leads with zero sales can qualify; zero individual leads cannot qualify under that assumption. Zero test drives do not independently exclude a dealer.
- Opportunity ranking uses a positive exact numeric numerator and a controlled 30-decimal-place truncated quotient before serialization. For regional lead totals below `10**15`, distinct rational opportunities remain distinguishable at that precision; this is not a guarantee over arbitrary bigint totals. JSON floats can coincide for distinct opportunities, so clients must preserve returned rank rather than re-sort displayed values. Percentage gaps are differences of computed rates and are subject to numeric precision. No minimum materiality threshold is imposed.
- The opportunity query checks month existence separately from the ranked read; concurrent lead changes may affect 404 versus empty-result behavior because a shared snapshot is not guaranteed.
- Movement compares same-month operational ratios across adjacent calendar months, not lead cohorts or causal changes. It uses dealer-level completeness rather than excluding an entire region; a missing individual model row is not itself a completeness failure. Both lead counts must be positive, and zero sales remain valid. The current fixture has 23 comparable calendar months; October 2024 has no prior lead month. The query checks reporting and prior month existence and returns ranked rows within one SQL statement. This does not change the separate-read limitations of earlier endpoints.
- Movement is computed from the exact cross-product numerator `100 * (current_units * prior_leads - prior_units * current_leads)` divided by `current_leads * prior_leads`, with numeric casts before multiplication and a controlled 40-decimal-place truncated quotient. For positive PostgreSQL INTEGER lead counts, this preserves distinct rational changes before float serialization. Clients must preserve returned ranks even when distinct exact movements serialize to identical floats. Operational counts are assumed nonnegative; no new database check constraints are introduced. No minimum materiality or statistical-significance threshold is applied.
- M12 (default `min_leads` changed from 0 to 10) is killed by schema and forwarding checks, not real-data response differences: the committed fixture has no dealer below 10 leads. M22 (month passed as a keyword) is behavioral-classified by the harness because mock-based exception-mapping tests also fail, not proof of a client-visible difference. Mutation scores cover the selected definitions only, including structural contracts.
- The dealer funnel scorecard composes separate reads (identity, history, regional snapshot, ranking, opportunities and movement) rather than one transaction snapshot. Concurrent changes between those reads can produce a mixed result without necessarily triggering the consistency checks; observed contradictions such as unexpected not-found errors are reported as HTTP 500. Population counts are network-wide with `min_leads=0` and describe the whole network even for a dealer that is itself unranked.
- For the scorecard, October 2024 (the first data month) has no prior-month lead rows, so its five prior and movement fields are null. The scorecard reports the same-month benchmark gap and opportunity estimates described above and inherits their limitations; a non-qualifying dealer's negative or zero gap is a descriptive difference, not an opportunity.

- The dealer action plan inherits the scorecard's separate-read limitation and adds a regional snapshot read. Consistency checks reject observed contradictions but cannot guarantee a common transactional snapshot under concurrent writes.
- Stage diagnosis and action ordering are deterministic managerial heuristics, not causal identification, statistical significance or validated forecasts. No minimum materiality threshold is used; tiny gaps may trigger reviews. Single-stage scenarios hold other inputs fixed and are not additive. Missing or zero denominators remain undefined; operational ratios can exceed 100%.
- Action-plan field descriptions and broader OpenAPI 404/500 documentation are deferred. The route follows the existing 200/422 documentation convention; runtime errors are tested separately.
- The Day 37B adjusted mutation score excludes nine documented equivalent/unreachable definitions under the approved input-domain and dependency assumptions (including pandas 3.1.0 boxing); eight exception-only kills were reviewed separately. Mutation scores do not establish exhaustive correctness.

## Planned Projects

- **Dealer Analytics API:** expose dealer performance and inventory-risk metrics through an API.
- **Supply Chain Risk Assistant:** analyze sourcing, inventory, logistics, and supplier risks.
- **Dealer Operations Copilot:** combine structured dealer data with LLM-based decision support.
