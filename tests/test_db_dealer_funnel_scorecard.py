"""Day 36: dealer funnel scorecard query layer, with an independent CSV oracle.

Contract under test: ``db.get_dealer_funnel_scorecard(dealer_id, month)``
returns a one-row DataFrame that composes one dealer's funnel for one month
from the Day 30-35 functions: the dealer's own funnel row, its conversion
rank, its regional benchmark and opportunity, and its movement against the
preceding calendar month.

Columns, in order (the first four are never null, nor are the two counts
marked with ``*``)::

    dealer_id dealer_name region month
    leads test_drives units_sold
    test_drive_rate_pct drive_to_sale_pct lead_to_sale_pct
    conversion_rank ranked_dealers*
    regional_lead_to_sale_pct lead_to_sale_gap_pp estimated_opportunity_units
    opportunity_rank opportunity_dealers*
    prior_month prior_lead_to_sale_pct lead_to_sale_change_pp
    movement_rank movement_dealers

Rules pinned here:

* Order of checks: month format, then dealer existence, then month existence.
  A malformed month never touches the database; an unknown dealer wins over
  an absent month. Existence of the dealer comes from ``dealers``, not from
  the September-only ``dealer_scorecard`` view.
* ``ranked_dealers`` and ``opportunity_dealers`` are the sizes of the whole
  eligible populations of the Day 33 and Day 34 rankings (``min_leads=0``),
  also for a dealer that is itself not eligible. ``movement_dealers`` is
  ``None`` when the preceding month does not exist and ``0`` when both months
  exist but no dealer is comparable.
* A qualifying opportunity reports the Day 34 gap and units. A dealer that
  does not qualify gets ``min(0.0, regional - dealer)`` as the gap when both
  rates exist, never a positive number, and no opportunity units or rank.
* The preceding month is the exact previous calendar month (December rolls
  into the previous year; ``0000-01`` has none). When it does not exist in
  ``leads_monthly`` every prior and movement field is null; the prior month
  and its rate are kept even when the dealer is not comparable.
* A composed call that fails with ``MonthNotFoundError`` or
  ``DealerNotFoundError`` after the checks above signals an inconsistent
  snapshot, not a missing resource, and must not leak as a 404-type error.

Expected values come from an independent recomputation over the source CSVs
with exact ``Fraction`` arithmetic, for all 24 months x 40 dealers. The real
data has no missing rows, so eligibility rules run in rolled-back
transactions. The module reaches the new function only through ``db.`` so a
missing implementation fails each test individually.
"""

import inspect
from fractions import Fraction

import pandas as pd
import pytest
from sqlalchemy import text
from test_dealer_funnel_movement import (
    IDS,
    MONTH,
    PRIOR,
    movement_rows,
    previous_month,
    set_counts,
)
from test_dealer_funnel_opportunities import (
    DEALERS,
    MONTHS,
    base_rows,
    make_row,
    opportunity_rows,
    region_benchmarks,
    replace_row,
)

import db

FIELDS = [
    "dealer_id",
    "dealer_name",
    "region",
    "month",
    "leads",
    "test_drives",
    "units_sold",
    "test_drive_rate_pct",
    "drive_to_sale_pct",
    "lead_to_sale_pct",
    "conversion_rank",
    "ranked_dealers",
    "regional_lead_to_sale_pct",
    "lead_to_sale_gap_pp",
    "estimated_opportunity_units",
    "opportunity_rank",
    "opportunity_dealers",
    "prior_month",
    "prior_lead_to_sale_pct",
    "lead_to_sale_change_pp",
    "movement_rank",
    "movement_dealers",
]
NON_NULL = {
    "dealer_id",
    "dealer_name",
    "region",
    "month",
    "ranked_dealers",
    "opportunity_dealers",
}
STRING_FIELDS = {"dealer_name", "region", "month", "prior_month"}
FLOAT_FIELDS = {
    "test_drive_rate_pct",
    "drive_to_sale_pct",
    "lead_to_sale_pct",
    "regional_lead_to_sale_pct",
    "lead_to_sale_gap_pp",
    "estimated_opportunity_units",
    "prior_lead_to_sale_pct",
    "lead_to_sale_change_pp",
}
INTEGER_FIELDS = set(FIELDS) - STRING_FIELDS - FLOAT_FIELDS
EXACT_FIELDS = STRING_FIELDS | INTEGER_FIELDS
FIRST_MONTH = MONTHS[0]
FIRST_ID = IDS[0]
ABSENT_MONTH = "2030-01"
MAX_INT = 2**31 - 1


# ---------------------------------------------------------------------------
# Independent oracle
# ---------------------------------------------------------------------------


def rate(numerator, denominator):
    if numerator is None or denominator in (None, 0):
        return None
    return Fraction(numerator * 100, denominator)


def blank_rows(month):
    """Every dealer present with no lead or sales observation."""
    return [make_row(dealer_id, month, None, None, None) for dealer_id in IDS]


