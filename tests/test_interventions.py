"""Contract-derived Day 38A RED candidate; no database or network is needed.

Frozen contract: day38_contract_rev2.md, c1513142...ca81.
The approved Day 37 actions module is the source of genuine plan fixtures.
The new module is imported inside each test, so RED is a test failure rather
than a collection failure. All independent expectations use plain values.
"""

import ast
import builtins
import dataclasses
import importlib
import itertools
import os
import pathlib
import random
import socket
import sys
import time
from collections import Counter
from fractions import Fraction

import pytest

L = "below_benchmark"
H = "at_or_above_benchmark"
U = "not_assessable"
M = "month_missing"
B = "before_history"
STATES = (L, H, U, M, B)
AVAILABLE = (L, H, U)
SHAPES = ("AAA", "MAA", "AMA", "MMA", "BAA", "BBA")
HISTORIES = tuple(itertools.product(STATES, repeat=3))
REGION = (1000, 300, 150)
REPORT = "DATA_REPORTING_CHECK"
LEAD = "LEAD_ACTIVITY_CHECK"
DRIVE = "TEST_DRIVE_CONVERSION_REVIEW"
SALE = "SALE_CONVERSION_REVIEW"
DECLINE = "CONVERSION_DECLINE_REVIEW"
CODES = (REPORT, LEAD, DRIVE, SALE, DECLINE)
TIER_NAMES = (
    "DATA_QUALITY",
    "PERSISTENT_BELOW_BENCHMARK",
    "PERSISTENT_STAGE_SHORTFALL",
    "BELOW_BENCHMARK_DECLINING",
    "OTHER_ACTION_REQUIRED",
)


def engine():
    return importlib.import_module("interventions")


def actions():
    return importlib.import_module("actions")


def shape(history):
    return "".join("A" if v in AVAILABLE else "M" if v == M else "B" for v in history)


def short(history):
    return "".join({L: "L", H: "H", U: "U", M: "M", B: "B"}[v] for v in history)


VALID = tuple(h for h in HISTORIES if shape(h) in SHAPES)
INVALID = tuple(h for h in HISTORIES if shape(h) not in SHAPES)
BY_SHAPE = {s: tuple(h for h in VALID if shape(h) == s) for s in SHAPES}
SHAPE_PAIRS = tuple(itertools.product(SHAPES, repeat=2))


def history(m, values):
    return tuple(m.ObservationState(v) for v in values)


def plan(dealer, region=REGION, change=None):
    a = actions()
    return a.build_action_plan(
        a.ActionInputs(a.FunnelCounts(*dealer), a.FunnelCounts(*region), change)
    )


