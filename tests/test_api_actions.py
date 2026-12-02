"""Day 37C RED: dealer action plan HTTP and Pydantic contract (C1-C7).

Expected schemas are declared independently of the new production models.
C2 pins the serialized key sets; 37B B12 independently pins source dict keys.
Plain BaseModel lax types and ignored extra keys follow Day 36.
Synthetic fixtures exercise the completed 37B composition through HTTP; the
worked example also pins a literal response. Integration fixtures reuse the
approved 37B database helpers without modifying them. No new names are
resolved at collection. No model validators duplicate business decisions.
"""

import copy
import json
import math
from fractions import Fraction

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

import actions
import api
import db
import models

TEMPLATE = "/dealers/{dealer_id}/funnel/actions"
SCORECARD = "/dealers/{dealer_id}/funnel/scorecard"
ID = 7
MONTH = "2025-06"
CLIENT = TestClient(api.app, raise_server_exceptions=False)

STAGES = ("test_drive", "sale")
STATUSES = (
    "conversion_undefined",
    "benchmark_unavailable",
    "below_benchmark",
    "at_or_above_benchmark",
)
ASSESSMENTS = ("below_benchmark", "at_or_above_benchmark", "not_assessable")
REASONS = (
    "DEALER_LEADS_MISSING",
    "DEALER_ZERO_LEADS",
    "DEALER_SALES_MISSING",
    "DEALER_ZERO_TEST_DRIVES",
    "REGIONAL_BENCHMARK_UNAVAILABLE",
)
CODES = (
    "DATA_REPORTING_CHECK",
    "LEAD_ACTIVITY_CHECK",
    "TEST_DRIVE_CONVERSION_REVIEW",
    "SALE_CONVERSION_REVIEW",
    "CONVERSION_DECLINE_REVIEW",
)
CATEGORIES = ("data_quality", "benchmark_gap", "trend")
BASES = ("regional_rate", "prior_month_rate")
SCENARIO_STATUSES = ("estimated", "undefined", "not_applicable")
SCENARIO_REASONS = ("DEALER_ZERO_TEST_DRIVES", "DEALER_SALES_MISSING")


def primitive(kind, **constraints):
    return {"type": kind, **constraints}


def literal(values):
    return primitive("string", enum=list(values))


def nullable(schema):
    return {"anyOf": [schema, primitive("null")]}


def ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


def array(items, **constraints):
    return primitive("array", items=items, **constraints)


# Literal contract, not generated from model_fields or app.openapi().
SCHEMAS = {
    "DealerActionPlan": {
        "dealer_id": primitive("integer"),
        "dealer_name": primitive("string"),
        "region": primitive("string"),
        "month": primitive("string"),
        "conversion_status": literal(STATUSES),
        "lead_to_sale_pct": nullable(primitive("number")),
        "regional_lead_to_sale_pct": nullable(primitive("number")),
        "estimated_opportunity_units": nullable(primitive("number")),
        "prior_lead_to_sale_pct": nullable(primitive("number")),
        "lead_to_sale_change_pp": nullable(primitive("number")),
        "stage_diagnosis": nullable(literal((*STAGES, "both"))),
        "stages": array(ref("StageAssessmentItem"), minItems=2, maxItems=2),
        "actions": array(ref("DealerAction"), maxItems=5),
    },
    "StageAssessmentItem": {
        "stage": literal(STAGES),
        "dealer_rate_pct": nullable(primitive("number")),
        "regional_rate_pct": nullable(primitive("number")),
        "relative_rate": nullable(primitive("number")),
        "assessment": literal(ASSESSMENTS),
        "reason": nullable(literal(REASONS)),
    },
    "DealerAction": {
        "sequence": primitive("integer", minimum=1),
        "code": literal(CODES),
        "category": literal(CATEGORIES),
        "stage": nullable(literal(STAGES)),
        "title": primitive("string"),
        "investigation_prompt": primitive("string"),
        "dealer_value": nullable(primitive("number")),
        "comparison_value": nullable(primitive("number")),
        "comparison_basis": nullable(literal(BASES)),
        "missing_fields": array(primitive("string")),
        "scenario_units": nullable(primitive("number")),
        "scenario_status": literal(SCENARIO_STATUSES),
        "scenario_reason": nullable(literal(SCENARIO_REASONS)),
    },
}
FIELDS = [(model, field) for model, props in SCHEMAS.items() for field in props]
NULLABLE = [(m, f) for m, f in FIELDS if "anyOf" in SCHEMAS[m][f]]
NON_NULL = [(m, f) for m, f in FIELDS if (m, f) not in NULLABLE]
ENUM_FIELDS = [
    (m, f)
    for m, f in FIELDS
    if any("enum" in option for option in SCHEMAS[m][f].get("anyOf", [SCHEMAS[m][f]]))
]
SHARED_FIELDS = (
    "dealer_id",
    "dealer_name",
    "region",
    "month",
    "lead_to_sale_pct",
    "regional_lead_to_sale_pct",
    "estimated_opportunity_units",
    "prior_lead_to_sale_pct",
    "lead_to_sale_change_pp",
)


def url(dealer_id=ID):
    return TEMPLATE.format(dealer_id=dealer_id)


def get(dealer_id=ID, month=MONTH):
    params = {} if month is None else {"month": month}
    return CLIENT.get(url(dealer_id), params=params)


def scorecard_get(dealer_id, month):
    params = {} if month is None else {"month": month}
    return CLIENT.get(SCORECARD.format(dealer_id=dealer_id), params=params)