def expected_scorecard(dealer_id, current, prior):
    """Oracle record; ``prior`` is None when the preceding month is absent."""
    row = next(r for r in current if r["dealer_id"] == dealer_id)
    leads, drives, units = row["leads"], row["test_drives"], row["units_sold"]
    lead_to_sale = rate(units, leads)

    ranked = sorted(
        (-rate(r["units_sold"], r["leads"]), r["dealer_id"])
        for r in current
        if rate(r["units_sold"], r["leads"]) is not None
    )
    ranked_ids = [identifier for _, identifier in ranked]

    opportunities = opportunity_rows(current)
    mine = next((o for o in opportunities if o["dealer_id"] == dealer_id), None)
    benchmark = region_benchmarks(current).get(row["region"])
    regional = Fraction(benchmark[1] * 100, benchmark[0]) if benchmark else None
    if mine is not None:
        gap, estimate, opportunity_rank = (
            mine["conversion_gap_pp"],
            mine["estimated_opportunity_units"],
            mine["rank"],
        )
    else:
        estimate = opportunity_rank = None
        if regional is not None and lead_to_sale is not None:
            gap = min(Fraction(0), regional - lead_to_sale)
        else:
            gap = None

    record = {
        "dealer_id": dealer_id,
        "dealer_name": row["dealer_name"],
        "region": row["region"],
        "month": row["month"],
        "leads": leads,
        "test_drives": drives,
        "units_sold": units,
        "test_drive_rate_pct": rate(drives, leads),
        "drive_to_sale_pct": rate(units, drives),
        "lead_to_sale_pct": lead_to_sale,
        "conversion_rank": (
            ranked_ids.index(dealer_id) + 1 if dealer_id in ranked_ids else None
        ),
        "ranked_dealers": len(ranked_ids),
        "regional_lead_to_sale_pct": regional,
        "lead_to_sale_gap_pp": gap,
        "estimated_opportunity_units": estimate,
        "opportunity_rank": opportunity_rank,
        "opportunity_dealers": len(opportunities),
        "prior_month": None,
        "prior_lead_to_sale_pct": None,
        "lead_to_sale_change_pp": None,
        "movement_rank": None,
        "movement_dealers": None,
    }
    if prior is not None:
        prior_row = next(r for r in prior if r["dealer_id"] == dealer_id)
        moves = movement_rows(current, prior)
        move = next((m for m in moves if m["dealer_id"] == dealer_id), None)
        record.update(
            prior_month=prior_row["month"],
            prior_lead_to_sale_pct=rate(prior_row["units_sold"], prior_row["leads"]),
            lead_to_sale_change_pp=move["conversion_change_pp"] if move else None,
            movement_rank=move["rank"] if move else None,
            movement_dealers=len(moves),
        )
    return record


def real_expected(dealer_id, month):
    prior_month = previous_month(month)
    prior = base_rows(prior_month) if prior_month in MONTHS else None
    return expected_scorecard(dealer_id, base_rows(month), prior)


def clean(value):
    return None if value is None or bool(pd.isna(value)) else value


def assert_record(frame, expected):
    """One row, exact columns, expected values and Python-native types."""
    assert isinstance(frame, pd.DataFrame)
    assert list(frame.columns) == FIELDS
    assert len(frame) == 1
    actual = db.to_records(frame)[0]
    for field in FIELDS:
        wanted, got = expected[field], clean(actual[field])
        label = f"{field} (dealer {expected['dealer_id']} {expected['month']})"
        if wanted is None:
            assert got is None, label
            continue
        assert got is not None, label
        if field in FLOAT_FIELDS:
            assert isinstance(got, float), label
            if field == "lead_to_sale_change_pp":
                # Tiny signed movements must never pass as zero (Day 35).
                assert got == pytest.approx(float(wanted), rel=1e-12, abs=0.0), label
            else:
                assert got == pytest.approx(float(wanted), rel=1e-9, abs=1e-12), label
        else:
            assert got == wanted, label
            assert type(got) is (str if field in STRING_FIELDS else int), label
    for field in NON_NULL:
        assert clean(actual[field]) is not None, field


# ---------------------------------------------------------------------------
# Fixtures and database shaping helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def transaction_connection(monkeypatch):
    with db.get_engine().connect() as connection:
        transaction = connection.begin()
        monkeypatch.setattr(db, "get_engine", lambda: connection)
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture
def forbid_database_access(monkeypatch):
    def forbidden():
        pytest.fail("Database accessed before validation")

    monkeypatch.setattr(db, "get_engine", forbidden)


def isolate(connection, month, prior=None):
    """Remove every lead and sales row of the month(s)."""
    months = [m for m in (month, prior) if m is not None]
    for table in ("leads_monthly", "sales_monthly"):
        connection.execute(
            text(f"DELETE FROM {table} WHERE month = ANY(:months)"),
            {"months": months},
        )


def put(connection, rows, dealer_id, month, leads, units, drives=0):
    """Write one observation to the database and the matching oracle rows."""
    set_counts(connection, dealer_id, month, leads, units, drives)
    return replace_row(rows, make_row(dealer_id, month, leads, drives, units))


def drop_sales(connection, rows, dealer_id, month):
    connection.execute(
        text("DELETE FROM sales_monthly WHERE dealer_id = :d AND month = :m"),
        {"d": dealer_id, "m": month},
    )
    old = next(r for r in rows if r["dealer_id"] == dealer_id)
    return replace_row(
        rows, make_row(dealer_id, month, old["leads"], old["test_drives"], None)
    )


def drop_leads(connection, rows, dealer_id, month):
    connection.execute(
        text("DELETE FROM leads_monthly WHERE dealer_id = :d AND month = :m"),
        {"d": dealer_id, "m": month},
    )
    old = next(r for r in rows if r["dealer_id"] == dealer_id)
    return replace_row(rows, make_row(dealer_id, month, None, None, old["units_sold"]))


