"""Day 37B RED tests for the dealer action plan database composition.

Purpose:
    Pin the frozen Day 37 contract for ``db.get_dealer_funnel_actions(dealer_id,
    month)`` and ``db.ActionPlanConsistencyError`` before any implementation
    exists: domain precedence, delegation, consistency checks C1-C12 in their
    execution order, count normalization, scorecard and status parity,
    precision pass-through, display values, data shapes and read-only
    behaviour (contract IDs B1-B13).

Contract:
    The function composes two reads, ``get_dealer_funnel_scorecard`` and then
    ``get_regional_funnel_snapshot``, runs consistency checks C1-C8, calls
    ``build_action_plan`` exactly once, runs C9-C12 against the engine's own
    output, attaches display values copied from the reads and returns a
    nested dict (13 top-level fields, two 6-field stage items, 0-5 13-field
    actions). Every contradiction raises ``ActionPlanConsistencyError``
    (a ``RuntimeError``); errors of the scorecard read propagate unchanged.
    The database layer never recomputes a Day 34-36 value or a business rule.

Rules:
    The new names are resolved inside each test through ``under_test()`` so
    collection succeeds while they are missing; every test then fails on its
    own with ``AttributeError: module 'db' has no attribute
    'get_dealer_funnel_actions'``. Parametrize values are plain strings,
    ints and stdlib or numpy scalars. Spies patch the names ``db`` looks up at
    call time (``db.get_dealer_funnel_scorecard``,
    ``db.get_regional_funnel_snapshot``, ``db.build_action_plan``).

    Review decisions pinned here (see the review document):
    * each ``ActionPlanConsistencyError`` message names its check as a
      whole word ``C1`` ... ``C12``, so check order (B3) is observable;
    * the returned dict is JSON-native: enum values are plain ``str``,
      sequences are ``list``, numbers are ``int``/``float`` or ``None``;
      key sets are exact, key order is not pinned (the models own it);
    * a C9 error chains the engine's ``TypeError``/``ValueError`` as its
      ``__cause__``;
    * Revision 2 (amendment to confirm): C8 also requires a non-null
      ``prior_lead_to_sale_pct`` to be >= 0 (``-0.0`` counts as zero).

How to run:
    python -m pytest tests/test_db_actions.py -q
"""

import importlib
import math
import re
from decimal import Decimal
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text
from test_dealer_funnel_movement import IDS, MONTH, PRIOR, set_counts
from test_dealer_funnel_opportunities import DEALERS, MONTHS, base_rows

import db

M = 2**31 - 1
FIRST_MONTH = MONTHS[0]
FIRST_ID = IDS[0]
ABSENT_MONTH = "2030-01"
UNKNOWN_ID = 999_999
REGION = DEALERS[FIRST_ID]["region"]
SAME_REGION = [i for i in IDS if DEALERS[i]["region"] == REGION]
OTHER_SAME_REGION = next(i for i in SAME_REGION if i != FIRST_ID)
SEEDED_MONTHS = [FIRST_MONTH, MONTH]