def make_inputs(
    m,
    dealer=(100, 20, 4),
    region_counts=REGION,
    change=None,
    td=None,
    sale=None,
    dealer_id=1,
    month="2026-09",
    region="East",
    rank=None,
):
    p = plan(dealer, region_counts, change)
    ld, _, sd = dealer
    lr, _, sr = region_counts
    opportunity = None
    if ld and lr and sd is not None and sr is not None:
        n = ld * sr - sd * lr
        if n > 0:
            # Day 34's positive canonical scale, not a float subtraction.
            opportunity = float(Fraction((n * 10**30) // lr, 10**30))
    assert (opportunity is not None) == (p.conversion_status.value == L)
    if opportunity is not None and rank is None:
        rank = 1
    if td is None:
        td = (H, H, p.stages[0].assessment.value)
    if sale is None:
        sale = (H, H, p.stages[1].assessment.value)
    return m.InterventionInputs(
        dealer_id=dealer_id,
        dealer_name=f"Dealer {dealer_id}",
        region=region,
        month=month,
        current_plan=p,
        test_drive_history=history(m, td),
        sale_history=history(m, sale),
        estimated_opportunity_units=opportunity,
        opportunity_rank=rank,
        lead_to_sale_change_pp=change,
    )


def build(m, **kwargs):
    result = m.build_intervention(make_inputs(m, **kwargs))
    assert isinstance(result, m.DealerIntervention)
    return result


def expected_history(h):
    counts = Counter(h)
    # Independent set/count oracle: a shortfall conjunction is false if any
    # known non-shortfall exists, and true iff the count of shortfalls is 3.
    p = False if counts[H] else True if counts[L] == 3 else None
    status = next(
        (
            label
            for v, label in (
                (B, "insufficient_history"),
                (M, M),
                (U, "stage_not_assessable"),
            )
            if counts[v]
        ),
        "complete",
    )
    return status, counts[L], counts[L] + counts[H], p


def assert_history(result, h):
    status, below, assessed, p = expected_history(h)
    assert result.history_status is engine().HistoryStatus(status)
    assert type(result.below_months) is int
    assert type(result.assessed_months) is int
    assert result.below_months == below
    assert result.assessed_months == assessed
    assert result.persistent is p


# Fixtures for all nine current assessment pairs. Expected codes, status and
# exact scenario/relative values below are hand-derived from the pinned rules.
# HH uses a negative movement so every fixture remains actionable.
# tuple: dealer counts, regional counts, change, conversion, ordered codes,
#        exact relative rates (both stages), scenarios by stage-review code.
FIXTURES = {
    (L, L): (
        (100, 20, 4),
        REGION,
        None,
        L,
        (SALE, DRIVE),
        (Fraction(2, 3), Fraction(2, 5)),
        {DRIVE: Fraction(2), SALE: Fraction(6)},
    ),
    (L, H): (
        (100, 20, 20),
        REGION,
        None,
        H,
        (DRIVE,),
        (Fraction(2, 3), Fraction(2)),
        {DRIVE: Fraction(10)},
    ),
    (L, U): (
        (100, 0, 0),
        REGION,
        None,
        L,
        (DRIVE,),
        (Fraction(0), None),
        {DRIVE: None},
    ),
    (H, L): (
        (100, 40, 4),
        REGION,
        None,
        L,
        (SALE,),
        (Fraction(4, 3), Fraction(1, 5)),
        {SALE: Fraction(16)},
    ),
    (H, H): (
        (100, 40, 30),
        REGION,
        -1.0,
        H,
        (DECLINE,),
        (Fraction(4, 3), Fraction(3, 2)),
        {},
    ),
    (H, U): (
        (100, 40, None),
        (1000, 300, None),
        None,
        "conversion_undefined",
        (REPORT,),
        (Fraction(4, 3), None),
        {},
    ),
    (U, L): (
        (0, 20, 4),
        REGION,
        None,
        "conversion_undefined",
        (LEAD, SALE),
        (None, Fraction(2, 5)),
        {SALE: Fraction(6)},
    ),
    (U, H): (
        (0, 20, 20),
        REGION,
        None,
        "conversion_undefined",
        (LEAD,),
        (None, Fraction(2)),
        {},
    ),
    (U, U): (
        (None, None, None),
        (None, None, None),
        None,
        "conversion_undefined",
        (REPORT,),
        (None, None),
        {},
    ),
}


def pair_inputs(m, td, sale):
    d, r, change, *_ = FIXTURES[(td[-1], sale[-1])]
    if td[1] in (M, B) or sale[1] in (M, B):
        change = None
    return make_inputs(m, dealer=d, region_counts=r, change=change, td=td, sale=sale)


def assert_pair_result(m, inputs, td, sale):
    _, _, _, conversion, codes, rates, scenarios = FIXTURES[(td[-1], sale[-1])]
    p = inputs.current_plan
    if codes == (DECLINE,) and inputs.lead_to_sale_change_pp is None:
        codes = ()
    # Protect the fixture assumptions independently of the new engine.
    assert p.conversion_status.value == conversion
    assert tuple(x.code.value for x in p.actions) == codes
    assert tuple(x.relative_rate for x in p.stages) == rates
    assert {
        x.code.value: x.scenario_units
        for x in p.actions
        if x.code.value in (DRIVE, SALE)
    } == scenarios
    if not codes:
        assert m.build_intervention(inputs) is None
        return
    confirmed = tuple(
        i for i, h in enumerate((td, sale)) if expected_history(h)[3] is True
    )
    stage_names = tuple(("test_drive", "sale")[i] for i in confirmed)
    stage_codes = {(DRIVE, SALE)[i] for i in confirmed}
    if REPORT in codes or LEAD in codes:
        tier = 1
        intervention = next(c for c in codes if c in (REPORT, LEAD))
    elif confirmed:
        tier = 2 if conversion == L else 3
        intervention = next(c for c in codes if c in stage_codes)
    elif conversion == L and DECLINE in codes:
        tier, intervention = 4, DECLINE
    else:
        tier, intervention = 5, codes[0]
    result = m.build_intervention(inputs)
    assert isinstance(result, m.DealerIntervention)
    assert result.tier is m.InterventionTier(tier)
    assert result.tier.value == tier
    assert result.tier.name == TIER_NAMES[tier - 1]
    assert result.primary_action_code is actions().ActionCode(codes[0])
    assert result.intervention_action_code is actions().ActionCode(intervention)
    assert isinstance(result.test_drive_persistence, m.StagePersistence)
    assert isinstance(result.sale_persistence, m.StagePersistence)
    assert_history(result.test_drive_persistence, td)
    assert_history(result.sale_persistence, sale)
    assert tuple(x.value for x in result.persistent_stages) == stage_names
    expected_scenario = max(
        (scenarios[c] for c in stage_codes if scenarios[c] is not None), default=None
    )
    expected_worst = min((rates[i] for i in confirmed), default=None)
    expected_current = min(
        (rates[i] for i, h in enumerate((td, sale)) if h[-1] == L), default=None
    )
    for value, expected in (
        (result.max_persistent_scenario_units, expected_scenario),
        (result.worst_persistent_relative_rate, expected_worst),
        (result.worst_current_relative_rate, expected_current),
    ):
        assert value == expected
        assert value is None or isinstance(value, Fraction)
    assert result.conversion_status is p.conversion_status
    assert result.stage_diagnosis is p.stage_diagnosis
    for field in (
        "dealer_id",
        "dealer_name",
        "region",
        "month",
        "estimated_opportunity_units",
        "opportunity_rank",
        "lead_to_sale_change_pp",
    ):
        assert getattr(result, field) == getattr(inputs, field)
        assert type(getattr(result, field)) is type(getattr(inputs, field))
    assert result.persistent_stages == tuple(
        actions().FunnelStage(x) for x in stage_names
    )


# A1 — P1–P4, P6 and public vocabulary ----------------------------------------


def test_a1_public_constants_and_enums():
    m = engine()
    assert m.PERSISTENCE_WINDOW_MONTHS == m.PERSISTENCE_REQUIRED_HITS == 3
    assert {x.value for x in m.ObservationState} == set(STATES)
    assert {x.value for x in m.HistoryStatus} == {
        "insufficient_history",
        M,
        "stage_not_assessable",
        "complete",
    }
    assert [
        (x.name, x.value) for x in sorted(m.InterventionTier, key=lambda t: t.value)
    ] == list(zip(TIER_NAMES, range(1, 6)))
    assert all(
        isinstance(x.value, int) and not isinstance(x.value, bool)
        for x in m.InterventionTier
    )


@pytest.mark.parametrize("h", HISTORIES, ids=short)
def test_a1_all_125_abstract_histories(h):
    m = engine()
    obs = history(m, h)
    if shape(h) not in SHAPES:
        with pytest.raises(ValueError):
            m.evaluate_stage_persistence(obs)
    else:
        result = m.evaluate_stage_persistence(obs)
        assert isinstance(result, m.StagePersistence)
        assert_history(result, h)


@pytest.mark.parametrize(
    "bad", [None, [L, L, L], L, 3], ids=["none", "list", "str", "int"]
)
def test_a1_history_container_type(bad):
    m = engine()
    with pytest.raises(TypeError):
        m.evaluate_stage_persistence(bad)


@pytest.mark.parametrize("size", [0, 1, 2, 4, 5])
def test_a1_history_length(size):
    m = engine()
    with pytest.raises(ValueError):
        m.evaluate_stage_persistence((m.ObservationState(L),) * size)


@pytest.mark.parametrize("position", range(3))
@pytest.mark.parametrize(
    "bad",
    [L, "unsupported", None, 1, True],
    ids=["raw-valid", "raw-invalid", "none", "int", "bool"],
)
def test_a1_history_member_type(position, bad):
    m = engine()
    obs = list(history(m, (L, L, L)))
    obs[position] = bad
    with pytest.raises(TypeError):
        m.evaluate_stage_persistence(tuple(obs))


def test_a1_foreign_enum_is_not_observation_state():
    m = engine()
    with pytest.raises(TypeError):
        m.evaluate_stage_persistence((actions().StageAssessment(L),) * 3)


# A2 — P5/P6/P8, V2: exhaustive joint calendar and assessment behavior ---------


@pytest.mark.parametrize("calendar", SHAPES)
def test_a2_all_compatible_pairs(calendar):
    m = engine()
    for td, sale in itertools.product(BY_SHAPE[calendar], repeat=2):
        try:
            assert_pair_result(m, pair_inputs(m, td, sale), td, sale)
        except AssertionError as exc:
            raise AssertionError(
                f"compatible histories {short(td)}/{short(sale)}"
            ) from exc


@pytest.mark.parametrize(
    "left,right",
    [p for p in SHAPE_PAIRS if p[0] != p[1]],
    ids=[f"{a}-{b}" for a, b in SHAPE_PAIRS if a != b],
)
def test_a2_all_incompatible_pairs(left, right):
    m = engine()
    for td, sale in itertools.product(BY_SHAPE[left], BY_SHAPE[right]):
        inputs = pair_inputs(m, td, sale)
        with pytest.raises(ValueError):
            m.build_intervention(inputs)


@pytest.mark.parametrize("field", ["test_drive_history", "sale_history"])
@pytest.mark.parametrize("h", INVALID, ids=short)
def test_a2_each_stage_rejects_invalid_calendar(field, h):
    m = engine()
    # For a current available observation, choose a plan that matches it, so
    # an invalid chronology cannot be rejected merely for current mismatch.
    current = h[-1] if h[-1] in AVAILABLE else L
    td, sale = (H, H, current), (H, H, L)
    if field == "sale_history":
        td, sale = sale, td
    inputs = pair_inputs(m, td, sale)
    inputs = dataclasses.replace(inputs, **{field: history(m, h)})
    with pytest.raises(ValueError):
        m.build_intervention(inputs)


@pytest.mark.parametrize(
    "h", tuple(h for h in INVALID if h[-1] in AVAILABLE), ids=short
)
def test_a2_matching_but_impossible_calendar_is_rejected(h):
    m = engine()
    # Both histories agree on calendar availability, so a mismatch guard
    # cannot mask a missing chronology check in build_intervention.
    inputs = pair_inputs(m, h, h)
    with pytest.raises(ValueError):
        m.build_intervention(inputs)


@pytest.mark.parametrize("field", ["test_drive_history", "sale_history"])
@pytest.mark.parametrize("current", AVAILABLE)
@pytest.mark.parametrize("wrong", AVAILABLE)
def test_a2_current_assessment_mismatch(field, current, wrong):
    m = engine()
    if field == "test_drive_history":
        td, sale = (H, H, current), (H, H, L)
    else:
        td, sale = (H, H, L), (H, H, current)
    inputs = pair_inputs(m, td, sale)
    inputs = dataclasses.replace(inputs, **{field: history(m, (H, H, wrong))})
    if current == wrong:
        assert m.build_intervention(inputs) is not None
    else:
        with pytest.raises(ValueError):
            m.build_intervention(inputs)


@pytest.mark.parametrize("field", ["test_drive_history", "sale_history"])
@pytest.mark.parametrize("bad_kind", ["list", "short", "raw-member"])
def test_a2_build_validates_both_history_types(field, bad_kind):
    m = engine()
    inputs = make_inputs(m)
    good = getattr(inputs, field)
    bad = {"list": list(good), "short": good[:2], "raw-member": (H, *good[1:])}[
        bad_kind
    ]
    with pytest.raises(ValueError if bad_kind == "short" else TypeError):
        m.build_intervention(dataclasses.replace(inputs, **{field: bad}))


@pytest.mark.parametrize(
    "dealer,region_counts,change,td,sale,expected_stage",
    [
        ((100, 0, 0), (1000, 0, 0), -1.0, (L, L, H), (H, H, U), "test_drive"),
        ((100, 20, 0), (1000, 300, 0), None, (L, L, L), (L, L, H), "sale"),
    ],
    ids=["zero-drive-benchmark", "zero-sale-benchmark"],
)
def test_a2_zero_regional_rate_is_assessed_non_shortfall(
    dealer, region_counts, change, td, sale, expected_stage
):
    m = engine()
    inputs = make_inputs(
        m, dealer=dealer, region_counts=region_counts, change=change, td=td, sale=sale
    )
    stage = next(
        x for x in inputs.current_plan.stages if x.stage.value == expected_stage
    )
    assert stage.assessment.value == H and stage.relative_rate is None
    row = m.build_intervention(inputs)
    p = (
        row.test_drive_persistence
        if expected_stage == "test_drive"
        else row.sale_persistence
    )
    assert_history(p, (L, L, H))


# A3/A4 — T1/T2, A1/A2: explicit precedence and action examples ----------------


@pytest.mark.parametrize(
    "dealer,region_counts,change,td,sale,tier,primary,selected,persistent",
    [
        (
            (100, 20, None),
            (1000, 300, None),
            None,
            (L, L, L),
            (L, L, U),
            1,
            REPORT,
            REPORT,
            ("test_drive",),
        ),
        (
            (0, 20, None),
            (1000, 300, None),
            None,
            (H, H, U),
            (H, H, U),
            1,
            REPORT,
            REPORT,
            (),
        ),
        ((0, 20, 4), REGION, None, (H, H, U), (L, L, L), 1, LEAD, LEAD, ("sale",)),
        (
            (100, 20, 4),
            REGION,
            -1.0,
            (L, L, L),
            (L, L, L),
            2,
            SALE,
            SALE,
            ("test_drive", "sale"),
        ),
        (
            (100, 20, 4),
            REGION,
            -1.0,
            (L, L, L),
            (H, L, L),
            2,
            SALE,
            DRIVE,
            ("test_drive",),
        ),
        ((100, 20, 4), REGION, None, (H, L, L), (L, L, L), 2, SALE, SALE, ("sale",)),
        (
            (100, 20, 20),
            REGION,
            -1.0,
            (L, L, L),
            (H, H, H),
            3,
            DRIVE,
            DRIVE,
            ("test_drive",),
        ),
        ((100, 40, 16), REGION, None, (H, H, H), (L, L, L), 3, SALE, SALE, ("sale",)),
        (
            (100, 20, 4),
            (1000, 300, None),
            -1.0,
            (L, L, L),
            (H, H, U),
            3,
            DRIVE,
            DRIVE,
            ("test_drive",),
        ),
        ((100, 20, 4), REGION, -1.0, (H, L, L), (H, L, L), 4, SALE, DECLINE, ()),
        ((100, 20, 4), REGION, -1.0, (B, L, L), (B, L, L), 4, SALE, DECLINE, ()),
        ((100, 20, 4), REGION, None, (M, L, L), (M, L, L), 5, SALE, SALE, ()),
        ((100, 20, 4), REGION, 0.0, (H, L, L), (H, L, L), 5, SALE, SALE, ()),
        ((100, 20, 4), REGION, -0.0, (H, L, L), (H, L, L), 5, SALE, SALE, ()),
        ((100, 20, 4), REGION, 1.0, (H, L, L), (H, L, L), 5, SALE, SALE, ()),
        ((100, 40, 30), REGION, -1.0, (H, H, H), (H, H, H), 5, DECLINE, DECLINE, ()),
        (
            (100, 40, 30),
            (1000, 300, None),
            -1.0,
            (H, H, H),
            (H, H, U),
            5,
            DECLINE,
            DECLINE,
            (),
        ),
    ],
    ids=[
        "report-over-persistence",
        "report-over-lead",
        "lead-over-persistence",
        "both-over-decline",
        "primary-mismatch",
        "sale-only",
        "above-drive",
        "above-sale",
        "unavailable-persistent",
        "below-declining",
        "early-declining",
        "gap-nonpersistent",
        "zero-change",
        "negative-zero",
        "positive-change",
        "trend-only",
        "unavailable-trend-only",
    ],
)
def test_a3_a4_tier_and_intervention_action(
    dealer, region_counts, change, td, sale, tier, primary, selected, persistent
):
    m = engine()
    inputs = make_inputs(
        m, dealer=dealer, region_counts=region_counts, change=change, td=td, sale=sale
    )
    original = inputs.current_plan.actions
    row = m.build_intervention(inputs)
    assert row is not None
    assert row.tier.value == tier
    assert row.tier.name == TIER_NAMES[tier - 1]
    assert row.primary_action_code.value == primary
    assert row.intervention_action_code.value == selected
    assert tuple(x.value for x in row.persistent_stages) == persistent
    assert_history(row.test_drive_persistence, td)
    assert_history(row.sale_persistence, sale)
    assert inputs.current_plan.actions == original


@pytest.mark.parametrize(
    "td,sale",
    [((L, L, H), (L, L, H)), ((M, L, H), (M, L, H)), ((B, B, H), (B, B, H))],
    ids=["recovered", "gap", "early"],
)
def test_a3_no_current_actions_is_excluded(td, sale):
    m = engine()
    inputs = make_inputs(m, dealer=(100, 40, 30), td=td, sale=sale)
    assert inputs.current_plan.actions == ()
    assert m.build_intervention(inputs) is None


# A5 — S1–S4: exact maxima, zeros, undefined and current vs persistent severity


@pytest.mark.parametrize(
    "dealer,region_counts,td,sale,scenario,wp,wc",
    [
        (
            (100, 20, 4),
            REGION,
            (L, L, L),
            (L, L, L),
            Fraction(6),
            Fraction(2, 5),
            Fraction(2, 5),
        ),
        (
            (100, 20, 4),
            REGION,
            (L, L, L),
            (H, L, L),
            Fraction(2),
            Fraction(2, 3),
            Fraction(2, 5),
        ),
        ((100, 20, 4), REGION, (H, L, L), (H, L, L), None, None, Fraction(2, 5)),
        (
            (100, 20, 0),
            REGION,
            (L, L, L),
            (H, L, L),
            Fraction(0),
            Fraction(2, 3),
            Fraction(0),
        ),
        ((100, 0, 0), REGION, (L, L, L), (H, H, U), None, Fraction(0), Fraction(0)),
        (
            (100, 20, None),
            (1000, 300, None),
            (L, L, L),
            (H, H, U),
            None,
            Fraction(2, 3),
            Fraction(2, 3),
        ),
        (
            (100, 20, 0),
            (1000, 300, None),
            (L, L, L),
            (H, H, U),
            Fraction(0),
            Fraction(2, 3),
            Fraction(2, 3),
        ),
        (
            (0, 20, 4),
            REGION,
            (H, H, U),
            (L, L, L),
            Fraction(6),
            Fraction(2, 5),
            Fraction(2, 5),
        ),
        (
            (None, None, None),
            (None, None, None),
            (H, H, U),
            (H, H, U),
            None,
            None,
            None,
        ),
        (
            (100, 40, 16),
            REGION,
            (H, H, H),
            (L, L, L),
            Fraction(4),
            Fraction(4, 5),
            Fraction(4, 5),
        ),
    ],
    ids=[
        "max-not-sum",
        "ignore-nonpersistent",
        "none-persistent",
        "defined-zero",
        "zero-drives-undefined",
        "sales-missing-undefined",
        "zero-benchmark-unavailable",
        "data-quality-retains-sale",
        "no-current-severity",
        "sale-only",
    ],
)
def test_a5_scenario_and_severity_exact(
    dealer, region_counts, td, sale, scenario, wp, wc
):
    m = engine()
    row = build(m, dealer=dealer, region_counts=region_counts, td=td, sale=sale)
    for actual, expected in (
        (row.max_persistent_scenario_units, scenario),
        (row.worst_persistent_relative_rate, wp),
        (row.worst_current_relative_rate, wc),
    ):
        assert actual == expected
        assert actual is None or isinstance(actual, Fraction)


# A6 — R1–R3: exact keys, nulls, order and global numbering -------------------


def assert_rank(m, rows, ids):
    original = tuple(rows)
    ranked = m.rank_interventions(original)
    assert isinstance(ranked, tuple)
    assert all(isinstance(x, m.RankedIntervention) for x in ranked)
    assert tuple(x.intervention_rank for x in ranked) == tuple(range(1, len(ids) + 1))
    assert all(type(x.intervention_rank) is int for x in ranked)
    assert tuple(x.intervention.dealer_id for x in ranked) == tuple(ids)
    by_id = {r.dealer_id: r for r in original}
    assert all(x.intervention == by_id[x.intervention.dealer_id] for x in ranked)


def test_a6_empty_ranking():
    m = engine()
    assert m.rank_interventions(()) == ()


def test_a6_tier_precedence_for_all_permutations():
    m = engine()
    rows = (
        build(m, dealer_id=50, dealer=(0, 20, None), region_counts=(1000, 300, None)),
        build(
            m, dealer_id=40, dealer=(100, 20, 4), td=(L, L, L), sale=(L, L, L), rank=3
        ),
        build(m, dealer_id=30, dealer=(100, 20, 20), td=(L, L, L)),
        build(m, dealer_id=20, dealer=(100, 1, 1), change=-1.0, rank=2),
        build(m, dealer_id=10, dealer=(100, 0, 0), rank=1),
    )
    assert tuple(r.tier.value for r in rows) == (1, 2, 3, 4, 5)
    # Tier 4's opportunity is greater than tier 2's; tier 5 has severity 0.
    assert rows[3].estimated_opportunity_units > rows[1].estimated_opportunity_units
    for permutation in itertools.permutations(rows):
        assert_rank(m, permutation, (50, 40, 30, 20, 10))


def test_a6_tier1_reporting_before_lead_then_id():
    m = engine()
    rows = (
        build(m, dealer_id=1, dealer=(0, 20, 4), sale=(L, L, L)),
        build(m, dealer_id=20, dealer=(0, 20, None), region_counts=(1000, 300, None)),
        build(
            m, dealer_id=10, dealer=(None, None, None), region_counts=(None, None, None)
        ),
        build(m, dealer_id=2, dealer=(0, 20, 20)),
    )
    assert all(r.tier.value == 1 for r in rows)
    assert_rank(m, rows, (10, 20, 1, 2))


@pytest.mark.parametrize("tier", [2, 3])
def test_a6_persistent_scenario_null_zero_and_tie_order(tier):
    m = engine()
    r = (1000, 500, 500 if tier == 2 else None)

    def row(id_, d):
        return build(
            m,
            dealer_id=id_,
            dealer=d,
            region_counts=r,
            td=(L, L, L),
            rank={1: 1, 2: 2, 30: 3, 40: 4, 50: 5, 3: 6}[id_] if tier == 2 else None,
        )

    # Positive 10; tied 5 at severity 1/2 vs 4/5; zero; undefined.
    rows = (
        row(1, (100, 0, 0)),
        row(2, (100, 25, 0)),
        row(3, (100, 40, 20)),
        row(30, (100, 25, 5)),
        row(40, (100, 25, 5)),
        row(50, (100, 25, 10)),
    )
    assert all(x.tier.value == tier for x in rows)
    assert tuple(x.max_persistent_scenario_units for x in rows) == (
        None,
        0,
        5,
        5,
        5,
        10,
    )
    assert_rank(m, rows, (50, 30, 40, 3, 2, 1))
    assert_rank(m, tuple(reversed(rows)), (50, 30, 40, 3, 2, 1))


@pytest.mark.parametrize("tier", [2, 3])
@pytest.mark.parametrize("key", ["scenario", "severity"])
def test_a6_exact_float_collision_in_persistent_keys(tier, key):
    m = engine()
    n = 2**55
    r = (2 * n + 4, 2 * n + 4, 2 * n + 4 if tier == 2 else None)
    d1 = (n + 1, n, n - 1 if key == "scenario" else 0)
    d2 = (n + 2, n + 1, n if key == "scenario" else 0)
    row1 = build(
        m,
        dealer_id=20 if key == "severity" else 1,
        dealer=d1,
        region_counts=r,
        td=(L, L, L),
        rank=(2 if key == "severity" else 1) if tier == 2 else None,
    )
    row2 = build(
        m,
        dealer_id=1 if key == "severity" else 20,
        dealer=d2,
        region_counts=r,
        td=(L, L, L),
        rank=(1 if key == "severity" else 2) if tier == 2 else None,
    )
    assert row1.tier.value == row2.tier.value == tier
    if key == "scenario":
        a, b = row1.max_persistent_scenario_units, row2.max_persistent_scenario_units
        assert a == Fraction(n - 1, n) and b == Fraction(n, n + 1)
        expected = (row2.dealer_id, row1.dealer_id)
    else:
        assert (
            row1.max_persistent_scenario_units
            == row2.max_persistent_scenario_units
            == 0
        )
        a, b = row1.worst_persistent_relative_rate, row2.worst_persistent_relative_rate
        assert a == Fraction(n, n + 1) and b == Fraction(n + 1, n + 2)
        expected = (row1.dealer_id, row2.dealer_id)
    assert a < b and float(a) == float(b)
    assert_rank(m, (row1, row2), expected)
    assert_rank(m, (row2, row1), expected)


def test_a6_tier4_authoritative_rank_not_movement_or_severity():
    m = engine()
    rows = (
        build(m, dealer_id=1, dealer=(100, 1, 10), change=-10.0, rank=3),
        build(m, dealer_id=2, dealer=(100, 40, 4), change=-5.0, rank=2),
        build(m, dealer_id=30, dealer=(100, 20, 1), change=-0.1, rank=1),
    )
    assert all(x.tier.value == 4 for x in rows)
    assert_rank(m, rows, (30, 2, 1))


def test_a6_tier5_severity_zero_positive_tie_null():
    m = engine()
    rows = (
        build(m, dealer_id=1, dealer=(100, 40, 30), change=-1.0),
        build(m, dealer_id=2, dealer=(100, 20, 20)),
        build(m, dealer_id=30, dealer=(100, 20, 4), rank=2),
        build(m, dealer_id=40, dealer=(100, 20, 4), rank=3),
        build(m, dealer_id=50, dealer=(100, 0, 0), rank=1),
    )
    assert all(x.tier.value == 5 for x in rows)
    assert_rank(m, rows, (50, 30, 40, 2, 1))


def test_a6_tier5_exact_severity_collision():
    m = engine()
    n = 2**55
    r = (2 * n + 4, 2 * n + 4, 2 * n + 4)
    row1 = build(m, dealer_id=20, dealer=(n + 1, n, n), region_counts=r, rank=2)
    row2 = build(m, dealer_id=1, dealer=(n + 2, n + 1, n + 1), region_counts=r, rank=1)
    assert row1.tier.value == row2.tier.value == 5
    a, b = row1.worst_current_relative_rate, row2.worst_current_relative_rate
    assert (
        a == Fraction(n, n + 1)
        and b == Fraction(n + 1, n + 2)
        and a < b
        and float(a) == float(b)
    )
    assert_rank(m, (row2, row1), (20, 1))


# A7 — V1–V4, A3, T1: input and plan consistency ------------------------------


@pytest.mark.parametrize("bad", [None, {}, (), 1])
def test_a7_input_record_type(bad):
    m = engine()
    with pytest.raises(TypeError):
        m.build_intervention(bad)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("dealer_id", True),
        ("dealer_id", 1.0),
        ("dealer_id", "1"),
        ("dealer_id", None),
        ("dealer_name", 1),
        ("dealer_name", None),
        ("region", 1),
        ("region", None),
        ("month", 202609),
        ("month", None),
        ("current_plan", None),
        ("current_plan", {}),
        ("estimated_opportunity_units", 1),
        ("estimated_opportunity_units", True),
        ("estimated_opportunity_units", "1"),
        ("estimated_opportunity_units", Fraction(1)),
        ("opportunity_rank", True),
        ("opportunity_rank", 1.0),
        ("opportunity_rank", "1"),
        ("lead_to_sale_change_pp", 0),
        ("lead_to_sale_change_pp", False),
        ("lead_to_sale_change_pp", "0"),
        ("lead_to_sale_change_pp", Fraction(0)),
    ],
    ids=lambda v: str(v),
)
def test_a7_input_field_types(field, bad):
    m = engine()
    inputs = make_inputs(m)
    with pytest.raises(TypeError):
        m.build_intervention(dataclasses.replace(inputs, **{field: bad}))