def region_ids(region):
    return [i for i in IDS if DEALERS[i]["region"] == region]


REGION = DEALERS[FIRST_ID]["region"]
SAME_REGION = region_ids(REGION)
OTHER_REGION_ID = next(i for i in IDS if DEALERS[i]["region"] != REGION)


# ---------------------------------------------------------------------------
# Oracle sanity: guards the tests themselves.
# ---------------------------------------------------------------------------


def test_oracle_covers_960_dealer_months_with_a_first_month_without_prior():
    assert len(MONTHS) * len(IDS) == 960
    assert previous_month(FIRST_MONTH) not in MONTHS
    assert all(previous_month(m) in MONTHS for m in MONTHS[1:])
    assert len(FIELDS) == 22 and len(set(FIELDS)) == 22


def test_oracle_has_qualifying_and_non_qualifying_dealers_in_real_data():
    qualifying = {o["dealer_id"] for o in opportunity_rows(base_rows(MONTH))}
    assert qualifying and qualifying != set(IDS)


# ---------------------------------------------------------------------------
# Real data: every dealer-month against the independent oracle.
# ---------------------------------------------------------------------------


def reference_populations(month):
    """Day 30-35 results for one month, computed once per month."""
    prior_exists = previous_month(month) in MONTHS
    return {
        "history": {
            dealer_id: db.to_records(
                db.get_dealer_funnel_history(dealer_id, start=month, end=month)
            )[0]
            for dealer_id in IDS
        },
        "ranking": {
            r["dealer_id"]: r
            for r in db.to_records(db.get_dealer_funnel_ranking(month))
        },
        "opportunities": {
            r["dealer_id"]: r
            for r in db.to_records(db.get_dealer_funnel_opportunities(month))
        },
        "movement": (
            {
                r["dealer_id"]: r
                for r in db.to_records(db.get_dealer_funnel_movement(month))
            }
            if prior_exists
            else None
        ),
        "regional": {
            r["region"]: r
            for r in db.to_records(db.get_regional_funnel_snapshot(month))
        },
    }


def assert_reconciles(record, month, reference):
    """The scorecard repeats the Day 30-35 answers without recomputing them."""
    dealer_id = record["dealer_id"]
    own = reference["history"][dealer_id]
    for field in (
        "dealer_name",
        "month",
        "leads",
        "test_drives",
        "units_sold",
        "test_drive_rate_pct",
        "drive_to_sale_pct",
        "lead_to_sale_pct",
    ):
        assert clean(record[field]) == clean(own[field]), field
    assert record["region"] == DEALERS[dealer_id]["region"]
    ranking, opportunities = reference["ranking"], reference["opportunities"]
    assert record["ranked_dealers"] == len(ranking)
    assert clean(record["conversion_rank"]) == (
        ranking[dealer_id]["rank"] if dealer_id in ranking else None
    )
    regional = reference["regional"][record["region"]]["lead_to_sale_pct"]
    assert record["regional_lead_to_sale_pct"] == regional
    assert record["opportunity_dealers"] == len(opportunities)
    if dealer_id in opportunities:
        row = opportunities[dealer_id]
        assert record["lead_to_sale_gap_pp"] == row["conversion_gap_pp"]
        assert (
            record["estimated_opportunity_units"] == row["estimated_opportunity_units"]
        )
        assert record["opportunity_rank"] == row["rank"]
        # Day 30 and Day 34 must agree on the benchmark itself.
        assert record["regional_lead_to_sale_pct"] == pytest.approx(
            row["regional_lead_to_sale_pct"], rel=1e-12, abs=0.0
        )
    else:
        assert clean(record["opportunity_rank"]) is None
        assert clean(record["estimated_opportunity_units"]) is None
    movement = reference["movement"]
    if movement is None:
        for field in FIELDS[-5:]:
            assert clean(record[field]) is None, field
        return
    assert record["prior_month"] == previous_month(month)
    assert record["movement_dealers"] == len(movement)
    if dealer_id in movement:
        row = movement[dealer_id]
        assert record["lead_to_sale_change_pp"] == row["conversion_change_pp"]
        assert record["prior_lead_to_sale_pct"] == row["prior_conversion_pct"]
        assert record["movement_rank"] == row["rank"]
    else:
        assert clean(record["movement_rank"]) is None
        assert clean(record["lead_to_sale_change_pp"]) is None


@pytest.mark.parametrize("month", MONTHS)
def test_every_dealer_matches_oracle_and_reconciles_with_day_30_to_35(month):
    reference = reference_populations(month)
    for dealer_id in IDS:
        frame = db.get_dealer_funnel_scorecard(dealer_id, month)
        assert_record(frame, real_expected(dealer_id, month))
        assert_reconciles(db.to_records(frame)[0], month, reference)


def test_first_month_has_identity_and_current_fields_but_no_prior_or_movement():
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, FIRST_MONTH)
    record = db.to_records(frame)[0]
    for field in (
        "prior_month",
        "prior_lead_to_sale_pct",
        "lead_to_sale_change_pp",
        "movement_rank",
        "movement_dealers",
    ):
        assert clean(record[field]) is None, field
    assert record["conversion_rank"] is not None
    assert record["ranked_dealers"] == len(IDS)


