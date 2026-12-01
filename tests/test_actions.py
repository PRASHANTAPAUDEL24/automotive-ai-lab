"""Day 37A RED tests for the pure dealer action engine (src/actions.py).

Purpose:
    Pin the frozen Day 37 contract for the pure rules layer before any
    implementation exists: catalog, input validation, conversion status,
    stage assessment, diagnosis, eligibility, impact scenarios, ordering and
    exact rates (contract IDs A1-A16).

Contract:
    actions.py is a pure module. It decides everything from integer counts
    with exact Fraction arithmetic and never imports database, web or
    pandas code. Funnel ratios are same-month operational measures, not
    customer-cohort probabilities. Actions name areas for managerial
    investigation, not proven causes, and scenarios are single-step what-ifs
    for the month, not forecasts.

Rules:
    The new module is resolved inside each test through actions() so that
    collection succeeds while actions.py is missing; every test then fails
    on its own with ModuleNotFoundError. Parametrize values are plain
    strings and ints. Enum members are compared through their .value.

How to run:
    python -m pytest tests/test_actions.py -q
"""

import ast
import dataclasses
import importlib
import itertools
import math
import pathlib
import re
from fractions import Fraction
from types import MappingProxyType

import pytest

M = 2**31 - 1

# Regional benchmark used by most cases: 30% test-drive rate,
# 50% drive-to-sale rate, 15% lead-to-sale rate.
REGION = (1000, 300, 150)

CODES = [
    "DATA_REPORTING_CHECK",
    "LEAD_ACTIVITY_CHECK",
    "TEST_DRIVE_CONVERSION_REVIEW",
    "SALE_CONVERSION_REVIEW",
    "CONVERSION_DECLINE_REVIEW",
]

TITLES = {
    "DATA_REPORTING_CHECK": "Check monthly data reporting",
    "LEAD_ACTIVITY_CHECK": "Check lead activity",
    "TEST_DRIVE_CONVERSION_REVIEW": "Review lead-to-test-drive conversion",
    "SALE_CONVERSION_REVIEW": "Review test-drive-to-sale conversion",
    "CONVERSION_DECLINE_REVIEW": "Review month-over-month conversion decline",
}

PROMPTS = {
    "DATA_REPORTING_CHECK": (
        "Lead or sales records are missing for this month. Confirm reporting "
        "is complete before drawing conclusions about conversion."
    ),
    "LEAD_ACTIVITY_CHECK": (
        "No leads are recorded for this month. Confirm whether lead intake "
        "or lead recording needs attention."
    ),
    "TEST_DRIVE_CONVERSION_REVIEW": (
        "The test-drive rate is below the regional rate. Areas to look into "
        "include lead follow-up and test-drive booking."
    ),
    "SALE_CONVERSION_REVIEW": (
        "The drive-to-sale rate is below the regional rate. Areas to look "
        "into include post-drive follow-up and closing."
    ),
    "CONVERSION_DECLINE_REVIEW": (
        "Lead-to-sale conversion is lower than in the prior month. Look into "
        "what changed between the two months."
    ),
}

RATE_FIELDS = [
    "dealer_test_drive_rate_pct",
    "dealer_drive_to_sale_pct",
    "dealer_lead_to_sale_pct",
    "regional_test_drive_rate_pct",
    "regional_drive_to_sale_pct",
    "regional_lead_to_sale_pct",
]


def actions():
    """Resolve the module under test at call time (deferred import)."""
    return importlib.import_module("actions")


def make_inputs(dealer, region=REGION, change=None):
    module = actions()
    return module.ActionInputs(
        dealer=module.FunnelCounts(
            leads=dealer[0], test_drives=dealer[1], units_sold=dealer[2]
        ),
        region=module.FunnelCounts(
            leads=region[0], test_drives=region[1], units_sold=region[2]
        ),
        lead_to_sale_change_pp=change,
    )


def plan(dealer, region=REGION, change=None):
    return actions().build_action_plan(make_inputs(dealer, region, change))


def codes(result):
    return [item.code.value for item in result.actions]


def action(result, code):
    matches = [item for item in result.actions if item.code.value == code]
    assert len(matches) == 1, codes(result)
    return matches[0]


def stage(result, name):
    matches = [item for item in result.stages if item.stage.value == name]
    assert len(matches) == 1
    return matches[0]


def value(member):
    return None if member is None else member.value