TOP_FIELDS = [
    "dealer_id",
    "dealer_name",
    "region",
    "month",
    "conversion_status",
    "lead_to_sale_pct",
    "regional_lead_to_sale_pct",
    "estimated_opportunity_units",
    "prior_lead_to_sale_pct",
    "lead_to_sale_change_pp",
    "stage_diagnosis",
    "stages",
    "actions",
]
STAGE_FIELDS = [
    "stage",
    "dealer_rate_pct",
    "regional_rate_pct",
    "relative_rate",
    "assessment",
    "reason",
]
ACTION_FIELDS = [
    "sequence",
    "code",
    "category",
    "stage",
    "title",
    "investigation_prompt",
    "dealer_value",
    "comparison_value",
    "comparison_basis",
    "missing_fields",
    "scenario_units",
    "scenario_status",
    "scenario_reason",
]
SHARED_FIELDS = [
    "dealer_id",
    "dealer_name",
    "region",
    "month",
    "lead_to_sale_pct",
    "regional_lead_to_sale_pct",
    "estimated_opportunity_units",
    "prior_lead_to_sale_pct",
    "lead_to_sale_change_pp",
]
SCORECARD_FIELDS = [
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
SNAPSHOT_FIELDS = [
    "region",
    "leads",
    "test_drives",
    "units_sold",
    "test_drive_rate_pct",
    "drive_to_sale_pct",
    "lead_to_sale_pct",
]
TABLES = [
    "dealers",
    "vehicle_models",
    "sales_monthly",
    "dealer_targets",
    "leads_monthly",
    "inventory_snapshot",
]


def under_test():
    """Resolve the new names at call time (deferred, so collection succeeds)."""
    return db.get_dealer_funnel_actions, db.ActionPlanConsistencyError


def engine_module():
    return importlib.import_module("actions")


# ---------------------------------------------------------------------------
# Stubbed reads: a consistent scorecard and snapshot built from counts.
# ---------------------------------------------------------------------------

STUB_ID = 7
STUB_NAME = "Example Motors"
STUB_REGION = "North"
STUB_MONTH = "2025-06"
STUB_PRIOR = "2025-05"
OTHER_ROW = {
    "region": "South",
    "leads": 500,
    "test_drives": 100,
    "units_sold": 50,
    "test_drive_rate_pct": 20.0,
    "drive_to_sale_pct": 50.0,
    "lead_to_sale_pct": 10.0,
}
WORKED_DEALER = (100, 20, 4)
WORKED_REGION = (1000, 300, 150)


def pct(numerator, denominator):
    """Display value of an exact percentage, or None where it is undefined."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return float(Fraction(100 * numerator, denominator))


def is_below(dealer, region):
    leads, _, units = dealer
    regional_leads, _, regional_units = region
    values = (leads, units, regional_leads, regional_units)
    if any(value is None for value in values) or leads == 0 or regional_leads == 0:
        return False
    return units * regional_leads < regional_units * leads


def scorecard_record(
    dealer=WORKED_DEALER,
    region=WORKED_REGION,
    change=-1.0,
    prior_rate=5.0,
    prior=True,
    month=STUB_MONTH,
    prior_month=STUB_PRIOR,
):
    """A Day 36-shaped record whose displayed values match the counts."""
    leads, drives, units = dealer
    regional_leads, _, regional_units = region
    own = pct(units, leads)
    regional = pct(regional_units, regional_leads)
    below = is_below(dealer, region)
    opportunity = (
        float(Fraction(leads * regional_units - units * regional_leads, regional_leads))
        if below
        else None
    )
    gap = None
    if own is not None and regional is not None:
        gap = regional - own if below else min(0.0, regional - own)
    if not prior:
        change = prior_rate = None
    return {
        "dealer_id": STUB_ID,
        "dealer_name": STUB_NAME,
        "region": STUB_REGION,
        "month": month,
        "leads": leads,
        "test_drives": drives,
        "units_sold": units,
        "test_drive_rate_pct": pct(drives, leads),
        "drive_to_sale_pct": pct(units, drives),
        "lead_to_sale_pct": own,
        "conversion_rank": 5 if own is not None else None,
        "ranked_dealers": 40,
        "regional_lead_to_sale_pct": regional,
        "lead_to_sale_gap_pp": gap,
        "estimated_opportunity_units": opportunity,
        "opportunity_rank": 3 if below else None,
        "opportunity_dealers": 20,
        "prior_month": prior_month if prior else None,
        "prior_lead_to_sale_pct": prior_rate,
        "lead_to_sale_change_pp": change,
        "movement_rank": 2 if change is not None else None,
        "movement_dealers": 39 if prior else None,
    }


def region_row(region=WORKED_REGION, name=STUB_REGION):
    leads, drives, units = region
    return {
        "region": name,
        "leads": leads,
        "test_drives": drives,
        "units_sold": units,
        "test_drive_rate_pct": pct(drives, leads),
        "drive_to_sale_pct": pct(units, drives),
        "lead_to_sale_pct": pct(units, leads),
    }


def scorecard_frame(record):
    return pd.DataFrame([record], columns=SCORECARD_FIELDS, dtype=object)


def snapshot_frame(rows, dtype=None):
    return pd.DataFrame(rows, columns=SNAPSHOT_FIELDS, dtype=dtype)


class Calls:
    def __init__(self):
        self.scorecard = []
        self.snapshot = []
        self.engine = []


def stub(
    monkeypatch,
    record=None,
    rows=None,
    *,
    scorecard=None,
    snapshot=None,
    scorecard_error=None,
    snapshot_error=None,
    engine=None,
):
    """Replace both reads and spy on the engine; the database is forbidden."""
    calls = Calls()
    if scorecard is None:
        scorecard = scorecard_frame(
            record if record is not None else scorecard_record()
        )
    if snapshot is None:
        snapshot = snapshot_frame(
            rows if rows is not None else [region_row(), dict(OTHER_ROW)]
        )

    def fake_scorecard(dealer_id, month):
        calls.scorecard.append((dealer_id, month))
        if scorecard_error is not None:
            raise scorecard_error
        return scorecard.copy()

    def fake_snapshot(month):
        calls.snapshot.append(month)
        if snapshot_error is not None:
            raise snapshot_error
        return snapshot.copy()

    real_engine = engine_module().build_action_plan

    def spy_engine(inputs):
        calls.engine.append(inputs)
        return (engine or real_engine)(inputs)

    def forbidden(*args, **kwargs):
        pytest.fail("database accessed although both reads are stubbed")

    monkeypatch.setattr(db, "get_dealer_funnel_scorecard", fake_scorecard)
    monkeypatch.setattr(db, "get_regional_funnel_snapshot", fake_snapshot)
    monkeypatch.setattr(db, "build_action_plan", spy_engine)
    monkeypatch.setattr(db, "get_engine", forbidden)
    return calls


def run_stub(monkeypatch, record=None, rows=None, month=STUB_MONTH, **kwargs):
    function, _ = under_test()
    calls = stub(monkeypatch, record, rows, **kwargs)
    return function(STUB_ID, month), calls


def expect_check(monkeypatch, check, record=None, rows=None, month=STUB_MONTH, **kw):
    """The call raises ActionPlanConsistencyError naming ``check``."""
    function, error = under_test()
    calls = stub(monkeypatch, record, rows, **kw)
    with pytest.raises(error) as info:
        function(STUB_ID, month)
    message = str(info.value)
    assert re.search(rf"\b{check}\b", message), message
    for other in range(1, 13):
        if f"C{other}" != check:
            assert not re.search(rf"\bC{other}\b", message), message
    assert not isinstance(
        info.value,
        (db.MonthNotFoundError, db.DealerNotFoundError, db.ScorecardConsistencyError),
    )
    return info.value, calls


def with_values(record=None, **overrides):
    result = dict(record if record is not None else scorecard_record())
    result.update(overrides)
    return result


# ---------------------------------------------------------------------------
# Oracle: the engine decides, the reads display (db.py repeats no rule).
# ---------------------------------------------------------------------------


def as_count(value):
    return None if value is None else int(value)


def expected_plan(record, regional):
    """Expected dict for consistent reads, using the 37A engine as authority."""
    module = engine_module()
    plan = module.build_action_plan(
        module.ActionInputs(
            dealer=module.FunnelCounts(
                leads=as_count(record["leads"]),
                test_drives=as_count(record["test_drives"]),
                units_sold=as_count(record["units_sold"]),
            ),
            region=module.FunnelCounts(
                leads=as_count(regional["leads"]),
                test_drives=as_count(regional["test_drives"]),
                units_sold=as_count(regional["units_sold"]),
            ),
            lead_to_sale_change_pp=record["lead_to_sale_change_pp"],
        )
    )
    display = {
        "test_drive": ("test_drive_rate_pct", "test_drive_rate_pct"),
        "sale": ("drive_to_sale_pct", "drive_to_sale_pct"),
    }
    stages = []
    for item in plan.stages:
        own, theirs = display[item.stage.value]
        stages.append(
            {
                "stage": item.stage.value,
                "dealer_rate_pct": record[own],
                "regional_rate_pct": regional[theirs],
                "relative_rate": (
                    None if item.relative_rate is None else float(item.relative_rate)
                ),
                "assessment": item.assessment.value,
                "reason": None if item.reason is None else item.reason.value,
            }
        )
    evidence = {
        "DATA_REPORTING_CHECK": (None, None, None),
        "LEAD_ACTIVITY_CHECK": (None, None, None),
        "TEST_DRIVE_CONVERSION_REVIEW": (
            record["test_drive_rate_pct"],
            regional["test_drive_rate_pct"],
            "regional_rate",
        ),
        "SALE_CONVERSION_REVIEW": (
            record["drive_to_sale_pct"],
            regional["drive_to_sale_pct"],
            "regional_rate",
        ),
        "CONVERSION_DECLINE_REVIEW": (
            record["lead_to_sale_pct"],
            record["prior_lead_to_sale_pct"],
            "prior_month_rate",
        ),
    }
    actions = []
    for item in plan.actions:
        dealer_value, comparison_value, basis = evidence[item.code.value]
        actions.append(
            {
                "sequence": item.sequence,
                "code": item.code.value,
                "category": item.category.value,
                "stage": None if item.stage is None else item.stage.value,
                "title": item.title,
                "investigation_prompt": item.investigation_prompt,
                "dealer_value": dealer_value,
                "comparison_value": comparison_value,
                "comparison_basis": basis,
                "missing_fields": list(item.missing_fields),
                "scenario_units": (
                    None if item.scenario_units is None else float(item.scenario_units)
                ),
                "scenario_status": item.scenario_status.value,
                "scenario_reason": (
                    None if item.scenario_reason is None else item.scenario_reason.value
                ),
            }
        )
    return {
        "dealer_id": record["dealer_id"],
        "dealer_name": record["dealer_name"],
        "region": record["region"],
        "month": record["month"],
        "conversion_status": plan.conversion_status.value,
        "lead_to_sale_pct": record["lead_to_sale_pct"],
        "regional_lead_to_sale_pct": record["regional_lead_to_sale_pct"],
        "estimated_opportunity_units": record["estimated_opportunity_units"],
        "prior_lead_to_sale_pct": record["prior_lead_to_sale_pct"],
        "lead_to_sale_change_pp": record["lead_to_sale_change_pp"],
        "stage_diagnosis": (
            None if plan.stage_diagnosis is None else plan.stage_diagnosis.value
        ),
        "stages": stages,
        "actions": actions,
    }


def assert_json_native(plan):
    """Exact key sets and JSON-native value types at every level."""
    assert isinstance(plan, dict)
    assert set(plan) == set(TOP_FIELDS) and len(plan) == len(TOP_FIELDS)
    assert type(plan["dealer_id"]) is int
    for field in ("dealer_name", "region", "month", "conversion_status"):
        assert type(plan[field]) is str, field
    assert plan["stage_diagnosis"] is None or type(plan["stage_diagnosis"]) is str
    for field in SHARED_FIELDS[4:]:
        assert plan[field] is None or type(plan[field]) is float, field
    assert type(plan["stages"]) is list and len(plan["stages"]) == 2
    assert [item["stage"] for item in plan["stages"]] == ["test_drive", "sale"]
    for item in plan["stages"]:
        assert type(item) is dict and set(item) == set(STAGE_FIELDS)
        for field in ("stage", "assessment"):
            assert type(item[field]) is str
        assert item["reason"] is None or type(item["reason"]) is str
        for field in ("dealer_rate_pct", "regional_rate_pct", "relative_rate"):
            assert item[field] is None or type(item[field]) is float, field
        assert (item["reason"] is None) == (item["assessment"] != "not_assessable")
    assert type(plan["actions"]) is list and len(plan["actions"]) <= 5
    for position, item in enumerate(plan["actions"], start=1):
        assert type(item) is dict and set(item) == set(ACTION_FIELDS)
        assert type(item["sequence"]) is int and item["sequence"] == position
        for field in (
            "code",
            "category",
            "title",
            "investigation_prompt",
            "scenario_status",
        ):
            assert type(item[field]) is str, field
        for field in ("stage", "comparison_basis", "scenario_reason"):
            assert item[field] is None or type(item[field]) is str, field
        for field in ("dealer_value", "comparison_value", "scenario_units"):
            assert item[field] is None or type(item[field]) is float, field
        assert type(item["missing_fields"]) is list
        assert all(type(name) is str for name in item["missing_fields"])
        assert (item["scenario_units"] is None) == (
            item["scenario_status"] != "estimated"
        )
        assert (item["scenario_reason"] is None) == (
            item["scenario_status"] != "undefined"
        )
    codes = [item["code"] for item in plan["actions"]]
    assert len(codes) == len(set(codes))
    for value in _floats(plan):
        assert math.isfinite(value)


def _floats(value):
    if isinstance(value, float):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _floats(item)
    elif isinstance(value, list):
        for item in value:
            yield from _floats(item)


def codes(plan):
    return [item["code"] for item in plan["actions"]]


def stage(plan, name):
    return next(item for item in plan["stages"] if item["stage"] == name)


def action(plan, code):
    matches = [item for item in plan["actions"] if item["code"] == code]
    assert len(matches) == 1, codes(plan)
    return matches[0]


# ---------------------------------------------------------------------------
# Database fixtures (rolled-back transactions, as on Day 36).
# ---------------------------------------------------------------------------


def table_hashes(connection):
    hashes = {}
    for table in TABLES:
        hashes[table] = connection.execute(
            text(
                f"SELECT md5(COALESCE(string_agg(t::text, '|' ORDER BY t::text), '')) "
                f"FROM {table} t"
            )
        ).scalar_one()
    return hashes


@pytest.fixture(scope="module", autouse=True)
def initial_hashes():
    with db.get_engine().connect() as connection:
        return table_hashes(connection)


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


def delete_leads(connection, dealer_id, month=MONTH):
    connection.execute(
        text("DELETE FROM leads_monthly WHERE dealer_id = :d AND month = :m"),
        {"d": dealer_id, "m": month},
    )


def delete_sales(connection, dealer_id, month=MONTH):
    connection.execute(
        text("DELETE FROM sales_monthly WHERE dealer_id = :d AND month = :m"),
        {"d": dealer_id, "m": month},
    )


def real_reads(dealer_id, month):
    record = db.to_records(db.get_dealer_funnel_scorecard(dealer_id, month))[0]
    regional = next(
        row
        for row in db.to_records(db.get_regional_funnel_snapshot(month))
        if row["region"] == record["region"]
    )
    return record, regional


def composed(dealer_id=FIRST_ID, month=MONTH):
    """Run the function and check it against the oracle built from the reads."""
    function, _ = under_test()
    plan = function(dealer_id, month)
    record, regional = real_reads(dealer_id, month)
    assert_json_native(plan)
    assert plan == expected_plan(record, regional)
    return plan, record


def with_decline(record, expected_codes):
    change = record["lead_to_sale_change_pp"]
    if change is not None and change < 0:
        return expected_codes + ["CONVERSION_DECLINE_REVIEW"]
    return expected_codes


class Seeded:
    """Reads for every dealer in two seeded months; plans are composed lazily.

    The fixture itself never touches the new function, so in RED each test
    fails on its own instead of erroring in a shared fixture.
    """

    def __init__(self):
        self.reads = {}
        self.plans = {}
        for month in SEEDED_MONTHS:
            snapshot = db.to_records(db.get_regional_funnel_snapshot(month))
            for dealer_id in IDS:
                frame = db.get_dealer_funnel_scorecard(dealer_id, month)
                record = db.to_records(frame)[0]
                regional = next(r for r in snapshot if r["region"] == record["region"])
                self.reads[(dealer_id, month)] = (record, regional)

    def __getitem__(self, key):
        function, _ = under_test()
        if key not in self.plans:
            self.plans[key] = function(*key)
        record, regional = self.reads[key]
        return self.plans[key], record, regional


@pytest.fixture(scope="module")
def seeded():
    return Seeded()


# ---------------------------------------------------------------------------
# B1: domain precedence (real database).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "month", ["2026-13", "2026-1", "26-09", " 2026-09", None, 202609]
)
def test_b1_malformed_month_is_rejected_before_the_database(
    month, forbid_database_access
):
    function, _ = under_test()
    with pytest.raises(db.InvalidMonthError):
        function(FIRST_ID, month)


def test_b1_malformed_month_wins_over_an_unknown_dealer(forbid_database_access):
    function, _ = under_test()
    with pytest.raises(db.InvalidMonthError):
        function(UNKNOWN_ID, "2026-13")


def test_b1_unknown_dealer_wins_over_an_absent_month():
    function, _ = under_test()
    with pytest.raises(db.DealerNotFoundError):
        function(UNKNOWN_ID, ABSENT_MONTH)


def test_b1_unknown_dealer_in_an_existing_month():
    function, _ = under_test()
    with pytest.raises(db.DealerNotFoundError):
        function(UNKNOWN_ID, MONTH)


@pytest.mark.parametrize("month", [ABSENT_MONTH, "2024-09"])
def test_b1_known_dealer_with_absent_month_raises_month_not_found(month):
    function, _ = under_test()
    with pytest.raises(db.MonthNotFoundError):
        function(FIRST_ID, month)


@pytest.mark.parametrize(
    "dealer_id, month",
    [
        (FIRST_ID, MONTH),
        (FIRST_ID, FIRST_MONTH),
        (UNKNOWN_ID, MONTH),
        (FIRST_ID, ABSENT_MONTH),
        (UNKNOWN_ID, ABSENT_MONTH),
        (FIRST_ID, "2026-13"),
        (UNKNOWN_ID, "bad"),
    ],
)
def test_b1_outcome_parity_with_the_scorecard(dealer_id, month):
    function, _ = under_test()

    def outcome(call):
        try:
            call(dealer_id, month)
        except Exception as error:  # noqa: BLE001 - compare error types
            return type(error)
        return None

    assert outcome(function) is outcome(db.get_dealer_funnel_scorecard)


# ---------------------------------------------------------------------------
# B2: delegation counts.
# ---------------------------------------------------------------------------


def test_b2_success_calls_each_read_and_the_engine_exactly_once(monkeypatch):
    plan, calls = run_stub(monkeypatch)
    assert calls.scorecard == [(STUB_ID, STUB_MONTH)]
    assert calls.snapshot == [STUB_MONTH]
    assert len(calls.engine) == 1
    assert plan["actions"]


@pytest.mark.parametrize(
    "error_name",
    [
        "DealerNotFoundError",
        "MonthNotFoundError",
        "InvalidMonthError",
        "ScorecardConsistencyError",
    ],
)
def test_b2_scorecard_errors_propagate_unchanged_and_stop_composition(
    monkeypatch, error_name
):
    function, _ = under_test()
    error = getattr(db, error_name)("from the scorecard")
    calls = stub(monkeypatch, scorecard_error=error)
    with pytest.raises(type(error)) as info:
        function(STUB_ID, STUB_MONTH)
    assert info.value is error
    assert calls.scorecard == [(STUB_ID, STUB_MONTH)]
    assert calls.snapshot == []
    assert calls.engine == []


@pytest.mark.parametrize(
    "check, kwargs",
    [
        ("C1", {"scorecard": scorecard_frame(scorecard_record()).iloc[0:0]}),
        ("C2", {"record": with_values(dealer_id=STUB_ID + 1)}),
    ],
)
def test_b2_scorecard_contradictions_never_read_the_snapshot(
    monkeypatch, check, kwargs
):
    _, calls = expect_check(monkeypatch, check, **kwargs)
    assert calls.snapshot == []
    assert calls.engine == []


def _failure_cases():
    """One failing input per check from C3 to C12 (keyword arguments)."""
    return {
        "C3": {"snapshot_error": db.MonthNotFoundError("gone")},
        "C4": {"rows": [dict(OTHER_ROW)]},
        "C5": {"record": with_values(leads=-1)},
        "C6": {"record": with_values(prior_lead_to_sale_pct=math.inf)},
        "C7": {"record": with_values(regional_lead_to_sale_pct=15.5)},
        "C8": {"record": with_values(movement_rank=0)},
        "C9": {"record": with_values(test_drives=None)},
        "C10": {"record": with_values(test_drive_rate_pct=None)},
        "C11": {"record": with_values(test_drive_rate_pct=21.0)},
        "C12": {"record": with_values(opportunity_rank=0)},
    }


@pytest.mark.parametrize("check", ["C3", "C4", "C5", "C6", "C7", "C8"])
def test_b2_failures_through_c8_never_call_the_engine(monkeypatch, check):
    _, calls = expect_check(monkeypatch, check, **_failure_cases()[check])
    assert calls.scorecard == [(STUB_ID, STUB_MONTH)]
    assert calls.snapshot == [STUB_MONTH]
    assert calls.engine == []


@pytest.mark.parametrize("check", ["C9", "C10", "C11", "C12"])
def test_b2_failures_from_c9_call_the_engine_exactly_once(monkeypatch, check):
    _, calls = expect_check(monkeypatch, check, **_failure_cases()[check])
    assert len(calls.engine) == 1


def test_b2_engine_receives_normalized_counts_and_the_scorecard_change(monkeypatch):
    record = scorecard_record()
    _, calls = run_stub(monkeypatch, record)
    module = engine_module()
    (inputs,) = calls.engine
    assert inputs == module.ActionInputs(
        dealer=module.FunnelCounts(leads=100, test_drives=20, units_sold=4),
        region=module.FunnelCounts(leads=1000, test_drives=300, units_sold=150),
        lead_to_sale_change_pp=-1.0,
    )
    assert inputs.lead_to_sale_change_pp is record["lead_to_sale_change_pp"]


def test_b2_no_direct_calls_to_history_ranking_opportunities_or_movement(
    monkeypatch,
):
    counts = {}

    def counting(name):
        def call(*args, **kwargs):
            counts[name] = counts.get(name, 0) + 1
            pytest.fail(f"{name} called directly")

        return call

    names = [
        "get_dealer_funnel_history",
        "get_dealer_funnel_ranking",
        "get_dealer_funnel_opportunities",
        "get_dealer_funnel_movement",
    ]
    for name in names:
        monkeypatch.setattr(db, name, counting(name))
    _, calls = run_stub(monkeypatch)
    assert counts == {}
    assert len(calls.scorecard) == len(calls.snapshot) == len(calls.engine) == 1


def test_b2_real_reads_are_each_called_once_with_the_request(monkeypatch):
    function, _ = under_test()
    seen = {"scorecard": [], "snapshot": []}
    inside = []
    real_scorecard = db.get_dealer_funnel_scorecard
    real_snapshot = db.get_regional_funnel_snapshot

    def scorecard_spy(dealer_id, month):
        seen["scorecard"].append((dealer_id, month))
        inside.append(True)
        try:
            return real_scorecard(dealer_id, month)
        finally:
            inside.pop()

    def snapshot_spy(month):
        # The Day 36 scorecard reads the snapshot itself; count only the
        # action plan's own read.
        if not inside:
            seen["snapshot"].append(month)
        return real_snapshot(month)

    monkeypatch.setattr(db, "get_dealer_funnel_scorecard", scorecard_spy)
    monkeypatch.setattr(db, "get_regional_funnel_snapshot", snapshot_spy)
    function(FIRST_ID, MONTH)
    assert seen == {"scorecard": [(FIRST_ID, MONTH)], "snapshot": [MONTH]}


# ---------------------------------------------------------------------------
# B3: check order, one pair per adjacent check (first failure wins).
# ---------------------------------------------------------------------------


def test_b3_c1_before_c2(monkeypatch):
    two_wrong = pd.concat(
        [scorecard_frame(with_values(dealer_id=STUB_ID + 1))] * 2, ignore_index=True
    )
    _, calls = expect_check(monkeypatch, "C1", scorecard=two_wrong)
    assert calls.snapshot == []


def test_b3_c2_before_c3(monkeypatch):
    _, calls = expect_check(
        monkeypatch,
        "C2",
        record=with_values(month=STUB_PRIOR),
        snapshot_error=db.MonthNotFoundError("gone"),
    )
    assert calls.snapshot == []


@pytest.mark.parametrize("error_name", ["MonthNotFoundError", "DealerNotFoundError"])
def test_b3_c3_before_c4(monkeypatch, error_name):
    _, calls = expect_check(
        monkeypatch,
        "C3",
        snapshot_error=getattr(db, error_name)("gone"),
        snapshot=snapshot_frame([dict(OTHER_ROW)]),
    )
    assert calls.snapshot == [STUB_MONTH]


def test_b3_c4_before_c5(monkeypatch):
    expect_check(
        monkeypatch, "C4", record=with_values(leads=True), rows=[dict(OTHER_ROW)]
    )


def test_b3_c5_before_c6(monkeypatch):
    expect_check(
        monkeypatch,
        "C5",
        record=with_values(units_sold=-4, test_drive_rate_pct=math.inf),
    )


def test_b3_c6_before_c7(monkeypatch):
    rows = [dict(region_row(), lead_to_sale_pct=math.inf), dict(OTHER_ROW)]
    expect_check(monkeypatch, "C6", rows=rows)


def test_b3_c7_before_c8(monkeypatch):
    expect_check(
        monkeypatch,
        "C7",
        record=with_values(regional_lead_to_sale_pct=15.5, movement_rank=0),
    )


def test_b3_c8_before_the_engine_and_c9(monkeypatch):
    _, calls = expect_check(
        monkeypatch,
        "C8",
        record=with_values(movement_rank=0, test_drives=None),
    )
    assert calls.engine == []


def test_b3_c9_stops_c10_to_c12(monkeypatch):
    record = with_values(
        test_drives=None,
        test_drive_rate_pct=99.0,
        opportunity_rank=0,
    )
    _, calls = expect_check(monkeypatch, "C9", record=record)
    assert len(calls.engine) == 1


def test_b3_c10_before_c11(monkeypatch):
    expect_check(
        monkeypatch,
        "C10",
        record=with_values(test_drive_rate_pct=None, drive_to_sale_pct=21.0),
    )


def test_b3_c11_before_c12(monkeypatch):
    expect_check(
        monkeypatch,
        "C11",
        record=with_values(drive_to_sale_pct=21.0, opportunity_rank=0),
    )


# ---------------------------------------------------------------------------
# B4: count normalization (C5).
# ---------------------------------------------------------------------------


def _engine_counts(calls):
    (inputs,) = calls.engine
    return inputs.dealer, inputs.region


@pytest.mark.parametrize("value", [None, pd.NA, float("nan"), np.float64("nan")])
@pytest.mark.parametrize("side", ["dealer", "region"])
def test_b4_missing_markers_become_none(monkeypatch, value, side):
    if side == "dealer":
        record = scorecard_record(dealer=(100, 20, None), change=None)
        record["units_sold"] = value
        _, calls = run_stub(monkeypatch, record)
        dealer, _ = _engine_counts(calls)
        assert dealer.units_sold is None
    else:
        row = region_row((1000, 300, None))
        row["units_sold"] = value
        record = scorecard_record(region=(1000, 300, None))
        _, calls = run_stub(
            monkeypatch,
            record,
            snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
        )
        _, region = _engine_counts(calls)
        assert region.units_sold is None


REJECTED_COUNTS = [
    True,
    False,
    np.bool_(True),
    -1,
    np.int64(-1),
    2.5,
    -2.0,
    math.inf,
    float("-inf"),
    float(2**53 + 2),
    Decimal("3.5"),
    Decimal(-3),
    Decimal("Infinity"),
    "3",
    b"3",
    Fraction(3),
    [3],
]


@pytest.mark.parametrize(
    "value", REJECTED_COUNTS, ids=[repr(value) for value in REJECTED_COUNTS]
)
@pytest.mark.parametrize("side", ["dealer", "region"])
def test_b4_invalid_counts_are_rejected_by_c5(monkeypatch, value, side):
    if side == "dealer":
        expect_check(monkeypatch, "C5", record=with_values(leads=value))
    else:
        row = dict(region_row(), leads=value)
        expect_check(
            monkeypatch,
            "C5",
            snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
        )


@pytest.mark.parametrize("field", ["leads", "test_drives", "units_sold"])
def test_b4_dealer_decimal_nan_is_rejected_not_treated_as_missing(monkeypatch, field):
    # C5: a Decimal is accepted only if finite. Scorecard counts are not
    # routed through to_records by the contract, so Decimal("NaN") must be
    # rejected rather than normalized to None (D4 condition).
    expect_check(monkeypatch, "C5", record=with_values(**{field: Decimal("NaN")}))


ACCEPTED_COUNTS = [
    (2, 2),
    (2.0, 2),
    (np.float64(2.0), 2),
    (np.int64(2), 2),
    (np.int32(2), 2),
    (Decimal(2), 2),
    (Decimal("2.000"), 2),
    (0.0, 0),
]


@pytest.mark.parametrize(
    "raw, count", ACCEPTED_COUNTS, ids=[repr(raw) for raw, _ in ACCEPTED_COUNTS]
)
def test_b4_integral_values_become_exact_python_ints_for_the_dealer(
    monkeypatch, raw, count
):
    record = scorecard_record(dealer=(100, 20, count))
    record["units_sold"] = raw
    _, calls = run_stub(monkeypatch, record)
    dealer, _ = _engine_counts(calls)
    assert dealer.units_sold == count and type(dealer.units_sold) is int


@pytest.mark.parametrize(
    "raw, count", ACCEPTED_COUNTS, ids=[repr(raw) for raw, _ in ACCEPTED_COUNTS]
)
def test_b4_integral_values_become_exact_python_ints_for_the_region(
    monkeypatch, raw, count
):
    region = (1000, 300, count)
    row = dict(region_row(region), units_sold=raw)
    _, calls = run_stub(
        monkeypatch,
        scorecard_record(region=region),
        snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
    )
    _, regional = _engine_counts(calls)
    assert regional.units_sold == count and type(regional.units_sold) is int


@pytest.mark.parametrize(
    "raw, count",
    [
        (float(2**53), 2**53),
        (np.int64(2**62), 2**62),
        (np.uint64(2**63), 2**63),
        (Decimal(2**70), 2**70),
    ],
    ids=["float_2_53", "int64_2_62", "uint64_2_63", "decimal_2_70"],
)
def test_b4_large_counts_keep_exact_integer_precision(monkeypatch, raw, count):
    region = (count, 300, 150)
    row = dict(region_row(region), leads=raw)
    _, calls = run_stub(
        monkeypatch,
        scorecard_record(region=region),
        snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
    )
    _, regional = _engine_counts(calls)
    assert regional.leads == count and type(regional.leads) is int


# ---------------------------------------------------------------------------
# B5: movement metadata (C8).
# ---------------------------------------------------------------------------


def _no_prior(**overrides):
    return with_values(scorecard_record(prior=False), **overrides)


@pytest.mark.parametrize(
    "overrides",
    [
        {"prior_month": "2025-05"},
        {"prior_month": "-001-12"},
    ],
    ids=["a_prior_month", "a_negative_year"],
)
def test_b5_year_zero_january_must_have_no_prior_month(monkeypatch, overrides):
    record = _no_prior(month="0000-01", movement_dealers=39, **overrides)
    expect_check(monkeypatch, "C8", record=record, month="0000-01")


def test_b5_year_zero_january_without_prior_information_passes(monkeypatch):
    plan, _ = run_stub(monkeypatch, _no_prior(month="0000-01"), month="0000-01")
    assert plan["month"] == "0000-01"
    assert plan["prior_lead_to_sale_pct"] is None
    assert plan["lead_to_sale_change_pp"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"prior_lead_to_sale_pct": 5.0},
        {"lead_to_sale_change_pp": -1.0, "movement_rank": 2},
        {"movement_rank": 2},
        {"movement_dealers": 39},
        {"movement_dealers": 0},
    ],
    ids=["prior_rate", "change_and_rank", "rank", "population", "zero_population"],
)
def test_b5_no_prior_month_means_no_movement_information(monkeypatch, overrides):
    expect_check(monkeypatch, "C8", record=_no_prior(**overrides))


@pytest.mark.parametrize("prior_month", ["2025-04", "2025-07", "2024-06", "2025-6"])
def test_b5_prior_month_must_be_the_previous_calendar_month(monkeypatch, prior_month):
    expect_check(monkeypatch, "C8", record=with_values(prior_month=prior_month))


@pytest.mark.parametrize(
    "month, prior_month", [("2025-01", "2024-12"), ("0001-01", "0000-12")]
)
def test_b5_january_rolls_back_to_december(monkeypatch, month, prior_month):
    record = scorecard_record(month=month, prior_month=prior_month)
    plan, _ = run_stub(monkeypatch, record, month=month)
    assert plan["lead_to_sale_change_pp"] == -1.0


@pytest.mark.parametrize("population", [-1, None, True, 39.0, "39"], ids=repr)
def test_b5_movement_population_must_be_a_non_negative_int(monkeypatch, population):
    expect_check(monkeypatch, "C8", record=with_values(movement_dealers=population))


def test_b5_negative_population_without_change_or_rank_fails_c8(monkeypatch):
    # The population rule stands alone: with the change and the movement rank
    # both null, the rank rule cannot reject the record, so only the
    # non-negative population check can.
    expect_check(
        monkeypatch,
        "C8",
        record=with_values(
            movement_dealers=-1,
            lead_to_sale_change_pp=None,
            movement_rank=None,
        ),
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"movement_rank": None},
        {"lead_to_sale_change_pp": None},
    ],
    ids=["change_without_rank", "rank_without_change"],
)
def test_b5_change_is_null_exactly_when_rank_is_null(monkeypatch, overrides):
    expect_check(monkeypatch, "C8", record=with_values(**overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        {"movement_rank": 0},
        {"movement_rank": -1},
        {"movement_rank": 40},
        {"movement_rank": True},
        {"movement_rank": 2.0},
        {"prior_lead_to_sale_pct": None},
    ],
    ids=[
        "rank_0",
        "rank_negative",
        "rank_above_population",
        "rank_bool",
        "rank_float",
        "no_prior_rate",
    ],
)
def test_b5_a_change_needs_a_valid_rank_and_a_prior_rate(monkeypatch, overrides):
    expect_check(monkeypatch, "C8", record=with_values(**overrides))


def test_b5_rank_equal_to_the_population_passes(monkeypatch):
    plan, _ = run_stub(monkeypatch, with_values(movement_rank=39))
    assert "CONVERSION_DECLINE_REVIEW" in codes(plan)


def _prior_rate_record(prior_rate, movement):
    if movement == "with_movement":
        return with_values(prior_lead_to_sale_pct=prior_rate)
    return with_values(
        prior_lead_to_sale_pct=prior_rate,
        lead_to_sale_change_pp=None,
        movement_rank=None,
    )


@pytest.mark.parametrize("movement", ["with_movement", "without_movement"])
@pytest.mark.parametrize("prior_rate", [-1.0, -1e-12, -5e-324], ids=repr)
def test_b5_negative_prior_rate_fails_c8(monkeypatch, prior_rate, movement):
    expect_check(monkeypatch, "C8", record=_prior_rate_record(prior_rate, movement))


@pytest.mark.parametrize("movement", ["with_movement", "without_movement"])
@pytest.mark.parametrize("prior_rate", [0.0, -0.0], ids=["zero", "negative_zero"])
def test_b5_zero_prior_rate_passes(monkeypatch, prior_rate, movement):
    plan, _ = run_stub(monkeypatch, _prior_rate_record(prior_rate, movement))
    assert plan["prior_lead_to_sale_pct"] == 0.0
    if movement == "with_movement":
        assert action(plan, "CONVERSION_DECLINE_REVIEW")["comparison_value"] == 0.0
    else:
        assert "CONVERSION_DECLINE_REVIEW" not in codes(plan)


@pytest.mark.parametrize(
    "prior_rate", [None, 5.0], ids=["without_prior_rate", "with_prior_rate"]
)
def test_b5_partial_prior_information_is_legitimate(monkeypatch, prior_rate):
    record = with_values(
        prior_lead_to_sale_pct=prior_rate,
        lead_to_sale_change_pp=None,
        movement_rank=None,
    )
    plan, _ = run_stub(monkeypatch, record)
    assert plan["prior_lead_to_sale_pct"] == prior_rate
    assert plan["lead_to_sale_change_pp"] is None
    assert "CONVERSION_DECLINE_REVIEW" not in codes(plan)


# ---------------------------------------------------------------------------
# B6: rate nullness (C10) and rate values (C11).
# ---------------------------------------------------------------------------


def _stage_value(name, field):
    def read(plan):
        return stage(plan, name)[field]

    read.__name__ = f"stages[{name}].{field}"
    return read


def _action_value(code, field):
    def read(plan):
        return action(plan, code)[field]

    read.__name__ = f"actions[{code}].{field}"
    return read


def _top_value(field):
    def read(plan):
        return plan[field]

    read.__name__ = field
    return read


_DISPLAY_LOCATIONS = {
    "dealer_test_drive": [
        _stage_value("test_drive", "dealer_rate_pct"),
        _action_value("TEST_DRIVE_CONVERSION_REVIEW", "dealer_value"),
    ],
    "dealer_drive_to_sale": [
        _stage_value("sale", "dealer_rate_pct"),
        _action_value("SALE_CONVERSION_REVIEW", "dealer_value"),
    ],
    "dealer_lead_to_sale": [
        _top_value("lead_to_sale_pct"),
        _action_value("CONVERSION_DECLINE_REVIEW", "dealer_value"),
    ],
    "regional_test_drive": [
        _stage_value("test_drive", "regional_rate_pct"),
        _action_value("TEST_DRIVE_CONVERSION_REVIEW", "comparison_value"),
    ],
    "regional_drive_to_sale": [
        _stage_value("sale", "regional_rate_pct"),
        _action_value("SALE_CONVERSION_REVIEW", "comparison_value"),
    ],
    "regional_lead_to_sale": [_top_value("regional_lead_to_sale_pct")],
}

RATE_SLOTS = [
    "dealer_test_drive",
    "dealer_drive_to_sale",
    "dealer_lead_to_sale",
    "regional_test_drive",
    "regional_drive_to_sale",
    "regional_lead_to_sale",
]


def _with_rate(slot, value, dealer=WORKED_DEALER, region=WORKED_REGION):
    """Reads where one displayed rate is replaced by ``value``."""
    record = scorecard_record(dealer=dealer, region=region)
    rows = [region_row(region), dict(OTHER_ROW)]
    if slot == "dealer_test_drive":
        record["test_drive_rate_pct"] = value
    elif slot == "dealer_drive_to_sale":
        record["drive_to_sale_pct"] = value
    elif slot == "dealer_lead_to_sale":
        record["lead_to_sale_pct"] = value
    elif slot == "regional_test_drive":
        rows[0]["test_drive_rate_pct"] = value
    elif slot == "regional_drive_to_sale":
        rows[0]["drive_to_sale_pct"] = value
    else:
        record["regional_lead_to_sale_pct"] = value
        rows[0]["lead_to_sale_pct"] = value
    return {"record": record, "snapshot": snapshot_frame(rows, dtype=object)}


@pytest.mark.parametrize("slot", RATE_SLOTS)
def test_b6_null_display_for_a_defined_exact_rate_fails_c10(monkeypatch, slot):
    expect_check(monkeypatch, "C10", **_with_rate(slot, None))


@pytest.mark.parametrize(
    "slot, dealer, region",
    [
        ("dealer_test_drive", (0, 0, 3), WORKED_REGION),
        ("dealer_drive_to_sale", (100, 0, 0), WORKED_REGION),
        ("dealer_lead_to_sale", (100, 20, None), WORKED_REGION),
        ("regional_test_drive", WORKED_DEALER, (0, 0, 0)),
        ("regional_drive_to_sale", WORKED_DEALER, (1000, 0, 0)),
        ("regional_lead_to_sale", WORKED_DEALER, (1000, 300, None)),
    ],
)
def test_b6_displayed_value_for_an_undefined_exact_rate_fails_c10(
    monkeypatch, slot, dealer, region
):
    kwargs = _with_rate(slot, 0.0, dealer=dealer, region=region)
    kwargs["record"]["lead_to_sale_change_pp"] = None
    kwargs["record"]["movement_rank"] = None
    expect_check(monkeypatch, "C10", **kwargs)


@pytest.mark.parametrize("slot", RATE_SLOTS)
def test_b6_relative_error_of_1e_12_passes_c11(monkeypatch, slot):
    exact = {
        "dealer_test_drive": 20.0,
        "dealer_drive_to_sale": 20.0,
        "dealer_lead_to_sale": 4.0,
        "regional_test_drive": 30.0,
        "regional_drive_to_sale": 50.0,
        "regional_lead_to_sale": 15.0,
    }[slot]
    shown = exact * (1 + 1e-12)
    assert shown != exact
    kwargs = _with_rate(slot, shown)
    plan, _ = run_stub(monkeypatch, **kwargs)
    assert plan["conversion_status"] == "below_benchmark"
    # Accepted source displays are passed through unchanged, never replaced
    # by the exact value; decisions still come from exact counts.
    for location in _DISPLAY_LOCATIONS[slot]:
        assert location(plan) == shown, (slot, location.__name__)
        assert location(plan).hex() == shown.hex()
    assert [item["relative_rate"] for item in plan["stages"]] == [
        float(Fraction(2, 3)),
        0.4,
    ]
    assert codes(plan) == [
        "SALE_CONVERSION_REVIEW",
        "TEST_DRIVE_CONVERSION_REVIEW",
        "CONVERSION_DECLINE_REVIEW",
    ]


@pytest.mark.parametrize("slot", RATE_SLOTS)
@pytest.mark.parametrize(
    "factor", [1 + 2e-9, 1 - 2e-9, -1.0], ids=["high", "low", "negative"]
)
def test_b6_relative_error_of_2e_9_or_a_wrong_sign_fails_c11(monkeypatch, slot, factor):
    exact = {
        "dealer_test_drive": 20.0,
        "dealer_drive_to_sale": 20.0,
        "dealer_lead_to_sale": 4.0,
        "regional_test_drive": 30.0,
        "regional_drive_to_sale": 50.0,
        "regional_lead_to_sale": 15.0,
    }[slot]
    expect_check(monkeypatch, "C11", **_with_rate(slot, exact * factor))


def test_b6_exact_zero_rate_with_display_zero_passes(monkeypatch):
    plan, _ = run_stub(monkeypatch, scorecard_record(dealer=(100, 0, 0)))
    assert stage(plan, "test_drive")["dealer_rate_pct"] == 0.0
    review = action(plan, "TEST_DRIVE_CONVERSION_REVIEW")
    assert (review["dealer_value"], review["comparison_value"]) == (0.0, 30.0)


@pytest.mark.parametrize("display", [1e-300, 5e-324, -0.0 + 1e-15], ids=repr)
def test_b6_exact_zero_rate_with_a_tiny_display_fails_c11(monkeypatch, display):
    record = scorecard_record(dealer=(100, 0, 0))
    record["test_drive_rate_pct"] = display
    expect_check(monkeypatch, "C11", record=record)


def test_b6_tiny_positive_rate_with_display_zero_fails_c11(monkeypatch):
    record = scorecard_record(dealer=(M, 1, 0))
    assert record["test_drive_rate_pct"] > 0.0
    record["test_drive_rate_pct"] = 0.0
    expect_check(monkeypatch, "C11", record=record)


@pytest.mark.parametrize(
    "factor, passes", [(1 + 1e-12, True), (1 + 2e-9, False), (1 - 2e-9, False)]
)
def test_b6_tiny_positive_rate_uses_relative_tolerance_only(
    monkeypatch, factor, passes
):
    # abs_tol=0.0: a display ~1e-16 away from a ~5e-8 rate is still 2e-9 off.
    record = scorecard_record(dealer=(M, 1, 0))
    shown = float(Fraction(100, M)) * factor
    record["test_drive_rate_pct"] = shown
    if passes:
        plan, _ = run_stub(monkeypatch, record)
        assert stage(plan, "test_drive")["dealer_rate_pct"] == shown
        review = action(plan, "TEST_DRIVE_CONVERSION_REVIEW")
        assert review["dealer_value"] == shown
        assert review["scenario_units"] == 0.0
    else:
        expect_check(monkeypatch, "C11", record=record)


def test_b6_tiny_positive_rate_with_its_exact_display_passes(monkeypatch):
    plan, _ = run_stub(monkeypatch, scorecard_record(dealer=(M, 1, 0)))
    shown = float(Fraction(100, M))
    assert stage(plan, "test_drive")["dealer_rate_pct"] == shown
    assert action(plan, "TEST_DRIVE_CONVERSION_REVIEW")["dealer_value"] == shown


# ---------------------------------------------------------------------------
# B7: opportunity agreement (C12).
# ---------------------------------------------------------------------------

AT_DEALER = (100, 30, 15)


@pytest.mark.parametrize(
    "record",
    [
        with_values(estimated_opportunity_units=None, opportunity_rank=None),
        with_values(
            scorecard_record(dealer=AT_DEALER),
            estimated_opportunity_units=1.0,
            opportunity_rank=1,
        ),
    ],
    ids=["below_without_opportunity", "at_or_above_with_opportunity"],
)
def test_b7_status_agrees_with_opportunity_nullness(monkeypatch, record):
    expect_check(monkeypatch, "C12", record=record)


@pytest.mark.parametrize(
    "record",
    [
        with_values(opportunity_rank=None),
        with_values(scorecard_record(dealer=AT_DEALER), opportunity_rank=3),
    ],
    ids=["opportunity_without_rank", "rank_without_opportunity"],
)
def test_b7_rank_is_null_exactly_when_opportunity_is_null(monkeypatch, record):
    expect_check(monkeypatch, "C12", record=record)


@pytest.mark.parametrize("population", [-1, None, True, 20.0, "20"], ids=repr)
def test_b7_opportunity_population_must_be_a_non_negative_int(monkeypatch, population):
    expect_check(monkeypatch, "C12", record=with_values(opportunity_dealers=population))


@pytest.mark.parametrize("units", [0.0, -0.0, -1.0, -1e-300], ids=repr)
def test_b7_opportunity_must_be_positive(monkeypatch, units):
    expect_check(
        monkeypatch, "C12", record=with_values(estimated_opportunity_units=units)
    )


@pytest.mark.parametrize("rank", [0, -1, 21, True, 3.0], ids=repr)
def test_b7_opportunity_rank_must_be_within_its_population(monkeypatch, rank):
    expect_check(monkeypatch, "C12", record=with_values(opportunity_rank=rank))


@pytest.mark.parametrize("rank", [1, 20])
def test_b7_rank_at_either_end_of_the_population_passes(monkeypatch, rank):
    plan, _ = run_stub(monkeypatch, with_values(opportunity_rank=rank))
    assert plan["estimated_opportunity_units"] == 11.0


def test_b7_zero_population_without_opportunity_passes(monkeypatch):
    record = with_values(scorecard_record(dealer=AT_DEALER), opportunity_dealers=0)
    plan, _ = run_stub(monkeypatch, record)
    assert plan["conversion_status"] == "at_or_above_benchmark"


# ---------------------------------------------------------------------------
# B8: the remaining checks, the error class and pass-through.
# ---------------------------------------------------------------------------


def test_b8_error_class_is_a_runtime_error_not_a_value_error():
    _, error = under_test()
    assert issubclass(error, RuntimeError)
    assert not issubclass(error, ValueError)
    assert error is not db.ScorecardConsistencyError


@pytest.mark.parametrize("rows", [0, 2], ids=["empty", "two_rows"])
def test_b8_c1_scorecard_must_have_exactly_one_row(monkeypatch, rows):
    frame = pd.concat([scorecard_frame(scorecard_record())] * 2, ignore_index=True)
    expect_check(monkeypatch, "C1", scorecard=frame.iloc[:rows])


@pytest.mark.parametrize(
    "overrides",
    [
        {"dealer_id": STUB_ID + 1},
        {"dealer_id": None},
        {"month": STUB_PRIOR},
        {"month": "2025-06 "},
    ],
    ids=["other_dealer", "no_dealer", "other_month", "padded_month"],
)
def test_b8_c2_scorecard_identity_must_match_the_request(monkeypatch, overrides):
    expect_check(monkeypatch, "C2", record=with_values(**overrides))


@pytest.mark.parametrize("error_name", ["MonthNotFoundError", "DealerNotFoundError"])
def test_b8_c3_not_found_after_the_scorecard_is_a_consistency_error(
    monkeypatch, error_name
):
    expect_check(monkeypatch, "C3", snapshot_error=getattr(db, error_name)("vanished"))


@pytest.mark.parametrize(
    "rows",
    [
        [dict(OTHER_ROW)],
        [region_row(), region_row(), dict(OTHER_ROW)],
        [],
    ],
    ids=["missing_region", "duplicate_region", "empty_snapshot"],
)
def test_b8_c4_snapshot_must_have_one_row_for_the_region(monkeypatch, rows):
    expect_check(monkeypatch, "C4", rows=rows)


C6_CASES = [
    ("test_drive_rate_pct", math.inf),
    ("drive_to_sale_pct", -math.inf),
    ("lead_to_sale_pct", math.inf),
    ("estimated_opportunity_units", math.inf),
    ("prior_lead_to_sale_pct", -math.inf),
    ("lead_to_sale_change_pp", -math.inf),
]


@pytest.mark.parametrize("field, value", C6_CASES, ids=[f for f, _ in C6_CASES])
def test_b8_c6_scorecard_display_values_must_be_finite(monkeypatch, field, value):
    expect_check(monkeypatch, "C6", record=with_values(**{field: value}))


@pytest.mark.parametrize(
    "field", ["test_drive_rate_pct", "drive_to_sale_pct", "lead_to_sale_pct"]
)
def test_b8_c6_snapshot_display_values_must_be_finite(monkeypatch, field):
    row = dict(region_row(), **{field: math.inf})
    record = scorecard_record()
    if field == "lead_to_sale_pct":
        record["regional_lead_to_sale_pct"] = math.inf
    expect_check(monkeypatch, "C6", record=record, rows=[row, dict(OTHER_ROW)])


@pytest.mark.parametrize("value", [math.inf, -math.inf], ids=["inf", "minus_inf"])
def test_b8_c6_infinite_scorecard_regional_rate_with_finite_snapshot(
    monkeypatch, value
):
    # Independent of C7: only the scorecard side is non-finite, so a
    # C7-style comparison would also fail; C6 must win.
    record = with_values(regional_lead_to_sale_pct=value)
    rows = [region_row(), dict(OTHER_ROW)]
    assert math.isfinite(rows[0]["lead_to_sale_pct"])
    expect_check(monkeypatch, "C6", record=record, rows=rows)


@pytest.mark.parametrize(
    "scorecard_value, snapshot_value",
    [(15.0, 15.000000000000002), (None, 15.0), (15.0, None)],
    ids=["one_ulp_apart", "scorecard_null", "snapshot_null"],
)
def test_b8_c7_regional_benchmarks_must_agree_exactly(
    monkeypatch, scorecard_value, snapshot_value
):
    record = with_values(regional_lead_to_sale_pct=scorecard_value)
    row = dict(region_row(), lead_to_sale_pct=snapshot_value)
    expect_check(
        monkeypatch,
        "C7",
        record=record,
        snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"test_drives": None},
        {"leads": None},
        {"leads": 0, "test_drives": 0, "units_sold": 0},
    ],
    ids=[
        "dealer_presence_mismatch",
        "dealer_leads_only_missing",
        "change_with_zero_leads",
    ],
)
def test_b8_c9_pure_layer_rejection_is_a_consistency_error(monkeypatch, overrides):
    record = scorecard_record(dealer=(100, 20, 4))
    record.update(overrides)
    for field in ("test_drive_rate_pct", "drive_to_sale_pct", "lead_to_sale_pct"):
        record[field] = None
    record.update(estimated_opportunity_units=None, opportunity_rank=None)
    error, _ = expect_check(monkeypatch, "C9", record=record)
    assert isinstance(error.__cause__, (TypeError, ValueError))


@pytest.mark.parametrize(
    "raised", [TypeError("engine"), ValueError("engine")], ids=repr
)
def test_b8_c9_engine_type_and_value_errors_are_consistency_errors(monkeypatch, raised):
    def failing(inputs):
        raise raised

    error, calls = expect_check(monkeypatch, "C9", engine=failing)
    assert error.__cause__ is raised
    assert len(calls.engine) == 1


def test_b8_c9_region_presence_mismatch_is_a_consistency_error(monkeypatch):
    row = dict(region_row(), test_drives=None)
    expect_check(
        monkeypatch,
        "C9",
        snapshot=snapshot_frame([row, dict(OTHER_ROW)], dtype=object),
    )


def test_b8_scorecard_consistency_error_passes_through_unchanged(monkeypatch):
    function, error_class = under_test()
    original = db.ScorecardConsistencyError("composition changed")
    stub(monkeypatch, scorecard_error=original)
    with pytest.raises(db.ScorecardConsistencyError) as info:
        function(STUB_ID, STUB_MONTH)
    assert info.value is original
    assert not isinstance(info.value, error_class)


# ---------------------------------------------------------------------------
# B9: scorecard parity (real database, every dealer, two months).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("month", SEEDED_MONTHS)
def test_b9_shared_fields_equal_the_scorecard_for_every_dealer(seeded, month):
    for dealer_id in IDS:
        plan, record, _ = seeded[(dealer_id, month)]
        for field in SHARED_FIELDS:
            assert plan[field] == record[field], (dealer_id, field)
            assert type(plan[field]) is type(record[field]), (dealer_id, field)


# ---------------------------------------------------------------------------
# B10: precision pass-through of the Day 34 and Day 35 values.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("month", SEEDED_MONTHS)
def test_b10_real_change_and_opportunity_are_passed_through(seeded, month):
    for dealer_id in IDS:
        plan, record, _ = seeded[(dealer_id, month)]
        for field in ("lead_to_sale_change_pp", "estimated_opportunity_units"):
            assert plan[field] == record[field], (dealer_id, field)
            if record[field] is not None:
                assert plan[field].hex() == record[field].hex()


def test_b10_change_is_never_recomputed_from_displayed_rates(monkeypatch):
    record = with_values(lead_to_sale_pct=4.0, prior_lead_to_sale_pct=5.0)
    record["lead_to_sale_change_pp"] = -0.75
    plan, calls = run_stub(monkeypatch, record)
    assert plan["lead_to_sale_change_pp"] == -0.75
    assert calls.engine[0].lead_to_sale_change_pp == -0.75
    decline = action(plan, "CONVERSION_DECLINE_REVIEW")
    assert (decline["dealer_value"], decline["comparison_value"]) == (4.0, 5.0)


@pytest.mark.parametrize(
    "change, fires",
    [(-2e-17, True), (-5e-324, True), (2e-17, False), (0.0, False), (-0.0, False)],
    ids=[
        "tiny_negative",
        "smallest_negative",
        "tiny_positive",
        "zero",
        "negative_zero",
    ],
)
def test_b10_tiny_changes_keep_their_exact_sign(monkeypatch, change, fires):
    record = with_values(prior_lead_to_sale_pct=4.0, lead_to_sale_change_pp=change)
    plan, _ = run_stub(monkeypatch, record)
    assert plan["lead_to_sale_change_pp"] == change
    assert math.copysign(1.0, plan["lead_to_sale_change_pp"]) == math.copysign(
        1.0, change
    )
    assert ("CONVERSION_DECLINE_REVIEW" in codes(plan)) is fires


def test_b10_opportunity_is_never_recomputed(monkeypatch):
    units = 11.000000000000002
    plan, _ = run_stub(monkeypatch, with_values(estimated_opportunity_units=units))
    assert plan["estimated_opportunity_units"] == units
    assert plan["estimated_opportunity_units"] != 11.0


# ---------------------------------------------------------------------------
# B11: status parity across the seeded network.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("month", SEEDED_MONTHS)
def test_b11_below_benchmark_exactly_when_an_opportunity_exists(seeded, month):
    statuses = set()
    for dealer_id in IDS:
        plan, record, _ = seeded[(dealer_id, month)]
        below = plan["conversion_status"] == "below_benchmark"
        assert below is (record["estimated_opportunity_units"] is not None), dealer_id
        statuses.add(plan["conversion_status"])
    assert statuses == {"below_benchmark", "at_or_above_benchmark"}


# ---------------------------------------------------------------------------
# B12: display values and data shapes.
# ---------------------------------------------------------------------------


def test_b12_worked_example_is_exact(monkeypatch):
    plan, _ = run_stub(monkeypatch)
    catalog = engine_module().ACTION_CATALOG
    code_type = engine_module().ActionCode

    def wording(code):
        definition = catalog[code_type(code)]
        return definition.title, definition.investigation_prompt

    assert_json_native(plan)
    review = {
        "missing_fields": [],
        "scenario_status": "estimated",
        "scenario_reason": None,
        "comparison_basis": "regional_rate",
    }
    sale_title, sale_prompt = wording("SALE_CONVERSION_REVIEW")
    drive_title, drive_prompt = wording("TEST_DRIVE_CONVERSION_REVIEW")
    decline_title, decline_prompt = wording("CONVERSION_DECLINE_REVIEW")
    assert plan == {
        "dealer_id": 7,
        "dealer_name": "Example Motors",
        "region": "North",
        "month": "2025-06",
        "conversion_status": "below_benchmark",
        "lead_to_sale_pct": 4.0,
        "regional_lead_to_sale_pct": 15.0,
        "estimated_opportunity_units": 11.0,
        "prior_lead_to_sale_pct": 5.0,
        "lead_to_sale_change_pp": -1.0,
        "stage_diagnosis": "sale",
        "stages": [
            {
                "stage": "test_drive",
                "dealer_rate_pct": 20.0,
                "regional_rate_pct": 30.0,
                "relative_rate": float(Fraction(2, 3)),
                "assessment": "below_benchmark",
                "reason": None,
            },
            {
                "stage": "sale",
                "dealer_rate_pct": 20.0,
                "regional_rate_pct": 50.0,
                "relative_rate": 0.4,
                "assessment": "below_benchmark",
                "reason": None,
            },
        ],
        "actions": [
            dict(
                review,
                sequence=1,
                code="SALE_CONVERSION_REVIEW",
                category="benchmark_gap",
                stage="sale",
                title=sale_title,
                investigation_prompt=sale_prompt,
                dealer_value=20.0,
                comparison_value=50.0,
                scenario_units=6.0,
            ),
            dict(
                review,
                sequence=2,
                code="TEST_DRIVE_CONVERSION_REVIEW",
                category="benchmark_gap",
                stage="test_drive",
                title=drive_title,
                investigation_prompt=drive_prompt,
                dealer_value=20.0,
                comparison_value=30.0,
                scenario_units=2.0,
            ),
            {
                "sequence": 3,
                "code": "CONVERSION_DECLINE_REVIEW",
                "category": "trend",
                "stage": None,
                "title": decline_title,
                "investigation_prompt": decline_prompt,
                "dealer_value": 4.0,
                "comparison_value": 5.0,
                "comparison_basis": "prior_month_rate",
                "missing_fields": [],
                "scenario_units": None,
                "scenario_status": "not_applicable",
                "scenario_reason": None,
            },
        ],
    }


def test_b12_each_call_returns_a_fresh_independent_dict(monkeypatch):
    function, _ = under_test()
    stub(monkeypatch)
    first = function(STUB_ID, STUB_MONTH)
    first["actions"][0]["missing_fields"].append("changed")
    first["stages"].pop()
    second = function(STUB_ID, STUB_MONTH)
    assert second["actions"][0]["missing_fields"] == []
    assert len(second["stages"]) == 2


@pytest.mark.parametrize("month", SEEDED_MONTHS)
def test_b12_real_display_values_equal_the_source_values(seeded, month):
    for dealer_id in IDS:
        plan, record, regional = seeded[(dealer_id, month)]
        assert_json_native(plan)
        assert plan == expected_plan(record, regional), dealer_id


STUB_SHAPES = {
    "regional_test_drives_zero_with_dealer_test_drives": (
        (100, 20, 4),
        (1000, 0, 0),
        "at_or_above_benchmark",
        ("at_or_above_benchmark", None),
        ("not_assessable", "REGIONAL_BENCHMARK_UNAVAILABLE"),
        ["CONVERSION_DECLINE_REVIEW"],
    ),
    "regional_sales_zero": (
        (100, 20, 4),
        (1000, 300, 0),
        "at_or_above_benchmark",
        ("below_benchmark", None),
        ("at_or_above_benchmark", None),
        ["TEST_DRIVE_CONVERSION_REVIEW", "CONVERSION_DECLINE_REVIEW"],
    ),
    "test_drives_above_leads_and_sales_above_test_drives": (
        (10, 20, 30),
        (1000, 300, 150),
        "at_or_above_benchmark",
        ("at_or_above_benchmark", None),
        ("at_or_above_benchmark", None),
        ["CONVERSION_DECLINE_REVIEW"],
    ),
}


@pytest.mark.parametrize("shape", list(STUB_SHAPES))
def test_b12_stubbed_data_shapes(monkeypatch, shape):
    dealer, region, status, drive, sale, expected = STUB_SHAPES[shape]
    record = scorecard_record(dealer=dealer, region=region)
    rows = [region_row(region), dict(OTHER_ROW)]
    plan, _ = run_stub(monkeypatch, record, rows)
    assert_json_native(plan)
    assert plan == expected_plan(record, region_row(region))
    assert plan["conversion_status"] == status
    drive_item, sale_item = plan["stages"]
    assert (drive_item["assessment"], drive_item["reason"]) == drive
    assert (sale_item["assessment"], sale_item["reason"]) == sale
    assert codes(plan) == expected
    if shape.startswith("regional_test_drives_zero"):
        assert drive_item["relative_rate"] is None
    if shape == "regional_sales_zero":
        assert sale_item["relative_rate"] is None
    if shape.startswith("test_drives_above"):
        assert (drive_item["dealer_rate_pct"], sale_item["dealer_rate_pct"]) == (
            200.0,
            150.0,
        )


def test_b12_db_dealer_lead_row_missing(transaction_connection):
    delete_leads(transaction_connection, FIRST_ID)
    plan, _ = composed()
    assert plan["conversion_status"] == "conversion_undefined"
    for item in plan["stages"]:
        assert (item["assessment"], item["reason"]) == (
            "not_assessable",
            "DEALER_LEADS_MISSING",
        )
    assert codes(plan) == ["DATA_REPORTING_CHECK"]
    assert plan["actions"][0]["missing_fields"] == ["leads", "test_drives"]


def test_b12_db_dealer_sales_missing_with_test_drive_step_below(
    transaction_connection,
):
    set_counts(transaction_connection, FIRST_ID, MONTH, 100, 5, 1)
    delete_sales(transaction_connection, FIRST_ID)
    plan, _ = composed()
    assert plan["conversion_status"] == "conversion_undefined"
    assert stage(plan, "test_drive")["assessment"] == "below_benchmark"
    assert (stage(plan, "sale")["assessment"], stage(plan, "sale")["reason"]) == (
        "not_assessable",
        "DEALER_SALES_MISSING",
    )
    assert codes(plan) == ["DATA_REPORTING_CHECK", "TEST_DRIVE_CONVERSION_REVIEW"]
    assert plan["actions"][0]["missing_fields"] == ["units_sold"]
    review = action(plan, "TEST_DRIVE_CONVERSION_REVIEW")
    assert (review["scenario_status"], review["scenario_reason"]) == (
        "undefined",
        "DEALER_SALES_MISSING",
    )


def test_b12_db_zero_leads_zero_test_drives_sales_present(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, MONTH, 0, 3, 0)
    plan, _ = composed()
    assert plan["conversion_status"] == "conversion_undefined"
    assert [item["reason"] for item in plan["stages"]] == [
        "DEALER_ZERO_LEADS",
        "DEALER_ZERO_TEST_DRIVES",
    ]
    assert codes(plan) == ["LEAD_ACTIVITY_CHECK"]


def test_b12_db_zero_leads_positive_test_drives_sales_present(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, MONTH, 0, 1, 50)
    plan, _ = composed()
    assert plan["conversion_status"] == "conversion_undefined"
    assert stage(plan, "test_drive")["reason"] == "DEALER_ZERO_LEADS"
    assert stage(plan, "sale")["assessment"] == "below_benchmark"
    assert codes(plan) == ["LEAD_ACTIVITY_CHECK", "SALE_CONVERSION_REVIEW"]
    review = action(plan, "SALE_CONVERSION_REVIEW")
    assert review["scenario_status"] == "estimated" and review["scenario_units"] > 0


def test_b12_db_zero_leads_sales_missing(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, MONTH, 0, 0, 0)
    delete_sales(transaction_connection, FIRST_ID)
    plan, _ = composed()
    assert [item["reason"] for item in plan["stages"]] == [
        "DEALER_ZERO_LEADS",
        "DEALER_SALES_MISSING",
    ]
    assert codes(plan) == ["DATA_REPORTING_CHECK", "LEAD_ACTIVITY_CHECK"]
    assert plan["actions"][0]["missing_fields"] == ["units_sold"]


def test_b12_db_zero_test_drives_with_leads(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, MONTH, 50, 5, 0)
    plan, record = composed()
    assert stage(plan, "test_drive")["assessment"] == "below_benchmark"
    assert stage(plan, "sale")["reason"] == "DEALER_ZERO_TEST_DRIVES"
    assert codes(plan) == with_decline(record, ["TEST_DRIVE_CONVERSION_REVIEW"])
    review = action(plan, "TEST_DRIVE_CONVERSION_REVIEW")
    assert (review["scenario_status"], review["scenario_reason"]) == (
        "undefined",
        "DEALER_ZERO_TEST_DRIVES",
    )


def test_b12_db_zero_sales_with_test_drive_step_below(transaction_connection):
    set_counts(transaction_connection, FIRST_ID, MONTH, 100, 0, 1)
    plan, record = composed()
    assert [item["assessment"] for item in plan["stages"]] == [
        "below_benchmark",
        "below_benchmark",
    ]
    assert plan["stage_diagnosis"] == "sale"
    assert codes(plan) == with_decline(
        record, ["SALE_CONVERSION_REVIEW", "TEST_DRIVE_CONVERSION_REVIEW"]
    )
    assert action(plan, "TEST_DRIVE_CONVERSION_REVIEW")["scenario_units"] == 0.0
    assert action(plan, "SALE_CONVERSION_REVIEW")["scenario_units"] > 0.0


def test_b12_db_region_lacks_another_dealers_lead_row(transaction_connection):
    delete_leads(transaction_connection, OTHER_SAME_REGION)
    plan, record = composed()
    assert plan["conversion_status"] == "benchmark_unavailable"
    for item in plan["stages"]:
        assert (item["assessment"], item["reason"]) == (
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
        )
        assert item["regional_rate_pct"] is None
    assert codes(plan) == with_decline(record, [])


def test_b12_db_region_lacks_sales_with_complete_lead_rows(transaction_connection):
    delete_sales(transaction_connection, OTHER_SAME_REGION)
    plan, record = composed()
    assert plan["conversion_status"] == "benchmark_unavailable"
    assert stage(plan, "test_drive")["assessment"] != "not_assessable"
    assert stage(plan, "sale")["reason"] == "REGIONAL_BENCHMARK_UNAVAILABLE"
    expected = (
        ["TEST_DRIVE_CONVERSION_REVIEW"]
        if stage(plan, "test_drive")["assessment"] == "below_benchmark"
        else []
    )
    assert codes(plan) == with_decline(record, expected)


def _set_region(connection, drives=None, units=None):
    for row in base_rows(MONTH):
        if row["dealer_id"] in SAME_REGION:
            set_counts(
                connection,
                row["dealer_id"],
                MONTH,
                row["leads"],
                row["units_sold"] if units is None else units,
                row["test_drives"] if drives is None else drives,
            )


def test_b12_db_regional_test_drives_zero(transaction_connection):
    _set_region(transaction_connection, drives=0)
    plan, record = composed()
    drive_item, sale_item = plan["stages"]
    assert (drive_item["assessment"], drive_item["relative_rate"]) == (
        "at_or_above_benchmark",
        None,
    )
    # Through the database every dealer in the region then has zero test
    # drives, so the dealer reason (order 4) wins over the regional one (5).
    assert (sale_item["assessment"], sale_item["reason"]) == (
        "not_assessable",
        "DEALER_ZERO_TEST_DRIVES",
    )
    assert codes(plan) == with_decline(record, [])


def test_b12_db_regional_sales_zero(transaction_connection):
    _set_region(transaction_connection, units=0)
    plan, _ = composed()
    assert plan["conversion_status"] == "at_or_above_benchmark"
    sale_item = stage(plan, "sale")
    assert (sale_item["assessment"], sale_item["relative_rate"]) == (
        "at_or_above_benchmark",
        None,
    )
    assert plan["estimated_opportunity_units"] is None


def test_b12_db_overall_at_or_above_with_one_step_below(transaction_connection):
    for dealer_id in SAME_REGION:
        set_counts(transaction_connection, dealer_id, MONTH, 100, 10, 30)
    set_counts(transaction_connection, FIRST_ID, MONTH, 100, 12, 20)
    plan, record = composed()
    assert plan["conversion_status"] == "at_or_above_benchmark"
    assert [item["assessment"] for item in plan["stages"]] == [
        "below_benchmark",
        "at_or_above_benchmark",
    ]
    assert codes(plan) == with_decline(record, ["TEST_DRIVE_CONVERSION_REVIEW"])
    review = action(plan, "TEST_DRIVE_CONVERSION_REVIEW")
    assert review["scenario_units"] == 5.25


def test_b12_db_rates_above_one_hundred_percent_are_not_clamped(
    transaction_connection,
):
    set_counts(transaction_connection, FIRST_ID, MONTH, 10, 30, 20)
    plan, _ = composed()
    drive_item, sale_item = plan["stages"]
    assert (drive_item["dealer_rate_pct"], sale_item["dealer_rate_pct"]) == (
        200.0,
        150.0,
    )
    assert plan["lead_to_sale_pct"] == 300.0


def test_b12_db_first_month_has_no_prior_information():
    plan, _ = composed(month=FIRST_MONTH)
    assert plan["prior_lead_to_sale_pct"] is None
    assert plan["lead_to_sale_change_pp"] is None
    assert "CONVERSION_DECLINE_REVIEW" not in codes(plan)


def test_b12_db_prior_month_without_lead_data(transaction_connection):
    for table in ("leads_monthly", "sales_monthly"):
        transaction_connection.execute(
            text(f"DELETE FROM {table} WHERE month = :m"), {"m": PRIOR}
        )
    plan, _ = composed()
    assert plan["prior_lead_to_sale_pct"] is None
    assert plan["lead_to_sale_change_pp"] is None
    assert "CONVERSION_DECLINE_REVIEW" not in codes(plan)


def test_b12_db_everything_equal_to_the_region_gives_an_empty_plan(
    transaction_connection,
):
    for dealer_id in SAME_REGION:
        set_counts(transaction_connection, dealer_id, MONTH, 100, 10, 30)
    set_counts(transaction_connection, FIRST_ID, PRIOR, 100, 10, 30)
    plan, record = composed()
    assert record["lead_to_sale_change_pp"] == 0.0
    assert plan["conversion_status"] == "at_or_above_benchmark"
    assert [item["relative_rate"] for item in plan["stages"]] == [1.0, 1.0]
    assert plan["stage_diagnosis"] is None
    assert plan["actions"] == []


# ---------------------------------------------------------------------------
# B13: read-only (keep last: compares against hashes taken before the module).
# ---------------------------------------------------------------------------


def test_b13_table_contents_are_unchanged_after_the_suite(initial_hashes):
    function, _ = under_test()
    for dealer_id in (FIRST_ID, OTHER_SAME_REGION):
        function(dealer_id, MONTH)
    with db.get_engine().connect() as connection:
        assert table_hashes(connection) == initial_hashes
    assert len(initial_hashes) == 6