def test_non_qualifying_gap_is_never_positive_across_real_data():
    for month in (MONTHS[0], MONTHS[11], MONTH):
        qualifying = {o["dealer_id"] for o in opportunity_rows(base_rows(month))}
        for dealer_id in IDS:
            record = db.to_records(db.get_dealer_funnel_scorecard(dealer_id, month))[0]
            if dealer_id in qualifying:
                assert record["lead_to_sale_gap_pp"] > 0
                assert record["estimated_opportunity_units"] > 0
                assert record["opportunity_rank"] is not None
            else:
                assert record["lead_to_sale_gap_pp"] <= 0.0
                assert clean(record["estimated_opportunity_units"]) is None
                assert clean(record["opportunity_rank"]) is None


# ---------------------------------------------------------------------------
# Validation and error precedence.
# ---------------------------------------------------------------------------

BAD_MONTHS = [
    None,
    202609,
    True,
    b"2026-09",
    "",
    "2026-9",
    "2026-13",
    "2026-00",
    "2026/09",
    " 2026-09",
    "2026-09 ",
    "2026-09\n",
    "٢٠٢٦-٠٩",
    "２０２６-０９",
    "26-09",
    "2026-09-01",
]


@pytest.mark.parametrize("month", BAD_MONTHS, ids=repr)
def test_malformed_month_is_rejected_before_the_database(month, forbid_database_access):
    with pytest.raises(db.InvalidMonthError) as error:
        db.get_dealer_funnel_scorecard(FIRST_ID, month)
    assert str(error.value) == f"Invalid month: {month!r}. Expected YYYY-MM."


def test_malformed_month_wins_over_an_unknown_dealer(forbid_database_access):
    with pytest.raises(db.InvalidMonthError):
        db.get_dealer_funnel_scorecard(999999, "2026-13")


@pytest.mark.parametrize("dealer_id", [999999, 0, -1, 2**31, 2**63, 2**70])
def test_unknown_dealer_raises_with_exact_message(dealer_id):
    with pytest.raises(db.DealerNotFoundError) as error:
        db.get_dealer_funnel_scorecard(dealer_id, MONTH)
    assert str(error.value) == f"Dealer {dealer_id} not found"


@pytest.mark.parametrize("dealer_id", [999999, 2**70])
def test_unknown_dealer_matches_the_funnel_history_error(dealer_id):
    with pytest.raises(db.DealerNotFoundError) as expected:
        db.get_dealer_funnel_history(dealer_id, start=MONTH, end=MONTH)
    with pytest.raises(db.DealerNotFoundError) as actual:
        db.get_dealer_funnel_scorecard(dealer_id, MONTH)
    assert str(actual.value) == str(expected.value)


def test_unknown_dealer_takes_precedence_over_an_absent_month():
    with pytest.raises(db.DealerNotFoundError):
        db.get_dealer_funnel_scorecard(999999, ABSENT_MONTH)


@pytest.mark.parametrize("month", [ABSENT_MONTH, "2024-09", "0000-01"])
def test_known_dealer_with_absent_month_raises_month_not_found(month):
    with pytest.raises(db.MonthNotFoundError) as error:
        db.get_dealer_funnel_scorecard(FIRST_ID, month)
    assert str(error.value) == f"Month {month} not found"


def test_month_with_only_sales_rows_is_absent(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, "2031-05", 10, 1)
    transaction_connection.execute(
        text("DELETE FROM leads_monthly WHERE month = '2031-05'")
    )
    with pytest.raises(db.MonthNotFoundError):
        db.get_dealer_funnel_scorecard(FIRST_ID, "2031-05")


def test_dealer_existence_does_not_depend_on_the_september_scorecard_view(
    monkeypatch,
):
    def forbidden(*args, **kwargs):
        pytest.fail("get_dealer reads the September-only dealer_scorecard view")

    monkeypatch.setattr(db, "get_dealer", forbidden)
    assert_record(
        db.get_dealer_funnel_scorecard(FIRST_ID, MONTHS[3]),
        real_expected(FIRST_ID, MONTHS[3]),
    )