@pytest.mark.parametrize(
    "month",
    [
        "",
        "2026-9",
        "2026-00",
        "2026-13",
        "2026-09\n",
        " 2026-09",
        "2026-09 ",
        "2026/09",
        "２０２６-09",
        "2026-０９",
        "-001-12",
        "10000-01",
        "2026-09-01",
    ],
)
def test_a7_invalid_month_format(month):
    m = engine()
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(make_inputs(m), month=month))


@pytest.mark.parametrize(
    "month,td,sale",
    [
        ("0000-01", (B, B, L), (B, B, L)),
        ("0000-02", (B, L, L), (B, L, L)),
        ("0000-12", (L, L, L), (L, L, L)),
        ("9999-12", (L, L, L), (L, L, L)),
    ],
)
def test_a7_valid_month_boundaries(month, td, sale):
    m = engine()
    row = build(m, month=month, td=td, sale=sale)
    assert row.month == month


@pytest.mark.parametrize("dealer_id", [-5, 0, 1])
def test_a7_no_new_identity_positivity_or_empty_string_rule(dealer_id):
    m = engine()
    inputs = dataclasses.replace(
        make_inputs(m, dealer_id=dealer_id, region=""), dealer_name=""
    )
    result = m.build_intervention(inputs)
    assert (result.dealer_id, result.dealer_name, result.region) == (dealer_id, "", "")