def oracle_diagnosis(dealer, region):
    """Independent exact diagnosis when both stages are below benchmark."""
    leads, test_drives, units = dealer
    regional_leads, regional_test_drives, regional_units = region
    test_drive_ratio = Fraction(
        test_drives * regional_leads, leads * regional_test_drives
    )
    sale_ratio = Fraction(units * regional_test_drives, test_drives * regional_units)
    if test_drive_ratio < sale_ratio:
        return "test_drive"
    if test_drive_ratio > sale_ratio:
        return "sale"
    return "both"


def oracle_scenario(code, dealer, region):
    """Independent exact single-step scenario for a fired stage review."""
    leads, test_drives, units = dealer
    regional_leads, regional_test_drives, regional_units = region
    if code == "SALE_CONVERSION_REVIEW":
        return Fraction(test_drives * regional_units, regional_test_drives) - units
    if test_drives == 0:
        return None
    test_drive_rate = Fraction(regional_test_drives, regional_leads)
    drive_to_sale_rate = Fraction(units, test_drives)
    return leads * test_drive_rate * drive_to_sale_rate - units


def grid_plans():
    """Every dealer and region count triple in 0..4 (15,625 plans)."""
    triples = list(itertools.product(range(5), repeat=3))
    for dealer in triples:
        for region in triples:
            yield dealer, region, plan(dealer, region)


# A1: catalog contents ------------------------------------------------------


def test_a1_action_code_has_exactly_the_five_contract_members():
    assert sorted(member.value for member in actions().ActionCode) == sorted(CODES)
    assert all(member.name == member.value for member in actions().ActionCode)


def test_a1_catalog_keys_equal_the_action_code_enum():
    module = actions()
    assert set(module.ACTION_CATALOG) == set(module.ActionCode)


@pytest.mark.parametrize(
    "code, category, stage_name",
    [
        ("DATA_REPORTING_CHECK", "data_quality", None),
        ("LEAD_ACTIVITY_CHECK", "data_quality", None),
        ("TEST_DRIVE_CONVERSION_REVIEW", "benchmark_gap", "test_drive"),
        ("SALE_CONVERSION_REVIEW", "benchmark_gap", "sale"),
        ("CONVERSION_DECLINE_REVIEW", "trend", None),
    ],
)
def test_a1_catalog_category_and_stage(code, category, stage_name):
    module = actions()
    definition = module.ACTION_CATALOG[module.ActionCode(code)]
    assert definition.category.value == category
    assert value(definition.stage) == stage_name


@pytest.mark.parametrize("code", CODES)
def test_a1_catalog_wording_is_the_frozen_text(code):
    module = actions()
    definition = module.ACTION_CATALOG[module.ActionCode(code)]
    assert definition.title == TITLES[code]
    assert definition.investigation_prompt == PROMPTS[code]


def test_a1_catalog_titles_are_unique():
    titles = [item.title for item in actions().ACTION_CATALOG.values()]
    assert len(set(titles)) == len(titles) == 5


# A2: catalog immutability --------------------------------------------------


def test_a2_catalog_is_a_read_only_mapping():
    module = actions()
    catalog = module.ACTION_CATALOG
    code = module.ActionCode("DATA_REPORTING_CHECK")
    assert isinstance(catalog, MappingProxyType)
    with pytest.raises(TypeError):
        catalog[code] = catalog[code]
    with pytest.raises(TypeError):
        del catalog[code]
    assert len(catalog) == 5


def test_a2_action_definition_is_frozen():
    module = actions()
    definition = module.ACTION_CATALOG[module.ActionCode("LEAD_ACTIVITY_CHECK")]
    with pytest.raises(dataclasses.FrozenInstanceError):
        definition.title = "changed"
    assert definition.title == TITLES["LEAD_ACTIVITY_CHECK"]


def test_a2_plan_outputs_are_frozen_and_use_tuples():
    result = plan((100, 20, 4), change=-1.0)
    assert isinstance(result.stages, tuple)
    assert isinstance(result.actions, tuple)
    assert all(isinstance(item.missing_fields, tuple) for item in result.actions)
    frozen_targets = [
        (result, "conversion_status"),
        (result.rates, "dealer_lead_to_sale_pct"),
        (result.stages[0], "assessment"),
        (result.actions[0], "sequence"),
    ]
    for target, field in frozen_targets:
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(target, field, None)


def test_a2_inputs_are_frozen():
    inputs = make_inputs((100, 20, 4))
    with pytest.raises(dataclasses.FrozenInstanceError):
        inputs.lead_to_sale_change_pp = -1.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        inputs.dealer.leads = 1