def test_a_failed_lookup_stops_before_the_heavy_queries(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("composed query ran before the dealer and month checks")

    for name in (
        "get_dealer_funnel_ranking",
        "get_dealer_funnel_opportunities",
        "get_dealer_funnel_movement",
        "get_regional_funnel_snapshot",
    ):
        monkeypatch.setattr(db, name, forbidden)
    with pytest.raises(db.DealerNotFoundError):
        db.get_dealer_funnel_scorecard(999999, MONTH)
    with pytest.raises(db.MonthNotFoundError):
        db.get_dealer_funnel_scorecard(FIRST_ID, ABSENT_MONTH)


# ---------------------------------------------------------------------------
# Current-month funnel: missing, zero and partial observations.
# ---------------------------------------------------------------------------


def _run(dealer_id, rows, prior_rows=None, month=MONTH):
    return (
        db.get_dealer_funnel_scorecard(dealer_id, month),
        expected_scorecard(dealer_id, rows, prior_rows),
    )


def _prior_rows():
    return base_rows(PRIOR)


def test_dealer_without_a_lead_row_keeps_identity_and_is_unranked(
    transaction_connection,
):
    rows = drop_leads(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert clean(record["leads"]) is None and clean(record["lead_to_sale_pct"]) is None
    assert record["conversion_rank"] is None
    assert record["ranked_dealers"] == len(IDS) - 1
    assert record["dealer_name"] == DEALERS[FIRST_ID]["dealer_name"]
    assert clean(record["regional_lead_to_sale_pct"]) is None
    assert clean(record["lead_to_sale_gap_pp"]) is None


def test_dealer_without_a_sales_row_has_null_units_and_rates(transaction_connection):
    rows = drop_sales(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert clean(record["units_sold"]) is None
    assert clean(record["drive_to_sale_pct"]) is None
    assert clean(record["lead_to_sale_pct"]) is None
    assert record["leads"] is not None and record["conversion_rank"] is None


def test_missing_sales_row_removes_the_regional_benchmark_for_the_whole_region(
    transaction_connection,
):
    rows = drop_sales(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    for dealer_id in SAME_REGION:
        frame, expected = _run(dealer_id, rows, _prior_rows())
        assert_record(frame, expected)
        record = db.to_records(frame)[0]
        assert clean(record["regional_lead_to_sale_pct"]) is None
        assert clean(record["lead_to_sale_gap_pp"]) is None
        assert clean(record["opportunity_rank"]) is None
    other = db.to_records(db.get_dealer_funnel_scorecard(OTHER_REGION_ID, MONTH))[0]
    assert other["regional_lead_to_sale_pct"] is not None


def test_missing_lead_row_removes_the_regional_benchmark_for_the_whole_region(
    transaction_connection,
):
    rows = drop_leads(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    for dealer_id in SAME_REGION:
        frame, expected = _run(dealer_id, rows, _prior_rows())
        assert_record(frame, expected)


def test_zero_leads_makes_every_rate_null_but_keeps_the_regional_benchmark(
    transaction_connection,
):
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 0, 0, 0)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["leads"] == 0 and record["units_sold"] == 0
    assert clean(record["lead_to_sale_pct"]) is None
    assert record["conversion_rank"] is None
    assert record["regional_lead_to_sale_pct"] is not None
    assert clean(record["lead_to_sale_gap_pp"]) is None
    assert record["ranked_dealers"] == len(IDS) - 1


def test_zero_test_drives_with_sales_keeps_the_lead_to_sale_rank(
    transaction_connection,
):
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 50, 5, 0)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert clean(record["drive_to_sale_pct"]) is None
    assert clean(record["test_drive_rate_pct"]) == 0.0
    assert record["conversion_rank"] is not None


def test_zero_units_with_leads_is_ranked_last_and_has_a_positive_gap(
    transaction_connection,
):
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 80, 0, 40)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["lead_to_sale_pct"] == 0.0
    assert record["conversion_rank"] == len(IDS) == record["ranked_dealers"]
    assert record["lead_to_sale_gap_pp"] > 0
    assert record["opportunity_rank"] is not None


def test_ineligible_dealer_still_reports_population_counts(transaction_connection):
    rows = drop_leads(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    first, _ = _run(FIRST_ID, rows, _prior_rows())
    other, _ = _run(OTHER_REGION_ID, rows, _prior_rows())
    for count in ("ranked_dealers", "opportunity_dealers", "movement_dealers"):
        assert db.to_records(first)[0][count] == db.to_records(other)[0][count]


# ---------------------------------------------------------------------------
# Opportunity and gap rules.
# ---------------------------------------------------------------------------


def _uniform_region(connection, units_by_dealer=None, leads=100, units=10):
    """Every dealer of the first region gets the same leads and units."""
    rows = base_rows(MONTH)
    for dealer_id in SAME_REGION:
        rows = put(
            connection,
            rows,
            dealer_id,
            MONTH,
            leads,
            (units_by_dealer or {}).get(dealer_id, units),
            30,
        )
    return rows


def test_dealer_exactly_at_the_benchmark_has_zero_gap_and_no_opportunity(
    transaction_connection,
):
    rows = _uniform_region(transaction_connection)
    for dealer_id in SAME_REGION:
        frame, expected = _run(dealer_id, rows, _prior_rows())
        assert_record(frame, expected)
        record = db.to_records(frame)[0]
        assert record["lead_to_sale_gap_pp"] == pytest.approx(0.0, abs=1e-12)
        assert record["lead_to_sale_gap_pp"] <= 0.0
        assert clean(record["estimated_opportunity_units"]) is None
        assert clean(record["opportunity_rank"]) is None


def test_dealers_above_and_below_the_benchmark_get_signed_gaps(
    transaction_connection,
):
    above, below = SAME_REGION[0], SAME_REGION[1]
    rows = _uniform_region(transaction_connection, {above: 40, below: 1})
    frame, expected = _run(above, rows, _prior_rows())
    assert_record(frame, expected)
    assert db.to_records(frame)[0]["lead_to_sale_gap_pp"] < 0
    frame, expected = _run(below, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["lead_to_sale_gap_pp"] > 0
    assert record["estimated_opportunity_units"] > 0
    assert record["opportunity_rank"] is not None


def _patch_regional_pct(monkeypatch, offset):
    original = db.get_regional_funnel_snapshot

    def shifted(month):
        snapshot = original(month).copy()
        snapshot["lead_to_sale_pct"] = snapshot["lead_to_sale_pct"].astype(float)
        snapshot["lead_to_sale_pct"] += offset
        return snapshot

    monkeypatch.setattr(db, "get_regional_funnel_snapshot", shifted)
    return original


def test_a_positive_rounding_residue_is_clamped_to_zero_for_non_qualifying_dealers(
    transaction_connection, monkeypatch
):
    _uniform_region(transaction_connection)
    original = _patch_regional_pct(monkeypatch, 1e-6)
    record = db.to_records(db.get_dealer_funnel_scorecard(SAME_REGION[0], MONTH))[0]
    base = db.to_records(original(MONTH))
    regional = next(r for r in base if r["region"] == REGION)["lead_to_sale_pct"]
    assert record["regional_lead_to_sale_pct"] == pytest.approx(
        float(regional) + 1e-6, rel=1e-9
    )
    assert record["lead_to_sale_gap_pp"] == 0.0
    assert clean(record["opportunity_rank"]) is None


def test_a_negative_difference_is_reported_unchanged_for_non_qualifying_dealers(
    transaction_connection, monkeypatch
):
    _uniform_region(transaction_connection)
    _patch_regional_pct(monkeypatch, -1e-6)
    record = db.to_records(db.get_dealer_funnel_scorecard(SAME_REGION[0], MONTH))[0]
    assert record["lead_to_sale_gap_pp"] == pytest.approx(-1e-6, abs=1e-9)
    assert record["lead_to_sale_gap_pp"] < 0


def test_opportunity_counts_are_network_wide_not_regional(transaction_connection):
    rows = _uniform_region(transaction_connection, {SAME_REGION[1]: 1})
    frame, expected = _run(OTHER_REGION_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["opportunity_dealers"] == len(opportunity_rows(rows))
    assert record["opportunity_dealers"] > len(
        [o for o in opportunity_rows(rows) if o["region"] == REGION]
    )


# ---------------------------------------------------------------------------
# Movement, prior month and calendar boundaries.
# ---------------------------------------------------------------------------


def test_prior_month_without_lead_rows_for_the_dealer_still_reports_the_month(
    transaction_connection,
):
    prior_rows = drop_leads(transaction_connection, base_rows(PRIOR), FIRST_ID, PRIOR)
    frame, expected = _run(FIRST_ID, base_rows(MONTH), prior_rows)
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["prior_month"] == PRIOR
    assert clean(record["prior_lead_to_sale_pct"]) is None
    assert clean(record["lead_to_sale_change_pp"]) is None
    assert clean(record["movement_rank"]) is None
    assert record["movement_dealers"] == len(IDS) - 1


def test_prior_rate_is_kept_when_only_the_current_month_makes_the_dealer_incomparable(
    transaction_connection,
):
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 0, 0, 0)
    frame, expected = _run(FIRST_ID, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["prior_lead_to_sale_pct"] is not None
    assert clean(record["lead_to_sale_change_pp"]) is None
    assert clean(record["movement_rank"]) is None


def test_signed_movement_ranks_decliners_first(transaction_connection):
    prior_rows = put(transaction_connection, base_rows(PRIOR), FIRST_ID, PRIOR, 100, 60)
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 100, 1, 10)
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["lead_to_sale_change_pp"] == pytest.approx(-59.0)
    assert record["movement_rank"] == 1


def test_unchanged_conversion_is_a_real_zero_movement(transaction_connection):
    prior_rows = put(transaction_connection, base_rows(PRIOR), FIRST_ID, PRIOR, 100, 7)
    rows = put(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, 100, 7, 10)
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["lead_to_sale_change_pp"] == 0.0
    assert record["movement_rank"] is not None


def test_both_months_exist_but_nobody_is_comparable_gives_zero_movement_dealers(
    transaction_connection,
):
    isolate(transaction_connection, MONTH, PRIOR)
    rows, prior_rows = blank_rows(MONTH), blank_rows(PRIOR)
    prior_rows = put(transaction_connection, prior_rows, FIRST_ID, PRIOR, 0, 0)
    rows = put(transaction_connection, rows, FIRST_ID, MONTH, 10, 2)
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["movement_dealers"] == 0
    assert record["prior_month"] == PRIOR
    assert clean(record["prior_lead_to_sale_pct"]) is None


def test_prior_month_absent_gives_null_movement_even_with_prior_sales_only(
    transaction_connection,
):
    month, prior = "2031-02", "2031-01"
    isolate(transaction_connection, month, prior)
    rows = put(transaction_connection, blank_rows(month), FIRST_ID, month, 10, 2)
    transaction_connection.execute(
        text("DELETE FROM leads_monthly WHERE month = :p"), {"p": prior}
    )
    transaction_connection.execute(
        text(
            "INSERT INTO sales_monthly (dealer_id, month, model, units_sold, "
            "avg_sale_price) SELECT :d, :p, model, 3, NULL FROM vehicle_models "
            "ORDER BY model LIMIT 1"
        ),
        {"d": FIRST_ID, "p": prior},
    )
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, month)
    assert_record(frame, expected_scorecard(FIRST_ID, rows, None))
    assert clean(db.to_records(frame)[0]["movement_dealers"]) is None


@pytest.mark.parametrize(
    ("month", "prior"),
    [
        ("2026-01", "2025-12"),
        ("2027-03", "2027-02"),
        ("2099-12", "2099-11"),
        ("0001-01", "0000-12"),
        ("0000-02", "0000-01"),
        ("0000-12", "0000-11"),
    ],
)
def test_preceding_calendar_month_boundaries(transaction_connection, month, prior):
    isolate(transaction_connection, month, prior)
    prior_rows = put(transaction_connection, blank_rows(prior), FIRST_ID, prior, 20, 2)
    rows = put(transaction_connection, blank_rows(month), FIRST_ID, month, 20, 6)
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, month)
    assert_record(frame, expected_scorecard(FIRST_ID, rows, prior_rows))
    record = db.to_records(frame)[0]
    assert record["prior_month"] == prior
    assert record["lead_to_sale_change_pp"] == pytest.approx(20.0)


def test_year_zero_january_has_no_representable_prior_and_is_not_an_error(
    transaction_connection,
):
    isolate(transaction_connection, "0000-01")
    rows = put(
        transaction_connection, blank_rows("0000-01"), FIRST_ID, "0000-01", 10, 2
    )
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, "0000-01")
    assert_record(frame, expected_scorecard(FIRST_ID, rows, None))
    record = db.to_records(frame)[0]
    assert clean(record["prior_month"]) is None
    assert clean(record["movement_dealers"]) is None


def test_year_zero_january_never_calls_the_movement_function(
    transaction_connection, monkeypatch
):
    isolate(transaction_connection, "0000-01")
    put(transaction_connection, blank_rows("0000-01"), FIRST_ID, "0000-01", 10, 2)
    calls = _record_calls(monkeypatch, COMPOSED)
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, "0000-01")
    assert "get_dealer_funnel_movement" not in [name for name, _ in calls]
    record = db.to_records(frame)[0]
    for field in FIELDS[-5:]:
        assert clean(record[field]) is None, field