@pytest.mark.parametrize(
    "field", ["estimated_opportunity_units", "lead_to_sale_change_pp"]
)
@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf")], ids=["nan", "inf", "minus-inf"]
)
def test_a7_nonfinite_display_values(field, bad):
    m = engine()
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(make_inputs(m), **{field: bad}))


@pytest.mark.parametrize(
    "units,rank",
    [
        (None, 1),
        (1.0, None),
        (None, None),
        (0.0, 1),
        (-0.0, 1),
        (-1.0, 1),
        (1.0, 0),
        (1.0, -1),
    ],
)
def test_a7_inconsistent_opportunity_for_below(units, rank):
    m = engine()
    with pytest.raises(ValueError):
        m.build_intervention(
            dataclasses.replace(
                make_inputs(m), estimated_opportunity_units=units, opportunity_rank=rank
            )
        )


@pytest.mark.parametrize(
    "dealer,region_counts",
    [
        ((100, 20, 20), REGION),
        ((100, 20, None), (1000, 300, None)),
        ((100, 20, 4), (1000, 300, None)),
    ],
    ids=["above", "undefined", "benchmark-unavailable"],
)
def test_a7_opportunity_only_when_below(dealer, region_counts):
    m = engine()
    inputs = make_inputs(m, dealer=dealer, region_counts=region_counts)
    with pytest.raises(ValueError):
        m.build_intervention(
            dataclasses.replace(
                inputs, estimated_opportunity_units=1.0, opportunity_rank=1
            )
        )