def test_a2_one_plan_cannot_change_a_later_plan():
    first = plan((100, 20, 4), change=-1.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        first.actions[0].scenario_units = Fraction(999)
    second = plan((100, 20, 4), change=-1.0)
    assert second == first
    assert action(second, "SALE_CONVERSION_REVIEW").scenario_units == Fraction(6)


# A3: language guard --------------------------------------------------------

BANNED = re.compile(
    r"\b(because|cause|caused|due to|will|guarantee|forecast)\b", re.IGNORECASE
)


@pytest.mark.parametrize("code", CODES)
def test_a3_catalog_text_makes_no_causal_or_predictive_claim(code):
    module = actions()
    definition = module.ACTION_CATALOG[module.ActionCode(code)]
    for text in (definition.title, definition.investigation_prompt):
        assert BANNED.search(text) is None, text


# A4: purity ----------------------------------------------------------------

FORBIDDEN_IMPORTS = {
    "sqlalchemy",
    "pandas",
    "fastapi",
    "pydantic",
    "starlette",
    "db",
    "api",
    "models",
    "src",
    "os",
    "time",
    "datetime",
    "random",
}


def test_a4_module_imports_no_database_web_clock_or_environment_code():
    source = pathlib.Path(actions().__file__).read_text(encoding="utf-8")
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports are not allowed"
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(FORBIDDEN_IMPORTS), imported & FORBIDDEN_IMPORTS


def test_a4_repeated_calls_are_deterministic_and_leave_inputs_unchanged():
    inputs = make_inputs((100, 20, 4), change=-1.0)
    snapshot = dataclasses.astuple(inputs)
    module = actions()
    assert module.build_action_plan(inputs) == module.build_action_plan(inputs)
    assert dataclasses.astuple(inputs) == snapshot


# A5: input validation ------------------------------------------------------


@pytest.mark.parametrize(
    "dealer, region",
    [
        ((True, 1, 1), REGION),
        ((10, 2, 1.0), REGION),
        ((10, "2", 1), REGION),
        ((10, 2, Fraction(1)), REGION),
        ((10, 2, 1), (1000, 300, True)),
        ((10, 2, 1), (1000.0, 300, 150)),
        ((None, None, 1.0), REGION),
        ((100, 20, 4), (None, None, 1.0)),
    ],
)
def test_a5_non_integer_counts_raise_type_error(dealer, region):
    with pytest.raises(TypeError):
        plan(dealer, region)


@pytest.mark.parametrize(
    "dealer, region",
    [
        ((-1, 0, 0), REGION),
        ((10, -1, 0), REGION),
        ((10, 2, -1), REGION),
        ((10, 2, 1), (1000, 300, -1)),
    ],
)
def test_a5_negative_counts_raise_value_error(dealer, region):
    with pytest.raises(ValueError):
        plan(dealer, region)


@pytest.mark.parametrize(
    "dealer, region",
    [
        ((10, None, 1), REGION),
        ((None, 2, 1), REGION),
        ((10, 2, 1), (1000, None, 150)),
        ((10, 2, 1), (None, 300, 150)),
    ],
)
def test_a5_leads_and_test_drives_must_be_present_together(dealer, region):
    with pytest.raises(ValueError):
        plan(dealer, region)


@pytest.mark.parametrize("change", [True, False, 1, "-1.0", Fraction(-1)])
def test_a5_change_must_be_a_float(change):
    with pytest.raises(TypeError):
        plan((100, 30, 15), change=change)


@pytest.mark.parametrize("change", [math.nan, math.inf, -math.inf])
def test_a5_change_must_be_finite(change):
    with pytest.raises(ValueError):
        plan((100, 30, 15), change=change)


# A6: movement contradiction ------------------------------------------------


@pytest.mark.parametrize("dealer", [(None, None, 5), (0, 0, 0), (10, 2, None)])
def test_a6_change_without_comparable_dealer_counts_is_rejected(dealer):
    with pytest.raises(ValueError):
        plan(dealer, change=-1.0)


@pytest.mark.parametrize("dealer", [(None, None, 5), (0, 0, 0), (10, 2, None)])
def test_a6_same_counts_without_change_are_accepted(dealer):
    plan(dealer, change=None)


@pytest.mark.parametrize("change", [-1.0, 0.0, 1.0])
def test_a6_change_with_zero_units_and_a_sales_row_is_accepted(change):
    result = plan((100, 20, 0), change=change)
    assert result.conversion_status.value == "below_benchmark"


# A7: conversion status -----------------------------------------------------


@pytest.mark.parametrize(
    "dealer, region, expected",
    [
        ((None, None, 5), REGION, "conversion_undefined"),
        ((10, 2, None), REGION, "conversion_undefined"),
        ((0, 0, 0), REGION, "conversion_undefined"),
        ((0, 5, 2), REGION, "conversion_undefined"),
        ((None, None, None), (None, None, None), "conversion_undefined"),
        ((0, 0, 0), (None, None, None), "conversion_undefined"),
        ((10, 2, 1), (None, None, None), "benchmark_unavailable"),
        ((10, 2, 1), (1000, 300, None), "benchmark_unavailable"),
        ((10, 2, 1), (0, 0, 0), "benchmark_unavailable"),
        ((100, 30, 15), REGION, "at_or_above_benchmark"),
        ((100, 30, 14), REGION, "below_benchmark"),
        ((100, 30, 16), REGION, "at_or_above_benchmark"),
        ((100, 0, 0), (1000, 0, 0), "at_or_above_benchmark"),
    ],
)
def test_a7_conversion_status(dealer, region, expected):
    assert plan(dealer, region).conversion_status.value == expected


def test_a7_exact_comparison_beats_equal_looking_floats():
    big = 3 * 10**17 + 1
    result = plan((big, big, 10**17), (3, 3, 1))
    dealer_rate = result.rates.dealer_lead_to_sale_pct
    regional_rate = result.rates.regional_lead_to_sale_pct
    assert float(dealer_rate) == float(regional_rate)
    assert dealer_rate < regional_rate
    assert result.conversion_status.value == "below_benchmark"


# A8: test-drive stage ------------------------------------------------------


@pytest.mark.parametrize(
    "dealer, region, assessment, reason, relative",
    [
        ((100, 20, 4), REGION, "below_benchmark", None, Fraction(2, 3)),
        ((100, 30, 4), REGION, "at_or_above_benchmark", None, Fraction(1)),
        ((100, 40, 4), REGION, "at_or_above_benchmark", None, Fraction(4, 3)),
        ((100, 0, 0), REGION, "below_benchmark", None, Fraction(0)),
        ((10, 15, 3), REGION, "at_or_above_benchmark", None, Fraction(5)),
        ((100, 0, 0), (1000, 0, 0), "at_or_above_benchmark", None, None),
        ((100, 5, 1), (1000, 0, 0), "at_or_above_benchmark", None, None),
        (
            (None, None, 4),
            REGION,
            "not_assessable",
            "DEALER_LEADS_MISSING",
            None,
        ),
        ((0, 0, 0), REGION, "not_assessable", "DEALER_ZERO_LEADS", None),
        (
            (100, 20, 4),
            (None, None, None),
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
            None,
        ),
        (
            (100, 20, 4),
            (0, 0, 0),
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
            None,
        ),
        (
            (None, None, None),
            (None, None, None),
            "not_assessable",
            "DEALER_LEADS_MISSING",
            None,
        ),
        (
            (0, 0, 0),
            (None, None, None),
            "not_assessable",
            "DEALER_ZERO_LEADS",
            None,
        ),
    ],
)
def test_a8_test_drive_stage(dealer, region, assessment, reason, relative):
    result = stage(plan(dealer, region), "test_drive")
    assert result.assessment.value == assessment
    assert value(result.reason) == reason
    assert result.relative_rate == relative
    if relative is not None:
        assert isinstance(result.relative_rate, Fraction)


# A9: sale stage ------------------------------------------------------------


@pytest.mark.parametrize(
    "dealer, region, assessment, reason, relative",
    [
        ((100, 20, 4), REGION, "below_benchmark", None, Fraction(2, 5)),
        ((100, 20, 10), REGION, "at_or_above_benchmark", None, Fraction(1)),
        ((100, 20, 15), REGION, "at_or_above_benchmark", None, Fraction(3, 2)),
        ((100, 20, 25), REGION, "at_or_above_benchmark", None, Fraction(5, 2)),
        ((100, 20, 0), (1000, 300, 0), "at_or_above_benchmark", None, None),
        ((0, 10, 2), REGION, "below_benchmark", None, Fraction(2, 5)),
        (
            (None, None, 4),
            REGION,
            "not_assessable",
            "DEALER_LEADS_MISSING",
            None,
        ),
        ((100, 20, None), REGION, "not_assessable", "DEALER_SALES_MISSING", None),
        (
            (100, 0, 0),
            REGION,
            "not_assessable",
            "DEALER_ZERO_TEST_DRIVES",
            None,
        ),
        ((100, 0, None), REGION, "not_assessable", "DEALER_SALES_MISSING", None),
        (
            (100, 20, 4),
            (1000, 300, None),
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
            None,
        ),
        (
            (100, 20, 4),
            (None, None, None),
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
            None,
        ),
        (
            (100, 20, 4),
            (1000, 0, 0),
            "not_assessable",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
            None,
        ),
        (
            (100, 0, 0),
            (None, None, None),
            "not_assessable",
            "DEALER_ZERO_TEST_DRIVES",
            None,
        ),
    ],
)
def test_a9_sale_stage(dealer, region, assessment, reason, relative):
    result = stage(plan(dealer, region), "sale")
    assert result.assessment.value == assessment
    assert value(result.reason) == reason
    assert result.relative_rate == relative
    if relative is not None:
        assert isinstance(result.relative_rate, Fraction)


def test_a9_stages_are_always_two_in_funnel_order():
    for dealer in [(100, 20, 4), (None, None, None), (0, 10, 2)]:
        result = plan(dealer)
        assert [item.stage.value for item in result.stages] == ["test_drive", "sale"]


# A10: diagnosis and invariant ----------------------------------------------


@pytest.mark.parametrize(
    "dealer, expected",
    [
        ((100, 30, 15), None),
        ((100, 20, 10), "test_drive"),
        ((100, 30, 5), "sale"),
        ((100, 20, 4), "sale"),
        ((100, 10, 4), "test_drive"),
        ((250, 30, 6), "both"),
    ],
)
def test_a10_stage_diagnosis(dealer, expected):
    assert value(plan(dealer).stage_diagnosis) == expected


def test_a10_exact_tie_comes_from_distinct_counts_with_equal_ratios():
    result = plan((250, 30, 6))
    test_drive = stage(result, "test_drive")
    sale = stage(result, "sale")
    assert test_drive.relative_rate == sale.relative_rate == Fraction(2, 5)
    assert test_drive.assessment.value == sale.assessment.value == "below_benchmark"
    assert result.stage_diagnosis.value == "both"


def test_a10_invariant_over_exhaustive_grid():
    overall_above_with_stage_below = 0
    both_below = 0
    for dealer, region, result in grid_plans():
        stages = {item.stage.value: item.assessment.value for item in result.stages}
        assessed = "not_assessable" not in stages.values()
        status = result.conversion_status.value
        if assessed and status == "below_benchmark":
            assert "below_benchmark" in stages.values(), (dealer, region)
        if status == "at_or_above_benchmark" and "below_benchmark" in (stages.values()):
            overall_above_with_stage_below += 1
        below = {name for name, item in stages.items() if item == "below_benchmark"}
        diagnosis = value(result.stage_diagnosis)
        if not below:
            assert diagnosis is None, (dealer, region)
        elif below == {"test_drive"}:
            assert diagnosis == "test_drive", (dealer, region)
        elif below == {"sale"}:
            assert diagnosis == "sale", (dealer, region)
        else:
            assert diagnosis == oracle_diagnosis(dealer, region), (dealer, region)
            both_below += 1
    assert overall_above_with_stage_below > 0
    assert both_below > 0


def test_a10_precision_sensitive_diagnosis_uses_exact_ratios():
    result = plan((M, M - 1, M - 2), (M, M, M))
    test_drive = stage(result, "test_drive")
    sale = stage(result, "sale")
    assert test_drive.relative_rate == Fraction(M - 1, M)
    assert sale.relative_rate == Fraction(M - 2, M - 1)
    assert float(test_drive.relative_rate) == float(sale.relative_rate)
    assert sale.relative_rate < test_drive.relative_rate
    assert result.stage_diagnosis.value == "sale"
    assert codes(result)[:2] == [
        "SALE_CONVERSION_REVIEW",
        "TEST_DRIVE_CONVERSION_REVIEW",
    ]


# A11: eligibility ----------------------------------------------------------


@pytest.mark.parametrize(
    "dealer, region, change, expected",
    [
        ((None, None, 5), REGION, None, ["DATA_REPORTING_CHECK"]),
        (
            (100, 20, None),
            REGION,
            None,
            ["DATA_REPORTING_CHECK", "TEST_DRIVE_CONVERSION_REVIEW"],
        ),
        ((None, None, None), REGION, None, ["DATA_REPORTING_CHECK"]),
        ((0, 0, 0), REGION, None, ["LEAD_ACTIVITY_CHECK"]),
        ((0, 0, None), REGION, None, ["DATA_REPORTING_CHECK", "LEAD_ACTIVITY_CHECK"]),
        ((0, 10, 2), REGION, None, ["LEAD_ACTIVITY_CHECK", "SALE_CONVERSION_REVIEW"]),
        ((100, 30, 15), REGION, None, []),
        ((100, 30, 15), REGION, 0.0, []),
        ((100, 30, 15), REGION, -0.0, []),
        ((100, 30, 15), REGION, 1.0, []),
        ((100, 30, 15), REGION, -2e-17, ["CONVERSION_DECLINE_REVIEW"]),
        ((100, 20, 20), REGION, None, ["TEST_DRIVE_CONVERSION_REVIEW"]),
        (
            (100, 20, 4),
            (None, None, None),
            -1.0,
            ["CONVERSION_DECLINE_REVIEW"],
        ),
        (
            (100, 20, 4),
            (1000, 300, None),
            -1.0,
            ["TEST_DRIVE_CONVERSION_REVIEW", "CONVERSION_DECLINE_REVIEW"],
        ),
    ],
)
def test_a11_eligibility(dealer, region, change, expected):
    assert codes(plan(dealer, region, change)) == expected


def test_a11_overall_at_or_above_with_a_stage_below_gets_that_review():
    result = plan((100, 20, 20))
    assert result.conversion_status.value == "at_or_above_benchmark"
    assert stage(result, "test_drive").assessment.value == "below_benchmark"
    assert codes(result) == ["TEST_DRIVE_CONVERSION_REVIEW"]


@pytest.mark.parametrize(
    "dealer, expected",
    [
        ((None, None, 5), ("leads", "test_drives")),
        ((100, 20, None), ("units_sold",)),
        ((None, None, None), ("leads", "test_drives", "units_sold")),
        ((0, 0, None), ("units_sold",)),
    ],
)
def test_a11_data_check_lists_missing_fields_in_contract_order(dealer, expected):
    item = action(plan(dealer), "DATA_REPORTING_CHECK")
    assert item.missing_fields == expected


def test_a11_non_data_actions_have_no_missing_fields():
    result = plan((0, 10, 2))
    for item in result.actions:
        if item.code.value != "DATA_REPORTING_CHECK":
            assert item.missing_fields == ()


def test_a11_review_beside_a_data_check_has_no_missing_fields():
    result = plan((100, 20, None))
    assert codes(result) == ["DATA_REPORTING_CHECK", "TEST_DRIVE_CONVERSION_REVIEW"]
    assert action(result, "TEST_DRIVE_CONVERSION_REVIEW").missing_fields == ()


@pytest.mark.parametrize("code", CODES)
def test_a11_category_and_stage_follow_the_catalog(code):
    module = actions()
    cases = {
        "DATA_REPORTING_CHECK": ((None, None, 5), None),
        "LEAD_ACTIVITY_CHECK": ((0, 0, 0), None),
        "TEST_DRIVE_CONVERSION_REVIEW": ((100, 20, 20), None),
        "SALE_CONVERSION_REVIEW": ((100, 30, 5), None),
        "CONVERSION_DECLINE_REVIEW": ((100, 30, 15), -1.0),
    }
    dealer, change = cases[code]
    item = action(plan(dealer, change=change), code)
    definition = module.ACTION_CATALOG[module.ActionCode(code)]
    assert item.category == definition.category
    assert item.stage == definition.stage


# A12: scenario values ------------------------------------------------------


def test_a12_worked_example_scenarios_are_exact():
    result = plan((100, 20, 4))
    test_drive = action(result, "TEST_DRIVE_CONVERSION_REVIEW")
    sale = action(result, "SALE_CONVERSION_REVIEW")
    for item, expected in ((test_drive, Fraction(2)), (sale, Fraction(6))):
        assert isinstance(item.scenario_units, Fraction)
        assert item.scenario_units == expected
        assert item.scenario_status.value == "estimated"
        assert item.scenario_reason is None
    day34_total = Fraction(100 * 150 - 4 * 1000, 1000)
    assert day34_total == 11
    assert test_drive.scenario_units + sale.scenario_units != day34_total


def test_a12_zero_units_gives_a_zero_test_drive_scenario_that_still_fires():
    result = plan((100, 20, 0))
    test_drive = action(result, "TEST_DRIVE_CONVERSION_REVIEW")
    assert test_drive.scenario_units == 0
    assert isinstance(test_drive.scenario_units, Fraction)
    assert test_drive.scenario_status.value == "estimated"
    assert action(result, "SALE_CONVERSION_REVIEW").scenario_units == 10


@pytest.mark.parametrize(
    "dealer, change, code",
    [
        ((None, None, 5), None, "DATA_REPORTING_CHECK"),
        ((0, 0, 0), None, "LEAD_ACTIVITY_CHECK"),
        ((100, 30, 15), -1.0, "CONVERSION_DECLINE_REVIEW"),
    ],
)
def test_a12_non_stage_actions_are_not_applicable(dealer, change, code):
    item = action(plan(dealer, change=change), code)
    assert item.scenario_status.value == "not_applicable"
    assert item.scenario_units is None
    assert item.scenario_reason is None


def test_a12_scenario_values_match_exact_oracle_over_exhaustive_grid():
    checked = 0
    for dealer, region, result in grid_plans():
        for item in result.actions:
            if item.category.value != "benchmark_gap":
                continue
            expected = oracle_scenario(item.code.value, dealer, region)
            if expected is None:
                assert item.scenario_status.value == "undefined", (dealer, region)
                assert item.scenario_reason.value == "DEALER_ZERO_TEST_DRIVES"
                assert item.scenario_units is None
            else:
                assert item.scenario_status.value == "estimated", (dealer, region)
                assert item.scenario_units == expected, (dealer, region)
                checked += 1
    assert checked > 0


def test_a12_scenario_signs_over_exhaustive_grid():
    for dealer, region, result in grid_plans():
        for item in result.actions:
            if item.code.value == "SALE_CONVERSION_REVIEW":
                assert item.scenario_status.value == "estimated"
                assert item.scenario_units > 0, (dealer, region)
            if (
                item.code.value == "TEST_DRIVE_CONVERSION_REVIEW"
                and item.scenario_status.value == "estimated"
            ):
                assert item.scenario_units >= 0, (dealer, region)
                assert (item.scenario_units == 0) == (dealer[2] == 0)
            if item.scenario_status.value == "estimated":
                assert item.scenario_reason is None
                assert isinstance(item.scenario_units, Fraction)
            else:
                assert item.scenario_units is None


# A13: scenario reason order ------------------------------------------------


@pytest.mark.parametrize(
    "dealer, reason",
    [
        ((100, 20, None), "DEALER_SALES_MISSING"),
        ((100, 0, 0), "DEALER_ZERO_TEST_DRIVES"),
        ((100, 0, None), "DEALER_SALES_MISSING"),
    ],
)
def test_a13_undefined_scenario_reason_order(dealer, reason):
    item = action(plan(dealer), "TEST_DRIVE_CONVERSION_REVIEW")
    assert item.scenario_status.value == "undefined"
    assert item.scenario_units is None
    assert item.scenario_reason.value == reason


# A14: tiny non-zero values -------------------------------------------------


def test_a14_tiny_test_drive_gap_that_displays_as_equal_still_fires():
    result = plan((M - 1, M - 2, 1), (M, M - 1, 1))
    rates = result.rates
    assert float(rates.dealer_test_drive_rate_pct) == float(
        rates.regional_test_drive_rate_pct
    )
    assert stage(result, "test_drive").assessment.value == "below_benchmark"
    item = action(result, "TEST_DRIVE_CONVERSION_REVIEW")
    assert item.scenario_status.value == "estimated"
    assert item.scenario_units == Fraction(1, M * (M - 2))
    assert float(item.scenario_units) > 0.0


def test_a14_tiny_sale_scenario_is_exact_and_positive():
    result = plan((M + 1, M + 1, 1), (M, M, 1))
    item = action(result, "SALE_CONVERSION_REVIEW")
    assert item.scenario_status.value == "estimated"
    assert item.scenario_units == Fraction(1, M)
    assert float(item.scenario_units) > 0.0


@pytest.mark.parametrize("change", [-2e-17, -5e-324])
def test_a14_tiny_negative_change_fires_decline(change):
    assert codes(plan((100, 30, 15), change=change)) == ["CONVERSION_DECLINE_REVIEW"]


# A15: ordering -------------------------------------------------------------


@pytest.mark.parametrize(
    "dealer, change, expected",
    [
        (
            (100, 20, 4),
            -1.0,
            [
                "SALE_CONVERSION_REVIEW",
                "TEST_DRIVE_CONVERSION_REVIEW",
                "CONVERSION_DECLINE_REVIEW",
            ],
        ),
        (
            (100, 10, 4),
            -1.0,
            [
                "TEST_DRIVE_CONVERSION_REVIEW",
                "SALE_CONVERSION_REVIEW",
                "CONVERSION_DECLINE_REVIEW",
            ],
        ),
        (
            (250, 30, 6),
            None,
            ["TEST_DRIVE_CONVERSION_REVIEW", "SALE_CONVERSION_REVIEW"],
        ),
        (
            (100, 20, None),
            None,
            ["DATA_REPORTING_CHECK", "TEST_DRIVE_CONVERSION_REVIEW"],
        ),
        ((0, 10, 2), None, ["LEAD_ACTIVITY_CHECK", "SALE_CONVERSION_REVIEW"]),
        ((0, 0, None), None, ["DATA_REPORTING_CHECK", "LEAD_ACTIVITY_CHECK"]),
    ],
)
def test_a15_action_order(dealer, change, expected):
    result = plan(dealer, change=change)
    assert codes(result) == expected
    assert [item.sequence for item in result.actions] == list(
        range(1, len(expected) + 1)
    )


def test_a15_ordering_rules_over_exhaustive_grid():
    rank = {"data_quality": 0, "benchmark_gap": 1, "trend": 2}
    for dealer, region, result in grid_plans():
        found = codes(result)
        assert len(found) == len(set(found)) <= 5, (dealer, region)
        sequences = [item.sequence for item in result.actions]
        assert sequences == list(range(1, len(found) + 1)), (dealer, region)
        categories = [rank[item.category.value] for item in result.actions]
        assert categories == sorted(categories), (dealer, region)
        reviews = [
            item.stage.value
            for item in result.actions
            if item.category.value == "benchmark_gap"
        ]
        if len(reviews) == 2:
            expected_first = (
                "sale" if result.stage_diagnosis.value == "sale" else "test_drive"
            )
            assert reviews[0] == expected_first, (dealer, region)


# A16: exact rates ----------------------------------------------------------


def test_a16_worked_example_rates_are_exact_percentages():
    rates = plan((100, 20, 4)).rates
    expected = [20, 20, 4, 30, 50, 15]
    for field, number in zip(RATE_FIELDS, expected):
        assert isinstance(getattr(rates, field), Fraction), field
        assert getattr(rates, field) == number, field


@pytest.mark.parametrize(
    "dealer, expected",
    [
        ((None, None, 5), (None, None, None)),
        ((0, 0, 0), (None, None, None)),
        ((0, 10, 2), (None, Fraction(20), None)),
        ((100, 0, 0), (Fraction(0), None, Fraction(0))),
        ((100, 20, None), (Fraction(20), None, None)),
        ((10, 15, 30), (Fraction(150), Fraction(200), Fraction(300))),
    ],
)
def test_a16_dealer_rate_nullness_and_values(dealer, expected):
    rates = plan(dealer).rates
    actual = tuple(getattr(rates, field) for field in RATE_FIELDS[:3])
    assert actual == expected


@pytest.mark.parametrize(
    "region, expected",
    [
        ((None, None, None), (None, None, None)),
        ((1000, 300, None), (Fraction(30), None, None)),
        ((0, 0, 0), (None, None, None)),
        ((1000, 0, 0), (Fraction(0), None, Fraction(0))),
        ((1000, 300, 0), (Fraction(30), Fraction(0), Fraction(0))),
    ],
)
def test_a16_regional_rate_nullness_and_values(region, expected):
    rates = plan((100, 20, 4), region).rates
    actual = tuple(getattr(rates, field) for field in RATE_FIELDS[3:])
    assert actual == expected


def test_a16_exact_zero_is_distinct_from_a_tiny_positive_rate():
    zero = plan((100, 0, 0)).rates.dealer_test_drive_rate_pct
    tiny = plan((M, 1, 0)).rates.dealer_test_drive_rate_pct
    assert zero == 0 and isinstance(zero, Fraction)
    assert tiny == Fraction(100, M)
    assert tiny > 0 and float(tiny) > 0.0