def test_the_consistency_error_is_a_dedicated_runtime_error():
    assert issubclass(db.ScorecardConsistencyError, RuntimeError)
    assert not issubclass(
        db.ScorecardConsistencyError, (db.MonthNotFoundError, db.DealerNotFoundError)
    )


def test_year_zero_january_ignores_a_populated_december_of_year_zero(
    transaction_connection,
):
    isolate(transaction_connection, "0000-01", "0000-12")
    put(transaction_connection, blank_rows("0000-12"), FIRST_ID, "0000-12", 20, 2)
    rows = put(
        transaction_connection, blank_rows("0000-01"), FIRST_ID, "0000-01", 20, 6
    )
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, "0000-01")
    assert_record(frame, expected_scorecard(FIRST_ID, rows, None))
    assert clean(db.to_records(frame)[0]["prior_month"]) is None


def test_skipping_a_calendar_month_does_not_use_an_older_month(transaction_connection):
    month, gap_prior = "2032-03", "2032-01"
    isolate(transaction_connection, month, "2032-02")
    isolate(transaction_connection, gap_prior)
    put(transaction_connection, blank_rows(gap_prior), FIRST_ID, gap_prior, 10, 5)
    rows = put(transaction_connection, blank_rows(month), FIRST_ID, month, 10, 5)
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, month)
    assert_record(frame, expected_scorecard(FIRST_ID, rows, None))