def test_a7_tier4_missing_opportunity_rank_is_a_contradiction():
    m = engine()
    inputs = make_inputs(m, change=-1.0)
    assert inputs.estimated_opportunity_units is not None
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(inputs, opportunity_rank=None))


def test_a7_positive_display_metadata_is_passed_through_not_recomputed():
    m = engine()
    # Deliberately supplied boundary metadata: the pure interface does not
    # rederive legacy values. This is not a database-parity fixture.
    inputs = dataclasses.replace(
        make_inputs(m), estimated_opportunity_units=1e-30, opportunity_rank=987
    )
    result = m.build_intervention(inputs)
    assert result.estimated_opportunity_units == 1e-30
    assert result.opportunity_rank == 987
    assert type(result.estimated_opportunity_units) is float
    assert type(result.opportunity_rank) is int


@pytest.mark.parametrize("bad", [None, 0.0, -0.0, 1.0])
def test_a7_decline_action_requires_strictly_negative_movement(bad):
    m = engine()
    inputs = make_inputs(m, change=-1.0)
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(inputs, lead_to_sale_change_pp=bad))


def test_a7_negative_movement_requires_decline_action():
    m = engine()
    inputs = make_inputs(m)
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(inputs, lead_to_sale_change_pp=-1.0))


@pytest.mark.parametrize(
    "dealer,region_counts",
    [
        ((0, 20, 4), REGION),
        ((100, 20, None), (1000, 300, None)),
        ((None, None, 4), (None, None, 150)),
    ],
)
def test_a7_nonnull_movement_requires_defined_current_rate(dealer, region_counts):
    m = engine()
    inputs = make_inputs(m, dealer=dealer, region_counts=region_counts)
    with pytest.raises(ValueError):
        m.build_intervention(dataclasses.replace(inputs, lead_to_sale_change_pp=0.0))


@pytest.mark.parametrize("change", [-1e-30, 0.0, -0.0, 1e-30])
def test_a7_tiny_and_zero_movement_passes_through(change):
    m = engine()
    row = build(m, change=change)
    assert row.lead_to_sale_change_pp == change
    assert row.tier.value == (4 if change < 0 else 5)
    assert type(row.lead_to_sale_change_pp) is float


@pytest.mark.parametrize(
    "kind",
    ["invalid-history", "invalid-opportunity", "invalid-movement", "invalid-plan"],
)
def test_a7_validation_precedes_no_action_exclusion(kind):
    m = engine()
    inputs = make_inputs(m, dealer=(100, 40, 30))
    assert inputs.current_plan.actions == ()
    if kind == "invalid-history":
        inputs = dataclasses.replace(inputs, test_drive_history=history(m, (H, B, H)))
    elif kind == "invalid-opportunity":
        inputs = dataclasses.replace(
            inputs, estimated_opportunity_units=1.0, opportunity_rank=1
        )
    elif kind == "invalid-movement":
        inputs = dataclasses.replace(inputs, lead_to_sale_change_pp=-1.0)
    else:
        a = actions()
        stage = dataclasses.replace(
            inputs.current_plan.stages[0], reason=a.ReasonCode.DEALER_ZERO_LEADS
        )
        inputs = dataclasses.replace(
            inputs,
            current_plan=dataclasses.replace(
                inputs.current_plan, stages=(stage, inputs.current_plan.stages[1])
            ),
        )
    with pytest.raises(ValueError):
        m.build_intervention(inputs)


def with_plan(inputs, **changes):
    return dataclasses.replace(
        inputs, current_plan=dataclasses.replace(inputs.current_plan, **changes)
    )