def worked_plan():
    """Independent exact worked example from the frozen contract."""
    return {
        "dealer_id": ID,
        "dealer_name": "Example Motors",
        "region": "North",
        "month": MONTH,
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
            {
                "sequence": 1,
                "code": "SALE_CONVERSION_REVIEW",
                "category": "benchmark_gap",
                "stage": "sale",
                "title": "Review test-drive-to-sale conversion",
                "investigation_prompt": (
                    "The drive-to-sale rate is below the regional rate. Areas to "
                    "look into include post-drive follow-up and closing."
                ),
                "dealer_value": 20.0,
                "comparison_value": 50.0,
                "comparison_basis": "regional_rate",
                "missing_fields": [],
                "scenario_units": 6.0,
                "scenario_status": "estimated",
                "scenario_reason": None,
            },
            {
                "sequence": 2,
                "code": "TEST_DRIVE_CONVERSION_REVIEW",
                "category": "benchmark_gap",
                "stage": "test_drive",
                "title": "Review lead-to-test-drive conversion",
                "investigation_prompt": (
                    "The test-drive rate is below the regional rate. Areas to "
                    "look into include lead follow-up and test-drive booking."
                ),
                "dealer_value": 20.0,
                "comparison_value": 30.0,
                "comparison_basis": "regional_rate",
                "missing_fields": [],
                "scenario_units": 2.0,
                "scenario_status": "estimated",
                "scenario_reason": None,
            },
            {
                "sequence": 3,
                "code": "CONVERSION_DECLINE_REVIEW",
                "category": "trend",
                "stage": None,
                "title": "Review month-over-month conversion decline",
                "investigation_prompt": (
                    "Lead-to-sale conversion is lower than in the prior month. "
                    "Look into what changed between the two months."
                ),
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


def model_payload(name):
    plan = worked_plan()
    if name == "StageAssessmentItem":
        return plan["stages"][0]
    if name == "DealerAction":
        return plan["actions"][0]
    return plan


def target_payload(plan, name):
    if name == "StageAssessmentItem":
        return plan["stages"][0], ("stages", 0)
    if name == "DealerAction":
        return plan["actions"][0], ("actions", 0)
    return plan, ()


def patch_plan(monkeypatch, plan=None, error=None):
    """Patch the API lookup, never the database implementation under it."""
    calls = []
    source = worked_plan() if plan is None else plan

    def fake(dealer_id, month):
        calls.append({"dealer_id": dealer_id, "month": month})
        if error is not None:
            raise error
        return copy.deepcopy(source)

    monkeypatch.setattr(api, "get_dealer_funnel_actions", fake, raising=False)
    return calls


def structural_schema(schema):
    """Ignore presentation metadata, not validation constraints.

    Branch and enum order are not contract requirements. Pydantic may emit
    minItems=0 explicitly; it is semantically identical to omitting it.
    """
    result = {}
    for key, value in schema.items():
        if key in {"title", "description", "examples", "example"}:
            continue
        if key == "minItems" and value == 0:
            continue
        if key == "enum":
            result[key] = sorted(value)
        elif key == "anyOf":
            result[key] = sorted(
                (structural_schema(v) for v in value),
                key=lambda v: json.dumps(v, sort_keys=True),
            )
        elif key == "items":
            result[key] = structural_schema(value)
        else:
            result[key] = value
    return result


# C1: independently specified OpenAPI.


def test_c1_action_route_registered_with_exact_parameters():
    paths = api.app.openapi()["paths"]
    assert set(paths[TEMPLATE]) == {"get"}
    operation = paths[TEMPLATE]["get"]
    parameters = {p["name"]: p for p in operation["parameters"]}
    assert len(operation["parameters"]) == 2
    assert set(parameters) == {"dealer_id", "month"}
    assert parameters["dealer_id"]["in"] == "path"
    assert parameters["dealer_id"]["required"] is True
    assert parameters["dealer_id"]["schema"]["type"] == "integer"
    assert parameters["month"]["in"] == "query"
    assert parameters["month"]["required"] is True
    assert parameters["month"]["schema"]["type"] == "string"
    assert parameters["month"]["schema"]["pattern"] == db.MONTH_QUERY_PATTERN
    assert "default" not in parameters["month"]["schema"]


def test_c1_response_ref_is_single_plan():
    operation = api.app.openapi()["paths"][TEMPLATE]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema == ref("DealerActionPlan")


def test_c1_twenty_paths_and_twenty_shared_parameters():
    from test_month_format_contract import MONTH_PARAMETERS

    paths = api.app.openapi()["paths"]
    assert len(paths) == 20
    pairs = []
    for path, item in paths.items():
        for operation in item.values():
            for p in operation.get("parameters", []):
                schema = p["schema"]
                patterns = [schema.get("pattern")] + [
                    branch.get("pattern") for branch in schema.get("anyOf", [])
                ]
                if db.MONTH_QUERY_PATTERN in patterns:
                    pairs.append((path, p["name"]))
    assert len(pairs) == len(set(pairs)) == 20
    assert len(MONTH_PARAMETERS) == len(set(MONTH_PARAMETERS)) == 20
    assert set(pairs) == set(MONTH_PARAMETERS)
    assert (TEMPLATE, "month") in pairs


@pytest.mark.parametrize("name", SCHEMAS)
def test_c1_exact_component_fields_and_required(name):
    schema = api.app.openapi()["components"]["schemas"][name]
    assert schema["type"] == "object"
    assert set(schema["properties"]) == set(SCHEMAS[name])
    assert set(schema["required"]) == set(SCHEMAS[name])
    assert len(schema["required"]) == len(SCHEMAS[name])


@pytest.mark.parametrize("name,field", FIELDS)
def test_c1_exact_property_schema(name, field):
    prop = api.app.openapi()["components"]["schemas"][name]["properties"][field]
    assert structural_schema(prop) == structural_schema(SCHEMAS[name][field])


# The independently pinned literals above catch shared drift; these tests
# separately ensure the API vocabulary agrees with the engine. Scenario
# reasons deliberately use only the two scenario-specific ReasonCode values.
ENGINE_ENUMS = [
    ("DealerActionPlan", "conversion_status", actions.ConversionStatus),
    ("DealerActionPlan", "stage_diagnosis", actions.StageDiagnosis),
    ("StageAssessmentItem", "stage", actions.FunnelStage),
    ("StageAssessmentItem", "assessment", actions.StageAssessment),
    ("StageAssessmentItem", "reason", actions.ReasonCode),
    ("DealerAction", "code", actions.ActionCode),
    ("DealerAction", "category", actions.ActionCategory),
    ("DealerAction", "stage", actions.FunnelStage),
    ("DealerAction", "scenario_status", actions.ScenarioStatus),
]


def schema_literals(prop):
    return {
        value
        for branch in prop.get("anyOf", [prop])
        for value in branch.get("enum", [])
    }


@pytest.mark.parametrize("name,field,enum_type", ENGINE_ENUMS)
def test_c1_enum_parity_with_engine(name, field, enum_type):
    prop = api.app.openapi()["components"]["schemas"][name]["properties"][field]
    assert schema_literals(prop) == {member.value for member in enum_type}


def test_c1_scenario_reason_is_the_contract_subset_of_engine_reasons():
    prop = api.app.openapi()["components"]["schemas"]["DealerAction"]["properties"][
        "scenario_reason"
    ]
    assert schema_literals(prop) == {
        actions.ReasonCode.DEALER_ZERO_TEST_DRIVES.value,
        actions.ReasonCode.DEALER_SALES_MISSING.value,
    }


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_c1_route_rejects_other_methods(method):
    assert CLIENT.request(method, url(), params={"month": MONTH}).status_code == 405


# C2: nested HTTP shapes, exact values, and representative independent cases.


def assert_finite_json(value):
    if isinstance(value, float):
        assert math.isfinite(value)
    elif isinstance(value, dict):
        for item in value.values():
            assert_finite_json(item)
    elif isinstance(value, list):
        for item in value:
            assert_finite_json(item)


def assert_plan(plan):
    assert type(plan) is dict and set(plan) == set(SCHEMAS["DealerActionPlan"])
    assert type(plan["dealer_id"]) is int
    for field in ("dealer_name", "region", "month"):
        assert type(plan[field]) is str
    assert plan["conversion_status"] in STATUSES
    assert plan["stage_diagnosis"] in (None, *STAGES, "both")
    for field in SHARED_FIELDS[4:]:
        assert plan[field] is None or type(plan[field]) is float
    assert type(plan["stages"]) is list and len(plan["stages"]) == 2
    assert [item["stage"] for item in plan["stages"]] == list(STAGES)
    for item in plan["stages"]:
        assert type(item) is dict and set(item) == set(SCHEMAS["StageAssessmentItem"])
        assert item["assessment"] in ASSESSMENTS
        assert item["reason"] in (None, *REASONS)
        assert (item["reason"] is None) == (item["assessment"] != "not_assessable")
        for field in ("dealer_rate_pct", "regional_rate_pct", "relative_rate"):
            assert item[field] is None or type(item[field]) is float
    assert type(plan["actions"]) is list and len(plan["actions"]) <= 5
    assert len({a["code"] for a in plan["actions"]}) == len(plan["actions"])
    for sequence, item in enumerate(plan["actions"], 1):
        assert type(item) is dict and set(item) == set(SCHEMAS["DealerAction"])
        assert type(item["sequence"]) is int and item["sequence"] == sequence
        assert item["code"] in CODES
        assert item["category"] in CATEGORIES
        assert item["stage"] in (None, *STAGES)
        assert item["comparison_basis"] in (None, *BASES)
        assert item["scenario_status"] in SCENARIO_STATUSES
        assert item["scenario_reason"] in (None, *SCENARIO_REASONS)
        assert type(item["title"]) is str and type(item["investigation_prompt"]) is str
        assert type(item["missing_fields"]) is list
        assert all(type(f) is str for f in item["missing_fields"])
        for field in ("dealer_value", "comparison_value", "scenario_units"):
            assert item[field] is None or type(item[field]) is float
        assert (item["scenario_units"] is not None) == (
            item["scenario_status"] == "estimated"
        )
        assert (item["scenario_reason"] is not None) == (
            item["scenario_status"] == "undefined"
        )
    assert_finite_json(plan)


def test_c2_literal_worked_example_round_trip(monkeypatch):
    expected = worked_plan()
    calls = patch_plan(monkeypatch, expected)
    response = get()
    assert response.status_code == 200
    assert_plan(response.json())
    assert response.json() == expected
    assert calls == [{"dealer_id": ID, "month": MONTH}]


def pct(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    return float(Fraction(100 * numerator, denominator))


def counts_row(counts):
    leads, drives, sales = counts
    return {
        "leads": leads,
        "test_drives": drives,
        "units_sold": sales,
        "test_drive_rate_pct": pct(drives, leads),
        "drive_to_sale_pct": pct(sales, drives),
        "lead_to_sale_pct": pct(sales, leads),
    }


def stub_reads(
    monkeypatch,
    dealer,
    region,
    change,
    month=MONTH,
    prior=True,
    snapshot_error=None,
):
    """Build consistent source reads, not expected action output.

    This is the same ratio-of-counts input fixture as 37B, with exact
    arithmetic for the opportunity field and explicit prior metadata.
    """
    own = counts_row(dealer)
    regional = counts_row(region)
    own_rate = own["lead_to_sale_pct"]
    regional_rate = regional["lead_to_sale_pct"]
    opportunity = None
    if own_rate is not None and regional_rate is not None:
        ld, _, sd = dealer
        lr, _, sr = region
        if ld * sr > sd * lr:
            opportunity = float(Fraction(ld * sr - sd * lr, lr))
    if prior:
        year, number = map(int, month.split("-"))
        prior_month = (
            f"{year:04d}-{number - 1:02d}" if number > 1 else f"{year - 1:04d}-12"
        )
    else:
        prior_month = None
    record = {
        "dealer_id": ID,
        "dealer_name": "Example Motors",
        "region": "North",
        "month": month,
        **own,
        "conversion_rank": 5 if own_rate is not None else None,
        "ranked_dealers": 40,
        "regional_lead_to_sale_pct": regional_rate,
        "lead_to_sale_gap_pp": (
            None
            if own_rate is None or regional_rate is None
            else regional_rate - own_rate
        ),
        "estimated_opportunity_units": opportunity,
        "opportunity_rank": 3 if opportunity is not None else None,
        "opportunity_dealers": 20,
        "prior_month": prior_month,
        "prior_lead_to_sale_pct": 5.0 if prior else None,
        "lead_to_sale_change_pp": change,
        "movement_rank": 2 if change is not None else None,
        "movement_dealers": 39 if prior else None,
    }
    frame = pd.DataFrame([record], dtype=object)
    snapshot = pd.DataFrame([{"region": "North", **regional}], dtype=object)
    calls = []

    def scorecard(dealer_id, requested_month):
        calls.append(("scorecard", dealer_id, requested_month))
        return frame.copy()

    def regional_read(requested_month):
        calls.append(("snapshot", requested_month))
        if snapshot_error is not None:
            raise snapshot_error
        return snapshot.copy()

    def forbidden(*args, **kwargs):
        raise AssertionError("real database access during stubbed test")

    monkeypatch.setattr(db, "get_dealer_funnel_scorecard", scorecard)
    monkeypatch.setattr(db, "get_regional_funnel_snapshot", regional_read)
    monkeypatch.setattr(db, "get_engine", forbidden)
    return record, regional, calls


# Counts, authoritative delta, overall status, two stage assessments and
# reasons, ordered action codes. Each row is an independently declared
# expectation from the frozen edge-case table, not derived from actions.py.
B = "below_benchmark"
A = "at_or_above_benchmark"
U = "conversion_undefined"
N = "benchmark_unavailable"
X = "not_assessable"
ML = "DEALER_LEADS_MISSING"
ZL = "DEALER_ZERO_LEADS"
MS = "DEALER_SALES_MISSING"
ZT = "DEALER_ZERO_TEST_DRIVES"
RB = "REGIONAL_BENCHMARK_UNAVAILABLE"
REPORT, LEADS, DRIVE, SALE, DECLINE = CODES
NORMAL = (1000, 300, 150)
OWN = (100, 20, 4)
EDGE_CASES = [
    (
        "missing_leads",
        (None, None, 4),
        (None, None, 150),
        None,
        U,
        (X, ML),
        (X, ML),
        [REPORT],
    ),
    (
        "missing_sales",
        (100, 20, None),
        (1000, 300, None),
        None,
        U,
        (B, None),
        (X, MS),
        [REPORT, DRIVE],
    ),
    ("zero_leads_and_drives", (0, 0, 4), NORMAL, None, U, (X, ZL), (X, ZT), [LEADS]),
    (
        "zero_leads_positive_drives",
        (0, 20, 4),
        NORMAL,
        None,
        U,
        (X, ZL),
        (B, None),
        [LEADS, SALE],
    ),
    (
        "zero_leads_missing_sales",
        (0, 0, None),
        (1000, 300, None),
        None,
        U,
        (X, ZL),
        (X, MS),
        [REPORT, LEADS],
    ),
    ("zero_drives", (100, 0, 4), NORMAL, -1.0, B, (B, None), (X, ZT), [DRIVE, DECLINE]),
    (
        "zero_sales",
        (100, 20, 0),
        NORMAL,
        -1.0,
        B,
        (B, None),
        (B, None),
        [SALE, DRIVE, DECLINE],
    ),
    (
        "regional_leads_missing",
        OWN,
        (None, None, 150),
        -1.0,
        N,
        (X, RB),
        (X, RB),
        [DECLINE],
    ),
    (
        "regional_sales_missing",
        OWN,
        (1000, 300, None),
        -1.0,
        N,
        (B, None),
        (X, RB),
        [DRIVE, DECLINE],
    ),
    (
        "regional_drives_zero_synthetic",
        OWN,
        (1000, 0, 0),
        -1.0,
        A,
        (A, None),
        (X, RB),
        [DECLINE],
    ),
    (
        "all_drives_zero",
        (100, 0, 4),
        (1000, 0, 150),
        -1.0,
        B,
        (A, None),
        (X, ZT),
        [DECLINE],
    ),
    (
        "regional_sales_zero",
        OWN,
        (1000, 300, 0),
        -1.0,
        A,
        (B, None),
        (A, None),
        [DRIVE, DECLINE],
    ),
    (
        "overall_above_drive_below",
        (100, 20, 20),
        NORMAL,
        0.0,
        A,
        (B, None),
        (A, None),
        [DRIVE],
    ),
    (
        "overall_above_sale_below",
        (100, 40, 16),
        NORMAL,
        0.0,
        A,
        (A, None),
        (B, None),
        [SALE],
    ),
    ("above_100", (10, 20, 30), NORMAL, 0.0, A, (A, None), (A, None), []),
    ("exact_equal", (100, 30, 15), NORMAL, 0.0, A, (A, None), (A, None), []),
    (
        "equal_relative_shortfall",
        OWN,
        (1000, 400, 160),
        -1.0,
        B,
        (B, None),
        (B, None),
        [DRIVE, SALE, DECLINE],
    ),
    ("worked", OWN, NORMAL, -1.0, B, (B, None), (B, None), [SALE, DRIVE, DECLINE]),
]


@pytest.mark.parametrize(
    "name,dealer,region,change,status,drive,sale,codes",
    EDGE_CASES,
    ids=[row[0] for row in EDGE_CASES],
)
def test_c2_composed_edge_shapes(
    monkeypatch,
    name,
    dealer,
    region,
    change,
    status,
    drive,
    sale,
    codes,
):
    record, regional, calls = stub_reads(monkeypatch, dealer, region, change)
    response = get()
    assert response.status_code == 200
    plan = response.json()
    assert_plan(plan)
    assert calls == [("scorecard", ID, MONTH), ("snapshot", MONTH)]
    assert plan["conversion_status"] == status
    assert [(s["assessment"], s["reason"]) for s in plan["stages"]] == [drive, sale]
    assert [a["code"] for a in plan["actions"]] == codes
    for field in SHARED_FIELDS:
        assert plan[field] == record[field]
    for stage, rate in zip(
        plan["stages"], ("test_drive_rate_pct", "drive_to_sale_pct")
    ):
        assert stage["dealer_rate_pct"] == record[rate]
        assert stage["regional_rate_pct"] == regional[rate]
    by_code = {a["code"]: a for a in plan["actions"]}
    for code, item in by_code.items():
        if code in (REPORT, LEADS):
            assert (
                item["dealer_value"],
                item["comparison_value"],
                item["comparison_basis"],
            ) == (None, None, None)
            assert item["scenario_status"] == "not_applicable"
            expected_missing = (
                [f for f in ("leads", "test_drives", "units_sold") if record[f] is None]
                if code == REPORT
                else []
            )
            assert item["missing_fields"] == expected_missing
        elif code == DECLINE:
            assert item["comparison_basis"] == "prior_month_rate"
            assert item["dealer_value"] == record["lead_to_sale_pct"]
            assert item["comparison_value"] == record["prior_lead_to_sale_pct"]
            assert item["scenario_status"] == "not_applicable"
        else:
            rate = "test_drive_rate_pct" if code == DRIVE else "drive_to_sale_pct"
            assert item["dealer_value"] == record[rate]
            assert item["comparison_value"] == regional[rate]
            assert item["comparison_basis"] == "regional_rate"
    if name == "missing_sales":
        assert by_code[DRIVE]["scenario_reason"] == MS
    if name == "zero_drives":
        assert by_code[DRIVE]["scenario_reason"] == ZT
    if name == "zero_sales":
        assert by_code[DRIVE]["scenario_units"] == 0.0
        assert by_code[SALE]["scenario_units"] == 10.0
    if name == "above_100":
        assert plan["lead_to_sale_pct"] == 300.0
        assert [s["dealer_rate_pct"] for s in plan["stages"]] == [200.0, 150.0]
    if name in ("regional_drives_zero_synthetic", "all_drives_zero"):
        assert plan["stages"][0]["relative_rate"] is None
    if name == "regional_sales_zero":
        assert plan["stages"][1]["relative_rate"] is None
    if name == "equal_relative_shortfall":
        assert plan["stage_diagnosis"] == "both"
    if name == "worked":
        assert plan == worked_plan()
    # Transport parity with a fresh direct 37B call; no API recomputation.
    assert plan == db.get_dealer_funnel_actions(ID, MONTH)


@pytest.mark.parametrize("month", ["0000-01", "2025-06"])
def test_c2_no_prior_month_or_information(monkeypatch, month):
    stub_reads(monkeypatch, OWN, NORMAL, None, month=month, prior=False)
    response = get(month=month)
    assert response.status_code == 200
    plan = response.json()
    assert_plan(plan)
    assert plan["prior_lead_to_sale_pct"] is None
    assert plan["lead_to_sale_change_pp"] is None
    assert [a["code"] for a in plan["actions"]] == [SALE, DRIVE]


# C3: model validation, one changed field at a time and exact error location.


def assert_validation_error(model, data, location, error_type=None):
    with pytest.raises(ValidationError) as info:
        model.model_validate(data)
    assert any(
        tuple(e["loc"]) == location and (error_type is None or e["type"] == error_type)
        for e in info.value.errors()
    )


@pytest.mark.parametrize("name", SCHEMAS)
def test_c3_model_accepts_valid_fixture(name):
    model = getattr(models, name)
    payload = model_payload(name)
    assert model.model_validate(payload).model_dump(mode="json") == payload


@pytest.mark.parametrize("name,field", FIELDS)
def test_c3_model_requires_every_field(name, field):
    model = getattr(models, name)
    payload = model_payload(name)
    del payload[field]
    assert_validation_error(model, payload, (field,), "missing")


@pytest.mark.parametrize("name,field", NON_NULL)
def test_c3_model_rejects_null_in_non_nullable_field(name, field):
    model = getattr(models, name)
    payload = model_payload(name)
    payload[field] = None
    assert_validation_error(model, payload, (field,))


@pytest.mark.parametrize("name,field", NULLABLE)
def test_c3_nullable_field_is_required_but_accepts_null(name, field):
    # Structural model test only: cross-field business semantics belong to 37A/B.
    model = getattr(models, name)
    payload = model_payload(name)
    payload[field] = None
    result = model.model_validate(payload).model_dump(mode="json")
    assert field in result and result[field] is None


@pytest.mark.parametrize("name,field", ENUM_FIELDS)
def test_c3_invalid_literal_rejected_at_nested_location(name, field):
    model = models.DealerActionPlan
    plan = worked_plan()
    target, prefix = target_payload(plan, name)
    target[field] = "__invalid_literal__"
    assert_validation_error(model, plan, (*prefix, field), "literal_error")


@pytest.mark.parametrize("length", [0, 1, 3])
def test_c3_invalid_stage_length(length):
    model = models.DealerActionPlan
    plan = worked_plan()
    plan["stages"] = [copy.deepcopy(plan["stages"][0]) for _ in range(length)]
    assert_validation_error(
        model, plan, ("stages",), "too_short" if length < 2 else "too_long"
    )


def structural_actions(length):
    """Distinct codes at the five-item structural boundary, not a real plan."""
    sample = worked_plan()["actions"]
    # Both data checks are individually well-shaped; the pure engine decides
    # whether such codes can coexist with reviews in an actual response.
    reporting = dict(
        sample[2],
        code=REPORT,
        category="data_quality",
        stage=None,
        title="Check monthly data reporting",
        investigation_prompt="Confirm monthly reporting is complete.",
        dealer_value=None,
        comparison_value=None,
        comparison_basis=None,
        missing_fields=["units_sold"],
    )
    activity = dict(
        reporting,
        code=LEADS,
        title="Check lead activity",
        investigation_prompt="Confirm recorded lead activity.",
        missing_fields=[],
    )
    items = [reporting, activity, *sample, sample[0]]
    return [dict(item, sequence=i) for i, item in enumerate(items[:length], 1)]


def test_c3_six_actions_rejected():
    model = models.DealerActionPlan
    plan = worked_plan()
    plan["actions"] = structural_actions(6)
    assert_validation_error(model, plan, ("actions",), "too_long")


@pytest.mark.parametrize("length", [0, 5])
def test_c3_action_list_bounds_accepted_structurally(length):
    model = models.DealerActionPlan
    plan = worked_plan()
    # The structural upper bound is 5 even though all five codes cannot fire
    # together. Do not demand a cross-field business validator in the model.
    plan["actions"] = structural_actions(length)
    assert len(model.model_validate(plan).actions) == length


@pytest.mark.parametrize("sequence", [0, -1])
def test_c3_sequence_lower_bound(sequence):
    model = models.DealerActionPlan
    plan = worked_plan()
    plan["actions"][0]["sequence"] = sequence
    assert_validation_error(
        model, plan, ("actions", 0, "sequence"), "greater_than_equal"
    )


def test_c3_missing_fields_items_must_be_strings():
    model = models.DealerActionPlan
    plan = worked_plan()
    plan["actions"][0]["missing_fields"] = [None]
    assert_validation_error(
        model, plan, ("actions", 0, "missing_fields", 0), "string_type"
    )


@pytest.mark.parametrize("name,field", FIELDS)
def test_c3_missing_response_field_returns_500(monkeypatch, name, field):
    plan = worked_plan()
    target, _ = target_payload(plan, name)
    del target[field]
    calls = patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 500
    assert len(calls) == 1
    assert response.text == "Internal Server Error"


@pytest.mark.parametrize("name,field", NON_NULL)
def test_c3_null_response_field_returns_500(monkeypatch, name, field):
    plan = worked_plan()
    target, _ = target_payload(plan, name)
    target[field] = None
    calls = patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert len(calls) == 1


@pytest.mark.parametrize("name,field", ENUM_FIELDS)
def test_c3_invalid_response_enum_returns_500(monkeypatch, name, field):
    plan = worked_plan()
    target, _ = target_payload(plan, name)
    target[field] = "__invalid_literal__"
    calls = patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert len(calls) == 1


@pytest.mark.parametrize("field,length", [("stages", 1), ("stages", 3), ("actions", 6)])
def test_c3_invalid_response_array_length_returns_500(monkeypatch, field, length):
    plan = worked_plan()
    plan[field] = [copy.deepcopy(plan[field][0]) for _ in range(length)]
    calls = patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert len(calls) == 1


WRONG_TYPES = [
    (name, field, {"not": "a scalar or array"})
    for name, field in FIELDS
    if (name, field) not in ENUM_FIELDS
]


@pytest.mark.parametrize("name,field,value", WRONG_TYPES)
def test_c3_non_coercible_model_type_rejected(name, field, value):
    model = getattr(models, name)
    payload = model_payload(name)
    payload[field] = copy.deepcopy(value)
    assert_validation_error(model, payload, (field,))


@pytest.mark.parametrize("name,field,value", WRONG_TYPES)
def test_c3_non_coercible_response_type_returns_500(monkeypatch, name, field, value):
    plan = worked_plan()
    target, _ = target_payload(plan, name)
    target[field] = copy.deepcopy(value)
    calls = patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert calls == [{"dealer_id": ID, "month": MONTH}]


def test_c3_lax_types_and_ignored_extras_follow_day36(monkeypatch):
    expected = worked_plan()
    source = copy.deepcopy(expected)
    source["dealer_id"] = str(ID)
    source["lead_to_sale_pct"] = 4
    source["extra_plan_key"] = "not exposed"
    source["stages"][0]["extra_stage_key"] = "not exposed"
    source["actions"][0]["extra_action_key"] = "not exposed"
    calls = patch_plan(monkeypatch, source)
    response = get()
    assert response.status_code == 200
    assert response.json() == expected
    assert_plan(response.json())
    assert calls == [{"dealer_id": ID, "month": MONTH}]


# C4: request validation and zero delegation. Do not pin loc order.
INVALID_MONTHS = [
    "",
    "2026-9",
    "2026-00",
    "2026-13",
    "2026-09\n",
    " 2026-09",
    "2026-09 ",
    "2026/09",
    "abcd",
    "２０２６-０９",
    "2026-０９",
    "202609",
    "2026-09-01",
]
INVALID_IDS = ["abc", "1.5", "true", "%20", "10x"]


@pytest.fixture
def request_validation_guard(monkeypatch):
    unexpected = []

    def forbidden(*args, **kwargs):
        unexpected.append((args, kwargs))
        raise AssertionError("database called during request validation")

    monkeypatch.setattr(db, "get_dealer_funnel_actions", forbidden)
    monkeypatch.setattr(db, "get_engine", forbidden)
    yield
    assert unexpected == []


def assert_422(response, locations):
    assert response.status_code == 422
    details = response.json()["detail"]
    assert isinstance(details, list)
    assert set(locations) <= {tuple(item["loc"]) for item in details}


@pytest.mark.parametrize("month", INVALID_MONTHS)
def test_c4_malformed_month_never_delegates(
    monkeypatch,
    request_validation_guard,
    month,
):
    calls = patch_plan(monkeypatch)
    assert_422(get(month=month), [("query", "month")])
    assert calls == []


def test_c4_missing_month_never_delegates(monkeypatch, request_validation_guard):
    calls = patch_plan(monkeypatch)
    assert_422(get(month=None), [("query", "month")])
    assert calls == []


@pytest.mark.parametrize("dealer_id", INVALID_IDS)
def test_c4_invalid_dealer_id_never_delegates(
    monkeypatch,
    request_validation_guard,
    dealer_id,
):
    calls = patch_plan(monkeypatch)
    assert_422(get(dealer_id=dealer_id), [("path", "dealer_id")])
    assert calls == []


@pytest.mark.parametrize("month", ["2026-13", None])
def test_c4_both_invalid_fields_report_both_locations(
    monkeypatch,
    request_validation_guard,
    month,
):
    calls = patch_plan(monkeypatch)
    assert_422(get("abc", month), [("path", "dealer_id"), ("query", "month")])
    assert calls == []


def test_c4_invalid_month_precedes_unknown_dealer(
    monkeypatch,
    request_validation_guard,
):
    calls = patch_plan(monkeypatch, error=db.DealerNotFoundError("not reached"))
    assert_422(get(999999, "bad"), [("query", "month")])
    assert calls == []


# C5: exact domain mapping, internal failures never become 404 or leak.
@pytest.mark.parametrize(
    "error_type,status,message",
    [
        (db.InvalidMonthError, 422, "Invalid month from database"),
        (db.DealerNotFoundError, 404, "Dealer 7 not found"),
        (db.MonthNotFoundError, 404, "Month 2025-06 not found"),
    ],
)
def test_c5_domain_exception_mapping(monkeypatch, error_type, status, message):
    calls = patch_plan(monkeypatch, error=error_type(message))
    response = get()
    assert response.status_code == status
    assert response.json() == {"detail": message}
    assert calls == [{"dealer_id": ID, "month": MONTH}]


@pytest.mark.parametrize(
    "error_type",
    [
        db.ScorecardConsistencyError,
        db.ActionPlanConsistencyError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        OSError,
    ],
)
def test_c5_internal_errors_are_500_without_leaking(monkeypatch, error_type):
    secret = "C7 C11: private internal diagnostic 37C"
    calls = patch_plan(monkeypatch, error=error_type(secret))
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert calls == [{"dealer_id": ID, "month": MONTH}]


@pytest.mark.parametrize("error_type", [db.MonthNotFoundError, db.DealerNotFoundError])
def test_c5_not_found_after_successful_scorecard_is_500(monkeypatch, error_type):
    _, _, calls = stub_reads(
        monkeypatch,
        OWN,
        NORMAL,
        -1.0,
        snapshot_error=error_type("private snapshot diagnostic"),
    )
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert calls == [("scorecard", ID, MONTH), ("snapshot", MONTH)]


@pytest.mark.parametrize("dealer", [(None, None, 4), (0, 20, 4), (100, 20, None)])
def test_c5_movement_contradiction_is_500_not_422(monkeypatch, dealer):
    _, _, calls = stub_reads(monkeypatch, dealer, NORMAL, -1.0)
    response = get()
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert calls == [("scorecard", ID, MONTH), ("snapshot", MONTH)]


# C6: exact delegation, no serializer or extra database calls.
@pytest.mark.parametrize(
    "dealer_id,month",
    [(105, "2026-03"), (7, "0000-01"), (2**70, "9999-12")],
)
def test_c6_exact_forwarding_and_no_extra_reads(monkeypatch, dealer_id, month):
    plan = worked_plan()
    plan.update(dealer_id=dealer_id, month=month)
    calls = patch_plan(monkeypatch, plan)
    forbidden_calls = []

    def forbidden(*args, **kwargs):
        forbidden_calls.append((args, kwargs))
        raise AssertionError("API attempted an extra read or DataFrame serialization")

    for name in (
        "to_records",
        "get_dealer_funnel_scorecard",
        "get_regional_funnel_snapshot",
        "get_dealer_funnel_history",
        "get_dealer_funnel_opportunities",
        "get_dealer_funnel_movement",
        "get_dealer_funnel_ranking",
    ):
        monkeypatch.setattr(api, name, forbidden)
    monkeypatch.setattr(db, "get_engine", forbidden)
    monkeypatch.setattr(db, "get_dealer_funnel_actions", forbidden)
    response = get(dealer_id, month)
    assert response.status_code == 200
    assert response.json() == plan
    assert calls == [{"dealer_id": dealer_id, "month": month}]
    assert type(calls[0]["dealer_id"]) is int
    assert type(calls[0]["month"]) is str
    assert forbidden_calls == []


@pytest.mark.parametrize("change", [-4.7e-36, -2e-17, 0.0, 4.7e-36])
def test_c6_authoritative_change_is_never_rounded_or_recomputed(monkeypatch, change):
    # Valid composed input; displayed difference is -1.0, not the tiny delta.
    stub_reads(monkeypatch, OWN, NORMAL, change)
    response = get()
    assert response.status_code == 200
    plan = response.json()
    assert plan["lead_to_sale_change_pp"] == change
    assert (DECLINE in [a["code"] for a in plan["actions"]]) == (change < 0)


@pytest.mark.parametrize(
    "field",
    [
        "estimated_opportunity_units",
        "lead_to_sale_change_pp",
        "prior_lead_to_sale_pct",
        "lead_to_sale_pct",
        "regional_lead_to_sale_pct",
    ],
)
def test_c6_display_precision_pass_through(monkeypatch, field):
    # Isolate HTTP serialization from composition: the API must not recalculate
    # authoritative values, even when the independent stub is not a real read.
    plan = worked_plan()
    plan[field] = 4.7e-36 if field != "lead_to_sale_change_pp" else -4.7e-36
    patch_plan(monkeypatch, plan)
    response = get()
    assert response.status_code == 200
    assert response.json() == plan


# C7: real database integration and scorecard parity. Imports of earlier
# test helpers are deferred to runtime so the HTTP-only subset can collect
# independently of the CSV-oracle modules.
@pytest.fixture(scope="module")
def database_integrity():
    from test_db_actions import table_hashes

    with db.get_engine().connect() as connection:
        before = table_hashes(connection)
    assert len(before) == 6
    yield
    with db.get_engine().connect() as connection:
        assert table_hashes(connection) == before


@pytest.fixture
def transaction_connection(database_integrity, monkeypatch):
    with db.get_engine().connect() as connection:
        transaction = connection.begin()
        monkeypatch.setattr(db, "get_engine", lambda: connection)
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.mark.parametrize(
    "month_index",
    [0, 1],
    ids=["first_seeded_month", "reporting_seeded_month"],
)
def test_c7_every_dealer_shared_fields_and_direct_db_parity(
    database_integrity,
    month_index,
):
    from test_db_actions import IDS, SEEDED_MONTHS

    month = SEEDED_MONTHS[month_index]
    assert len(IDS) == 40
    for dealer_id in IDS:
        response = get(dealer_id, month)
        assert response.status_code == 200, (dealer_id, month)
        plan = response.json()
        assert_plan(plan)
        assert plan == db.get_dealer_funnel_actions(dealer_id, month)
        scorecard = scorecard_get(dealer_id, month)
        assert scorecard.status_code == 200
        assert {f: plan[f] for f in SHARED_FIELDS} == {
            f: scorecard.json()[f] for f in SHARED_FIELDS
        }


@pytest.mark.parametrize(
    "case",
    [
        "unknown_dealer",
        "unknown_month",
        "both_unknown",
        "bad_month_unknown_dealer",
        "bad_id",
        "missing_month",
        "both_invalid",
        "first_month",
        "valid",
    ],
)
def test_c7_real_status_and_error_precedence(database_integrity, case):
    from test_db_actions import (
        ABSENT_MONTH,
        FIRST_ID,
        FIRST_MONTH,
        UNKNOWN_ID,
    )
    from test_db_actions import (
        MONTH as REAL_MONTH,
    )

    dealer_id, month, expected = {
        "unknown_dealer": (UNKNOWN_ID, REAL_MONTH, 404),
        "unknown_month": (FIRST_ID, ABSENT_MONTH, 404),
        "both_unknown": (UNKNOWN_ID, ABSENT_MONTH, 404),
        "bad_month_unknown_dealer": (UNKNOWN_ID, "bad", 422),
        "bad_id": ("abc", REAL_MONTH, 422),
        "missing_month": (FIRST_ID, None, 422),
        "both_invalid": ("abc", "bad", 422),
        "first_month": (FIRST_ID, FIRST_MONTH, 200),
        "valid": (FIRST_ID, REAL_MONTH, 200),
    }[case]
    response = get(dealer_id, month)
    scorecard = scorecard_get(dealer_id, month)
    assert response.status_code == scorecard.status_code == expected
    if expected == 404:
        # A missing route also returns 404; exact domain detail distinguishes it.
        expected_detail = (
            f"Dealer {dealer_id} not found"
            if case in ("unknown_dealer", "both_unknown")
            else f"Month {month} not found"
        )
        assert response.json() == scorecard.json() == {"detail": expected_detail}
    elif expected == 422:
        assert {tuple(e["loc"]) for e in response.json()["detail"]} == {
            tuple(e["loc"]) for e in scorecard.json()["detail"]
        }
    else:
        assert_plan(response.json())
        assert {f: response.json()[f] for f in SHARED_FIELDS} == {
            f: scorecard.json()[f] for f in SHARED_FIELDS
        }


REAL_EDGES = [
    "missing_leads",
    "missing_sales",
    "zero_leads_and_drives",
    "zero_leads_positive_drives",
    "zero_leads_missing_sales",
    "zero_drives",
    "zero_sales",
    "regional_leads_missing",
    "regional_sales_missing",
    "regional_drives_zero",
    "regional_sales_zero",
    "overall_above_drive_below",
    "above_100",
    "prior_absent",
    "exact_equal",
]


def prepare_real_edge(connection, case, b):
    # Mirror the approved B12 rolled-back fixture inputs, not its test functions.
    if case == "missing_leads":
        b.delete_leads(connection, b.FIRST_ID)
    elif case == "missing_sales":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 100, 5, 1)
        b.delete_sales(connection, b.FIRST_ID)
    elif case == "zero_leads_and_drives":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 0, 3, 0)
    elif case == "zero_leads_positive_drives":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 0, 1, 50)
    elif case == "zero_leads_missing_sales":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 0, 0, 0)
        b.delete_sales(connection, b.FIRST_ID)
    elif case == "zero_drives":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 50, 5, 0)
    elif case == "zero_sales":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 100, 0, 1)
    elif case == "regional_leads_missing":
        b.delete_leads(connection, b.OTHER_SAME_REGION)
    elif case == "regional_sales_missing":
        b.delete_sales(connection, b.OTHER_SAME_REGION)
    elif case in ("regional_drives_zero", "regional_sales_zero"):
        for row in b.base_rows(b.MONTH):
            if row["dealer_id"] in b.SAME_REGION:
                b.set_counts(
                    connection,
                    row["dealer_id"],
                    b.MONTH,
                    row["leads"],
                    0 if case == "regional_sales_zero" else row["units_sold"],
                    0 if case == "regional_drives_zero" else row["test_drives"],
                )
    elif case == "overall_above_drive_below":
        for dealer_id in b.SAME_REGION:
            b.set_counts(connection, dealer_id, b.MONTH, 100, 10, 30)
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 100, 12, 20)
    elif case == "above_100":
        b.set_counts(connection, b.FIRST_ID, b.MONTH, 10, 30, 20)
    elif case == "prior_absent":
        for table in ("leads_monthly", "sales_monthly"):
            connection.execute(
                text(f"DELETE FROM {table} WHERE month = :m"), {"m": b.PRIOR}
            )
    elif case == "exact_equal":
        for dealer_id in b.SAME_REGION:
            b.set_counts(connection, dealer_id, b.MONTH, 100, 10, 30)
        b.set_counts(connection, b.FIRST_ID, b.PRIOR, 100, 10, 30)
    else:
        raise AssertionError(case)


@pytest.mark.parametrize("case", REAL_EDGES)
def test_c7_real_edge_fixture_matches_approved_oracle(transaction_connection, case):
    import test_db_actions as b

    prepare_real_edge(transaction_connection, case, b)
    response = get(b.FIRST_ID, b.MONTH)
    assert response.status_code == 200
    plan = response.json()
    assert_plan(plan)
    record, regional = b.real_reads(b.FIRST_ID, b.MONTH)
    assert plan == b.expected_plan(record, regional)
    assert plan == db.get_dealer_funnel_actions(b.FIRST_ID, b.MONTH)
    scorecard = scorecard_get(b.FIRST_ID, b.MONTH)
    assert scorecard.status_code == 200
    assert {f: plan[f] for f in SHARED_FIELDS} == {
        f: scorecard.json()[f] for f in SHARED_FIELDS
    }