# ---------------------------------------------------------------------------
# Precision.
# ---------------------------------------------------------------------------


def test_one_unit_difference_at_maximum_leads_is_not_flattened_to_zero(
    transaction_connection,
):
    prior_rows = put(
        transaction_connection, base_rows(PRIOR), FIRST_ID, PRIOR, MAX_INT, 1000
    )
    rows = put(
        transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, MAX_INT, 1001, 5
    )
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    change = db.to_records(frame)[0]["lead_to_sale_change_pp"]
    assert change > 0 and change == pytest.approx(100 / MAX_INT, rel=1e-9)


def test_sub_resolution_regional_gap_is_kept_for_a_qualifying_dealer(
    transaction_connection,
):
    below = SAME_REGION[0]
    units = {i: 1000 for i in SAME_REGION}
    units[below] = 999
    rows = base_rows(MONTH)
    for dealer_id in SAME_REGION:
        rows = put(
            transaction_connection, rows, dealer_id, MONTH, MAX_INT, units[dealer_id]
        )
    frame, expected = _run(below, rows, _prior_rows())
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert 0 < record["lead_to_sale_gap_pp"] < 1e-6
    assert record["opportunity_rank"] is not None


def test_a_month_where_nobody_has_defined_conversion_has_empty_populations(
    transaction_connection,
):
    isolate(transaction_connection, MONTH, PRIOR)
    rows, prior_rows = blank_rows(MONTH), blank_rows(PRIOR)
    for dealer_id in IDS:
        prior_rows = put(transaction_connection, prior_rows, dealer_id, PRIOR, 10, 1)
        rows = put(transaction_connection, rows, dealer_id, MONTH, 0, 0)
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    record = db.to_records(frame)[0]
    assert record["conversion_rank"] is None and record["ranked_dealers"] == 0
    assert record["opportunity_rank"] is None and record["opportunity_dealers"] == 0
    assert record["movement_rank"] is None and record["movement_dealers"] == 0
    assert clean(record["lead_to_sale_gap_pp"]) is None
    assert record["prior_lead_to_sale_pct"] is not None


def test_movement_below_float_resolution_of_the_rates_is_kept_exact(
    transaction_connection,
):
    """Recomputing from two serialized rates would collapse this to zero."""
    prior_rows = put(
        transaction_connection,
        base_rows(PRIOR),
        FIRST_ID,
        PRIOR,
        2147483646,
        2147483645,
    )
    rows = put(
        transaction_connection,
        base_rows(MONTH),
        FIRST_ID,
        MONTH,
        2147483647,
        2147483646,
    )
    frame, expected = _run(FIRST_ID, rows, prior_rows)
    assert_record(frame, expected)
    change = db.to_records(frame)[0]["lead_to_sale_change_pp"]
    assert 0 < change < 1e-16
    assert change == pytest.approx(
        float(expected["lead_to_sale_change_pp"]), rel=1e-12, abs=0.0
    )