@pytest.mark.parametrize(
    "kind,error",
    [
        ("stages-list", TypeError),
        ("stages-empty", ValueError),
        ("stages-one", ValueError),
        ("stages-three", ValueError),
        ("stages-reversed", ValueError),
        ("stages-duplicate", ValueError),
        ("stage-object", TypeError),
        ("actions-list", TypeError),
        ("action-object", TypeError),
        ("status-raw", TypeError),
        ("status-none", TypeError),
        ("diagnosis-raw", TypeError),
        ("rates-object", TypeError),
    ],
    ids=[
        "stages-list",
        "stages-empty",
        "stages-one",
        "stages-three",
        "stages-reversed",
        "stages-duplicate",
        "stage-object",
        "actions-list",
        "action-object",
        "status-raw",
        "status-none",
        "diagnosis-raw",
        "rates-object",
    ],
)
def test_a7_plan_shape_and_enum_types(kind, error):
    m = engine()
    inputs = make_inputs(m)
    p = inputs.current_plan
    changes = {
        "stages-list": {"stages": list(p.stages)},
        "stages-empty": {"stages": ()},
        "stages-one": {"stages": p.stages[:1]},
        "stages-three": {"stages": (*p.stages, p.stages[0])},
        "stages-reversed": {"stages": tuple(reversed(p.stages))},
        "stages-duplicate": {"stages": (p.stages[0], p.stages[0])},
        "stage-object": {"stages": (None, p.stages[1])},
        "actions-list": {"actions": list(p.actions)},
        "action-object": {"actions": (None, *p.actions[1:])},
        "status-raw": {"conversion_status": L},
        "status-none": {"conversion_status": None},
        "diagnosis-raw": {"stage_diagnosis": "sale"},
        "rates-object": {"rates": None},
    }[kind]
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, **changes))


@pytest.mark.parametrize("stage_index", [0, 1])
@pytest.mark.parametrize(
    "kind,error",
    [
        ("stage-raw", TypeError),
        ("assessment-raw", TypeError),
        ("assessment-none", TypeError),
        ("reason-raw", TypeError),
        ("assessed-reason", ValueError),
        ("below-null", ValueError),
        ("relative-float", TypeError),
        ("relative-int", TypeError),
        ("below-negative", ValueError),
        ("below-equal", ValueError),
        ("below-above", ValueError),
    ],
    ids=[
        "stage-raw",
        "assessment-raw",
        "assessment-none",
        "reason-raw",
        "assessed-reason",
        "below-null",
        "relative-float",
        "relative-int",
        "below-negative",
        "below-equal",
        "below-above",
    ],
)
def test_a7_each_below_stage_evidence_validation(stage_index, kind, error):
    m = engine()
    a = actions()
    inputs = make_inputs(m, td=(L, L, L), sale=(L, L, L))
    stages = list(inputs.current_plan.stages)
    x = stages[stage_index]
    change = {
        "stage-raw": {"stage": x.stage.value},
        "assessment-raw": {"assessment": L},
        "assessment-none": {"assessment": None},
        "reason-raw": {"reason": "DEALER_ZERO_LEADS"},
        "assessed-reason": {"reason": a.ReasonCode.DEALER_ZERO_LEADS},
        "below-null": {"relative_rate": None},
        "relative-float": {"relative_rate": 0.5},
        "relative-int": {"relative_rate": 0},
        "below-negative": {"relative_rate": Fraction(-1)},
        "below-equal": {"relative_rate": Fraction(1)},
        "below-above": {"relative_rate": Fraction(2)},
    }[kind]
    stages[stage_index] = dataclasses.replace(x, **change)
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, stages=tuple(stages)))


@pytest.mark.parametrize("stage_index", [0, 1])
@pytest.mark.parametrize(
    "kind,error",
    [("reason", ValueError), ("below-one", ValueError), ("float", TypeError)],
    ids=["reason", "below-one", "float"],
)
def test_a7_at_or_above_evidence(stage_index, kind, error):
    m = engine()
    a = actions()
    inputs = make_inputs(m, dealer=(100, 40, 30), change=-1.0)
    stages = list(inputs.current_plan.stages)
    change = {
        "reason": {"reason": a.ReasonCode.DEALER_LEADS_MISSING},
        "below-one": {"relative_rate": Fraction(1, 2)},
        "float": {"relative_rate": 1.0},
    }[kind]
    stages[stage_index] = dataclasses.replace(stages[stage_index], **change)
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, stages=tuple(stages)))


@pytest.mark.parametrize("stage_index", [0, 1])
@pytest.mark.parametrize(
    "kind,error",
    [
        ("reason-missing", ValueError),
        ("reason-raw", TypeError),
        ("relative-defined", ValueError),
    ],
    ids=["reason-missing", "reason-raw", "relative-defined"],
)
def test_a7_unassessable_stage_evidence(stage_index, kind, error):
    m = engine()
    inputs = make_inputs(m, dealer=(None, None, None), region_counts=(None, None, None))
    stages = list(inputs.current_plan.stages)
    change = {
        "reason-missing": {"reason": None},
        "reason-raw": {"reason": "DEALER_LEADS_MISSING"},
        "relative-defined": {"relative_rate": Fraction(0)},
    }[kind]
    stages[stage_index] = dataclasses.replace(stages[stage_index], **change)
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, stages=tuple(stages)))


@pytest.mark.parametrize(
    "kind,error",
    [
        ("no-stage-reviews", ValueError),
        ("missing-drive", ValueError),
        ("missing-sale", ValueError),
        ("duplicate-code", ValueError),
        ("sequence-zero", ValueError),
        ("sequence-gap", ValueError),
        ("sequence-duplicate", ValueError),
        ("sequence-bool", TypeError),
        ("sequence-float", TypeError),
        ("code-raw", TypeError),
        ("category-raw", TypeError),
        ("category-mismatch", ValueError),
        ("stage-raw", TypeError),
        ("stage-mismatch", ValueError),
        ("stage-null", ValueError),
    ],
    ids=[
        "no-stage-reviews",
        "missing-drive",
        "missing-sale",
        "duplicate-code",
        "sequence-zero",
        "sequence-gap",
        "sequence-duplicate",
        "sequence-bool",
        "sequence-float",
        "code-raw",
        "category-raw",
        "category-mismatch",
        "stage-raw",
        "stage-mismatch",
        "stage-null",
    ],
)
def test_a7_stage_review_membership_and_sequence(kind, error):
    m = engine()
    a = actions()
    inputs = make_inputs(m, td=(L, L, L), sale=(L, L, L))
    sale, drive = inputs.current_plan.actions
    if kind == "no-stage-reviews":
        items = ()
    elif kind == "missing-drive":
        items = (sale,)
    elif kind == "missing-sale":
        items = (dataclasses.replace(drive, sequence=1),)
    elif kind == "duplicate-code":
        items = (
            sale,
            dataclasses.replace(sale, sequence=2),
            dataclasses.replace(drive, sequence=3),
        )
    elif kind in ("sequence-gap", "sequence-duplicate"):
        items = (
            sale,
            dataclasses.replace(drive, sequence=3 if kind == "sequence-gap" else 1),
        )
    else:
        change = {
            "sequence-zero": {"sequence": 0},
            "sequence-bool": {"sequence": True},
            "sequence-float": {"sequence": 1.0},
            "code-raw": {"code": SALE},
            "category-raw": {"category": "benchmark_gap"},
            "category-mismatch": {"category": a.ActionCategory.TREND},
            "stage-raw": {"stage": "sale"},
            "stage-mismatch": {"stage": a.FunnelStage.TEST_DRIVE},
            "stage-null": {"stage": None},
        }[kind]
        items = (dataclasses.replace(sale, **change), drive)
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, actions=items))


@pytest.mark.parametrize("extra_stage", ["test_drive", "sale"])
def test_a7_review_for_non_below_stage_rejected(extra_stage):
    m = engine()
    p = plan((100, 20, 4))
    extra = next(x for x in p.actions if x.stage.value == extra_stage)
    dealer = (100, 40, 4) if extra_stage == "test_drive" else (100, 20, 20)
    inputs = make_inputs(m, dealer=dealer)
    items = (*inputs.current_plan.actions, dataclasses.replace(extra, sequence=2))
    with pytest.raises(ValueError):
        m.build_intervention(with_plan(inputs, actions=items))


@pytest.mark.parametrize("which", [DRIVE, SALE])
@pytest.mark.parametrize(
    "kind,error",
    [
        ("status-raw", TypeError),
        ("units-null", ValueError),
        ("units-negative", ValueError),
        ("units-float", TypeError),
        ("units-int", TypeError),
        ("reason-set", ValueError),
        ("not-applicable", ValueError),
    ],
    ids=[
        "status-raw",
        "units-null",
        "units-negative",
        "units-float",
        "units-int",
        "reason-set",
        "not-applicable",
    ],
)
def test_a7_estimated_scenario_consistency(which, kind, error):
    m = engine()
    a = actions()
    inputs = make_inputs(m)
    change = {
        "status-raw": {"scenario_status": "estimated"},
        "units-null": {"scenario_units": None},
        "units-negative": {"scenario_units": Fraction(-1)},
        "units-float": {"scenario_units": 2.0},
        "units-int": {"scenario_units": 2},
        "reason-set": {"scenario_reason": a.ReasonCode.DEALER_SALES_MISSING},
        "not-applicable": {
            "scenario_status": a.ScenarioStatus.NOT_APPLICABLE,
            "scenario_units": None,
        },
    }[kind]
    items = tuple(
        dataclasses.replace(x, **change) if x.code.value == which else x
        for x in inputs.current_plan.actions
    )
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, actions=items))


@pytest.mark.parametrize(
    "kind,error",
    [
        ("units-present", ValueError),
        ("reason-absent", ValueError),
        ("reason-wrong", ValueError),
        ("reason-raw", TypeError),
    ],
    ids=["units-present", "reason-absent", "reason-wrong", "reason-raw"],
)
def test_a7_undefined_scenario_consistency(kind, error):
    m = engine()
    a = actions()
    inputs = make_inputs(m, dealer=(100, 0, 0), td=(L, L, L))
    change = {
        "units-present": {"scenario_units": Fraction(0)},
        "reason-absent": {"scenario_reason": None},
        "reason-wrong": {
            "scenario_reason": a.ReasonCode.REGIONAL_BENCHMARK_UNAVAILABLE
        },
        "reason-raw": {"scenario_reason": "DEALER_ZERO_TEST_DRIVES"},
    }[kind]
    items = (dataclasses.replace(inputs.current_plan.actions[0], **change),)
    with pytest.raises(error):
        m.build_intervention(with_plan(inputs, actions=items))


@pytest.mark.parametrize("code", [REPORT, LEAD, DECLINE])
@pytest.mark.parametrize("kind", ["units", "reason", "status", "stage"])
def test_a7_nonstage_action_scenario_consistency(code, kind):
    m = engine()
    a = actions()
    kwargs = {
        REPORT: {"dealer": (None, None, None), "region_counts": (None, None, None)},
        LEAD: {"dealer": (0, 20, 20)},
        DECLINE: {"dealer": (100, 40, 30), "change": -1.0},
    }[code]
    inputs = make_inputs(m, **kwargs)
    change = {
        "units": {"scenario_units": Fraction(0)},
        "reason": {"scenario_reason": a.ReasonCode.DEALER_SALES_MISSING},
        "status": {"scenario_status": a.ScenarioStatus.ESTIMATED},
        "stage": {"stage": a.FunnelStage.SALE},
    }[kind]
    items = (dataclasses.replace(inputs.current_plan.actions[0], **change),)
    with pytest.raises(ValueError):
        m.build_intervention(with_plan(inputs, actions=items))


# A6 supplementary: authority rank beats a collision in display opportunity.
def test_a6_tier4_does_not_sort_by_display_opportunity():
    m = engine()
    n = 2**55
    region = (4 * n, 4 * n, 4 * n - 1)
    row1 = build(
        m, dealer_id=20, dealer=(n, n, n - 2), region_counts=region, change=-1.0, rank=1
    )
    row2 = build(
        m,
        dealer_id=1,
        dealer=(n + 1, n + 1, n - 1),
        region_counts=region,
        change=-1.0,
        rank=2,
    )
    assert row1.tier.value == row2.tier.value == 4
    assert Fraction(2) - Fraction(n, 4 * n) > Fraction(2) - Fraction(n + 1, 4 * n)
    assert row1.estimated_opportunity_units == row2.estimated_opportunity_units
    assert_rank(m, (row2, row1), (20, 1))


# A8 — V5: ranking validation, including mandatory vs legitimate null keys ---


@pytest.mark.parametrize(
    "kind", ["none", "list", "nonrecord", "string", "nested-tuple"]
)
def test_a8_invalid_ranking_batch_type(kind):
    m = engine()
    row = build(m)
    bad = {
        "none": None,
        "list": [row],
        "nonrecord": (row, None),
        "string": "row",
        "nested-tuple": ((row,),),
    }[kind]
    with pytest.raises(TypeError):
        m.rank_interventions(bad)


@pytest.mark.parametrize(
    "kind", ["same-record-twice", "same-id-different-tier", "mixed-months"]
)
def test_a8_ranking_batch_identity_and_month(kind):
    m = engine()
    row = build(m)
    if kind == "same-record-twice":
        other = row
    elif kind == "same-id-different-tier":
        other = build(m, td=(L, L, L))
    else:
        other = build(m, dealer_id=2, month="2026-08")
    with pytest.raises(ValueError):
        m.rank_interventions((row, other))


@pytest.mark.parametrize(
    "field,bad,error",
    [
        ("dealer_id", True, TypeError),
        ("dealer_id", "1", TypeError),
        ("month", None, TypeError),
        ("month", "2026-13", ValueError),
        ("tier", 1, TypeError),
        ("tier", "DATA_QUALITY", TypeError),
        ("tier", None, TypeError),
    ],
)
def test_a8_ranking_record_identity_types(field, bad, error):
    m = engine()
    with pytest.raises(error):
        m.rank_interventions((dataclasses.replace(build(m), **{field: bad}),))


@pytest.mark.parametrize("tier", [2, 3])
@pytest.mark.parametrize(
    "field,bad,error",
    [
        ("max_persistent_scenario_units", Fraction(-1), ValueError),
        ("max_persistent_scenario_units", 0.0, TypeError),
        ("max_persistent_scenario_units", 0, TypeError),
        ("worst_persistent_relative_rate", None, ValueError),
        ("worst_persistent_relative_rate", Fraction(-1), ValueError),
        ("worst_persistent_relative_rate", Fraction(1), ValueError),
        ("worst_persistent_relative_rate", Fraction(2), ValueError),
        ("worst_persistent_relative_rate", 0.5, TypeError),
        ("worst_persistent_relative_rate", 0, TypeError),
    ],
)
def test_a8_persistent_ranking_key_validation(tier, field, bad, error):
    m = engine()
    row = build(m, dealer=(100, 20, 4) if tier == 2 else (100, 20, 20), td=(L, L, L))
    assert row.tier.value == tier
    with pytest.raises(error):
        m.rank_interventions((dataclasses.replace(row, **{field: bad}),))


@pytest.mark.parametrize(
    "bad,error",
    [
        (None, ValueError),
        (0, ValueError),
        (-1, ValueError),
        (True, TypeError),
        (1.0, TypeError),
        ("1", TypeError),
    ],
)
def test_a8_tier4_requires_valid_rank(bad, error):
    m = engine()
    row = build(m, change=-1.0)
    assert row.tier.value == 4
    with pytest.raises(error):
        m.rank_interventions((dataclasses.replace(row, opportunity_rank=bad),))