# ---------------------------------------------------------------------------
# Composition architecture.
# ---------------------------------------------------------------------------


def _bound(function, args, kwargs):
    bound = inspect.signature(function).bind(*args, **kwargs)
    bound.apply_defaults()
    return dict(bound.arguments)


def _record_calls(monkeypatch, names):
    calls = []
    for name in names:
        original = getattr(db, name)

        def spy(*args, _name=name, _original=original, **kwargs):
            calls.append((_name, _bound(_original, args, kwargs)))
            return _original(*args, **kwargs)

        monkeypatch.setattr(db, name, spy)
    return calls


COMPOSED = (
    "get_dealer_funnel_history",
    "get_dealer_funnel_ranking",
    "get_dealer_funnel_opportunities",
    "get_dealer_funnel_movement",
    "get_regional_funnel_snapshot",
)


def test_delegates_to_the_existing_functions_with_unbounded_populations(monkeypatch):
    calls = _record_calls(monkeypatch, COMPOSED)
    frame = db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    assert_record(frame, real_expected(FIRST_ID, MONTH))
    names = [name for name, _ in calls]
    for population in (
        "get_dealer_funnel_ranking",
        "get_dealer_funnel_opportunities",
        "get_dealer_funnel_movement",
    ):
        assert names.count(population) == 1, population
        arguments = next(a for n, a in calls if n == population)
        assert arguments == {"month": MONTH, "limit": None, "min_leads": 0}
    assert names.count("get_regional_funnel_snapshot") == 1
    assert next(a for n, a in calls if n == "get_regional_funnel_snapshot") == {
        "month": MONTH
    }
    history = [a for n, a in calls if n == "get_dealer_funnel_history"]
    assert {"dealer_id": FIRST_ID, "start": MONTH, "end": MONTH} in history
    assert {"dealer_id": FIRST_ID, "start": PRIOR, "end": PRIOR} in history


def test_first_month_never_calls_the_movement_function(monkeypatch):
    calls = _record_calls(monkeypatch, COMPOSED)
    db.get_dealer_funnel_scorecard(FIRST_ID, FIRST_MONTH)
    assert "get_dealer_funnel_movement" not in [name for name, _ in calls]


@pytest.mark.parametrize(
    "target",
    [
        "get_dealer_funnel_ranking",
        "get_dealer_funnel_opportunities",
        "get_dealer_funnel_movement",
        "get_regional_funnel_snapshot",
    ],
)
@pytest.mark.parametrize(
    "failure", [db.MonthNotFoundError("gone"), db.DealerNotFoundError("gone")]
)
def test_not_found_from_a_composed_call_becomes_an_internal_error(
    monkeypatch, target, failure
):
    def failing(*args, **kwargs):
        raise failure

    monkeypatch.setattr(db, target, failing)
    with pytest.raises(db.ScorecardConsistencyError) as error:
        db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    assert isinstance(error.value, RuntimeError)
    assert not isinstance(error.value, (db.MonthNotFoundError, db.DealerNotFoundError))
    assert error.value.__cause__ is failure


@pytest.mark.parametrize("target", COMPOSED)
def test_other_failures_propagate_unchanged(monkeypatch, target):
    boom = ZeroDivisionError("boom")

    def failing(*args, **kwargs):
        raise boom

    monkeypatch.setattr(db, target, failing)
    with pytest.raises(ZeroDivisionError) as error:
        db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    assert error.value is boom


@pytest.mark.parametrize("stage", ["current", "prior"])
@pytest.mark.parametrize(
    "failure", [db.MonthNotFoundError("gone"), db.DealerNotFoundError("gone")]
)
def test_contradicting_history_reads_become_consistency_errors(
    monkeypatch, stage, failure
):
    original = db.get_dealer_funnel_history
    failing_start = MONTH if stage == "current" else PRIOR

    def flaky(dealer_id, start=None, end=None):
        if start == failing_start:
            raise failure
        return original(dealer_id, start=start, end=end)

    monkeypatch.setattr(db, "get_dealer_funnel_history", flaky)
    with pytest.raises(db.ScorecardConsistencyError) as error:
        db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    assert error.value.__cause__ is failure


QUALIFYING_ID = opportunity_rows(base_rows(MONTH))[0]["dealer_id"]


@pytest.mark.parametrize("target", COMPOSED)
def test_duplicate_component_rows_are_a_consistency_error(monkeypatch, target):
    original = getattr(db, target)

    def duplicated(*args, **kwargs):
        frame = original(*args, **kwargs)
        return pd.concat([frame, frame], ignore_index=True)

    monkeypatch.setattr(db, target, duplicated)
    with pytest.raises(db.ScorecardConsistencyError):
        db.get_dealer_funnel_scorecard(QUALIFYING_ID, MONTH)


def test_result_is_a_fresh_dataframe_on_every_call():
    first = db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    second = db.get_dealer_funnel_scorecard(FIRST_ID, MONTH)
    assert first is not second
    first.loc[0, "leads"] = -1
    assert db.get_dealer_funnel_scorecard(FIRST_ID, MONTH).loc[0, "leads"] != -1
    assert second.loc[0, "leads"] != -1