@pytest.mark.parametrize(
    "bad,error",
    [
        (Fraction(-1), ValueError),
        (Fraction(1), ValueError),
        (Fraction(2), ValueError),
        (0.5, TypeError),
        (0, TypeError),
    ],
)
def test_a8_tier5_severity_key_validation(bad, error):
    m = engine()
    row = build(m)
    assert row.tier.value == 5
    with pytest.raises(error):
        m.rank_interventions(
            (dataclasses.replace(row, worst_current_relative_rate=bad),)
        )


@pytest.mark.parametrize(
    "kind,error", [("raw", TypeError), ("unrelated", ValueError), ("null", TypeError)]
)
def test_a8_tier1_ordering_code_validation(kind, error):
    m = engine()
    row = build(m, dealer=(None, None, None), region_counts=(None, None, None))
    bad = {
        "raw": REPORT,
        "unrelated": actions().ActionCode.SALE_CONVERSION_REVIEW,
        "null": None,
    }[kind]
    with pytest.raises(error):
        m.rank_interventions((dataclasses.replace(row, intervention_action_code=bad),))


# A9 — §8: public record shape, immutability and purity -----------------------


def test_a9_public_frozen_dataclass_fields():
    m = engine()
    expected = {
        "StagePersistence": (
            "history_status",
            "below_months",
            "assessed_months",
            "persistent",
        ),
        "InterventionInputs": (
            "dealer_id",
            "dealer_name",
            "region",
            "month",
            "current_plan",
            "test_drive_history",
            "sale_history",
            "estimated_opportunity_units",
            "opportunity_rank",
            "lead_to_sale_change_pp",
        ),
        "DealerIntervention": (
            "dealer_id",
            "dealer_name",
            "region",
            "month",
            "tier",
            "conversion_status",
            "primary_action_code",
            "intervention_action_code",
            "stage_diagnosis",
            "test_drive_persistence",
            "sale_persistence",
            "persistent_stages",
            "max_persistent_scenario_units",
            "worst_persistent_relative_rate",
            "worst_current_relative_rate",
            "estimated_opportunity_units",
            "opportunity_rank",
            "lead_to_sale_change_pp",
        ),
        "RankedIntervention": ("intervention_rank", "intervention"),
    }
    for name, fields in expected.items():
        cls = getattr(m, name)
        assert dataclasses.is_dataclass(cls)
        assert cls.__dataclass_params__.frozen
        assert {x.name for x in dataclasses.fields(cls)} == set(fields)
        assert len(dataclasses.fields(cls)) == len(fields)


def test_a9_frozen_instances_and_tuple_collections():
    m = engine()
    inputs = make_inputs(m, td=(L, L, L), sale=(L, L, L))
    p = m.evaluate_stage_persistence(observations=inputs.test_drive_history)
    result = m.build_intervention(inputs=inputs)
    ranked = m.rank_interventions(interventions=(result,))
    assert isinstance(inputs.test_drive_history, tuple)
    assert isinstance(inputs.sale_history, tuple)
    assert isinstance(result.persistent_stages, tuple)
    assert isinstance(result.test_drive_persistence, m.StagePersistence)
    assert isinstance(result.sale_persistence, m.StagePersistence)
    assert isinstance(ranked, tuple)
    for instance, field, value in (
        (inputs, "dealer_id", 2),
        (p, "persistent", False),
        (result, "dealer_id", 2),
        (ranked[0], "intervention_rank", 2),
    ):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(instance, field, value)


def test_a9_no_input_mutation_or_cross_call_state():
    m = engine()
    inputs = make_inputs(m, td=(L, L, L), sale=(L, L, L))
    import copy

    before = copy.deepcopy(inputs)
    first = m.build_intervention(inputs)
    other = build(m, dealer_id=2, dealer=(100, 40, 30), change=-1.0)
    ranked = m.rank_interventions((other, first))
    assert m.build_intervention(inputs) == first
    assert inputs == before
    assert ranked == m.rank_interventions((other, first))
    assert_rank(m, (other, first), (1, 2))


def test_a9_imports_only_stdlib_and_actions():
    m = engine()
    tree = ast.parse(pathlib.Path(m.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module is not None
            modules = [node.module.split(".")[0]]
        else:
            continue
        assert set(modules) <= sys.stdlib_module_names | {"actions"}
    # Module-level mutable containers are prohibited; do not inspect imported
    # modules' or enum/dataclass classes' own internal implementation state.
    assert not [
        name
        for name, value in vars(m).items()
        if not name.startswith("__") and isinstance(value, (list, dict, set, bytearray))
    ]


def test_a9_common_io_clock_environment_randomness_guards(monkeypatch):
    m = engine()
    inputs = make_inputs(m, td=(L, L, L), sale=(L, L, L))

    def forbidden(*args, **kwargs):
        raise AssertionError("pure intervention engine accessed external state")

    class ForbiddenEnvironment:
        __getitem__ = get = __contains__ = __iter__ = forbidden

    with monkeypatch.context() as guard:
        guard.setattr(builtins, "open", forbidden)
        guard.setattr(pathlib.Path, "open", forbidden)
        guard.setattr(os, "getenv", forbidden)
        guard.setattr(os, "environ", ForbiddenEnvironment())
        guard.setattr(time, "time", forbidden)
        guard.setattr(random, "random", forbidden)
        guard.setattr(socket, "socket", forbidden)
        persistence = m.evaluate_stage_persistence(inputs.test_drive_history)
        result = m.build_intervention(inputs)
        ranked = m.rank_interventions((result,))
    assert persistence.persistent is True
    assert ranked[0].intervention == result


def test_a4_equal_scenarios_preserve_day37_first_stage():
    m = engine()
    inputs = make_inputs(
        m,
        dealer=(1000, 120, 24),
        change=-1.0,
        td=(L, L, L),
        sale=(L, L, L),
    )
    p = inputs.current_plan
    assert p.stage_diagnosis.value == "both"
    assert tuple(s.relative_rate for s in p.stages) == (Fraction(2, 5),) * 2
    assert tuple(a.code.value for a in p.actions) == (DRIVE, SALE, DECLINE)
    assert tuple(a.scenario_units for a in p.actions) == (
        Fraction(36),
        Fraction(36),
        None,
    )
    row = m.build_intervention(inputs)
    assert row.tier is m.InterventionTier(2)
    assert row.primary_action_code is actions().ActionCode(DRIVE)
    assert row.intervention_action_code is actions().ActionCode(DRIVE)
    assert row.persistent_stages == tuple(
        actions().FunnelStage(s) for s in ("test_drive", "sale")
    )
    assert row.max_persistent_scenario_units == Fraction(36)
    assert isinstance(row.max_persistent_scenario_units, Fraction)


@pytest.mark.parametrize("month", ["2026-1", "2026-010"])
def test_a7_variable_width_month_rejected_at_both_boundaries(month):
    m = engine()
    inputs = dataclasses.replace(make_inputs(m), month=month)
    row = dataclasses.replace(build(m), month=month)
    with pytest.raises(ValueError):
        m.build_intervention(inputs)
    with pytest.raises(ValueError):
        m.rank_interventions((row,))


@pytest.mark.parametrize("tier", [4, 5])
def test_a6_equal_primary_keys_use_dealer_id_in_both_orders(tier):
    m = engine()
    change = -1.0 if tier == 4 else None
    high = build(m, dealer_id=20, change=change, rank=1)
    low = build(m, dealer_id=10, change=change, rank=1 if tier == 4 else 2)
    assert high.tier.value == low.tier.value == tier
    assert high.worst_current_relative_rate == low.worst_current_relative_rate
    if tier == 4:
        # Equal authoritative ranks are constructed pure-interface inputs.
        # The database's ROW_NUMBER normally makes them unique.
        assert high.opportunity_rank == low.opportunity_rank == 1
    assert_rank(m, (high, low), (10, 20))
    assert_rank(m, (low, high), (10, 20))
