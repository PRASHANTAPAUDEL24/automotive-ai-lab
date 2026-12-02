"""Day 36 HTTP contract for the dealer funnel scorecard.

``GET /dealers/{dealer_id}/funnel/scorecard?month=YYYY-MM`` returns one flat
JSON object (never a list) with the 22 fields of ``DealerFunnelScorecard``, in
order, all required. Six fields are never null (``dealer_id``,
``dealer_name``, ``region``, ``month``, ``ranked_dealers``,
``opportunity_dealers``); the other 16 are nullable but always present. The
route requires the serialized result of
``db.get_dealer_funnel_scorecard(dealer_id, month)`` to hold exactly one record
(zero or several is a server error, never a first-record guess) and then returns
that record unchanged.

Status mapping: a malformed month or non-integer dealer id is 422 (checked
before the database and before dealer existence); an unknown dealer or a
month without lead rows is 404, the dealer first; ``ScorecardConsistencyError``
and every other failure is 500 and must never leak as a 404 or expose its
message. Response validation failures (a missing field, a null in a non-null
field, a wrong type) are 500.

Values come from the independent Fraction oracle of the database tests and
from the database function itself. Missing implementation fails each test
individually: nothing here imports the new function or model at collection.
"""

import inspect

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from test_db_dealer_funnel_scorecard import (
    ABSENT_MONTH,
    FIELDS,
    FIRST_ID,
    FIRST_MONTH,
    FLOAT_FIELDS,
    IDS,
    INTEGER_FIELDS,
    MAX_INT,
    MONTH,
    MONTHS,
    NON_NULL,
    PRIOR,
    SAME_REGION,
    STRING_FIELDS,
    blank_rows,
    drop_leads,
    expected_scorecard,
    isolate,
    put,
    real_expected,
)
from test_dealer_funnel_opportunities import base_rows
from test_month_format_contract import MONTH_PARAMETERS

import api
import db
from api import app

TEMPLATE = "/dealers/{dealer_id}/funnel/scorecard"
NULLABLE = [field for field in FIELDS if field not in NON_NULL]
DESCRIPTIONS = {
    "dealer_id": "Unique dealer identifier",
    "dealer_name": "Dealer business name",
    "region": "Dealer sales region",
    "month": "Reporting month in YYYY-MM format",
    "leads": (
        "Recorded leads in the reporting month. Null when the dealer has no lead row"
    ),
    "test_drives": (
        "Recorded test drives in the reporting month. "
        "Null when the dealer has no lead row"
    ),
    "units_sold": (
        "Aggregated vehicle sales in the reporting month. "
        "Null when the dealer has no sales rows"
    ),
    "test_drive_rate_pct": (
        "Test drives as a percentage of leads. Null when leads are missing or zero"
    ),
    "drive_to_sale_pct": (
        "Units sold as a percentage of test drives. "
        "Null when sales are missing or test drives are missing or zero"
    ),
    "lead_to_sale_pct": (
        "Units sold as a percentage of leads. "
        "Null when sales are missing or leads are missing or zero"
    ),
    "conversion_rank": (
        "Network rank by lead-to-sale conversion; 1 is the highest. "
        "Null when the dealer's conversion is undefined"
    ),
    "ranked_dealers": (
        "Number of dealers with a defined lead-to-sale conversion "
        "in the reporting month"
    ),
    "regional_lead_to_sale_pct": (
        "Regional units sold as a percentage of regional leads. "
        "Null when the regional benchmark is unavailable"
    ),
    "lead_to_sale_gap_pp": (
        "Regional minus dealer lead-to-sale rate, in percentage points. "
        "Positive only for dealers below the benchmark; zero or negative "
        "otherwise. Null when either rate is unavailable"
    ),
    "estimated_opportunity_units": (
        "Estimated units the dealer would add at the regional rate. "
        "Null unless the dealer is below its regional benchmark"
    ),
    "opportunity_rank": (
        "Network rank by estimated opportunity units; 1 is the largest. "
        "Null unless the dealer is below its regional benchmark"
    ),
    "opportunity_dealers": (
        "Number of dealers below their regional benchmark in the reporting month"
    ),
    "prior_month": (
        "Immediately preceding calendar month in YYYY-MM format. "
        "Null when that month has no lead data"
    ),
    "prior_lead_to_sale_pct": (
        "Prior-month units sold as a percentage of leads. Null when unavailable"
    ),
    "lead_to_sale_change_pp": (
        "Reporting-month minus prior-month lead-to-sale rate, in percentage "
        "points; negative values are deterioration. Null when the dealer is "
        "not comparable in both months"
    ),
    "movement_rank": (
        "Network movement rank; 1 represents the largest deterioration. "
        "Null when the dealer is not comparable"
    ),
    "movement_dealers": (
        "Number of dealers comparable in both months. "
        "Null when the prior month has no lead data"
    ),
}
client = TestClient(app, raise_server_exceptions=False)


def path(dealer_id=FIRST_ID):
    return f"/dealers/{dealer_id}/funnel/scorecard"


def get(dealer_id=FIRST_ID, month=MONTH):
    return client.get(path(dealer_id), params={"month": month})


def valid_row(**overrides):
    row = {
        "dealer_id": 101,
        "dealer_name": "Test Dealer",
        "region": "Central",
        "month": MONTH,
        "leads": 150,
        "test_drives": 60,
        "units_sold": 20,
        "test_drive_rate_pct": 40.0,
        "drive_to_sale_pct": 100 / 3,
        "lead_to_sale_pct": 20 * 100 / 150,
        "conversion_rank": 12,
        "ranked_dealers": 40,
        "regional_lead_to_sale_pct": 15.0,
        "lead_to_sale_gap_pp": 15.0 - 20 * 100 / 150,
        "estimated_opportunity_units": 2.5,
        "opportunity_rank": 3,
        "opportunity_dealers": 18,
        "prior_month": PRIOR,
        "prior_lead_to_sale_pct": 14.0,
        "lead_to_sale_change_pp": 20 * 100 / 150 - 14.0,
        "movement_rank": 5,
        "movement_dealers": 38,
    }
    row.update(overrides)
    return row


def patch_query(monkeypatch, function):
    monkeypatch.setattr(api, "get_dealer_funnel_scorecard", function, raising=False)


def returning(row):
    return lambda *args, **kwargs: pd.DataFrame([row], columns=FIELDS, dtype=object)


def assert_payload(payload, expected):
    """One flat object, FIELDS order, exact JSON types, oracle values."""
    assert isinstance(payload, dict)
    assert list(payload) == FIELDS
    for field in FIELDS:
        wanted, got = expected[field], payload[field]
        label = f"{field} (dealer {expected['dealer_id']} {expected['month']})"
        if wanted is None:
            assert got is None, label
            continue
        assert got is not None, label
        if field in FLOAT_FIELDS:
            assert type(got) is float, label
            tolerance = 1e-12 if field == "lead_to_sale_change_pp" else 1e-9
            assert got == pytest.approx(float(wanted), rel=tolerance, abs=0.0), label
        else:
            assert got == wanted, label
            assert type(got) is (str if field in STRING_FIELDS else int), label
    for field in NON_NULL:
        assert payload[field] is not None, field


@pytest.fixture
def transaction_connection(monkeypatch):
    with db.get_engine().connect() as connection:
        transaction = connection.begin()
        monkeypatch.setattr(db, "get_engine", lambda: connection)
        try:
            yield connection
        finally:
            transaction.rollback()


# ---------------------------------------------------------------------------
# Real data: values, reconciliation with the database layer.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("month", [MONTHS[1], MONTH])
def test_every_dealer_matches_the_independent_oracle(month):
    for dealer_id in IDS:
        response = get(dealer_id, month)
        assert response.status_code == 200, response.text
        assert_payload(response.json(), real_expected(dealer_id, month))


@pytest.mark.parametrize("month", MONTHS)
def test_response_equals_the_database_record_for_sampled_dealers(month):
    for dealer_id in (IDS[0], IDS[len(IDS) // 2], IDS[-1]):
        response = get(dealer_id, month)
        assert response.status_code == 200, response.text
        record = db.to_records(db.get_dealer_funnel_scorecard(dealer_id, month))[0]
        assert response.json() == record
        assert list(response.json()) == FIELDS


def test_first_month_serves_null_prior_and_movement_fields():
    response = get(FIRST_ID, FIRST_MONTH)
    assert response.status_code == 200
    payload = response.json()
    assert_payload(payload, real_expected(FIRST_ID, FIRST_MONTH))
    for field in FIELDS[-5:]:
        assert field in payload and payload[field] is None, field


def test_response_is_a_single_object_not_a_list():
    response = get()
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    payload = response.json()
    assert isinstance(payload, dict) and not isinstance(payload, list)
    assert list(payload) == FIELDS


# ---------------------------------------------------------------------------
# Shaped data through HTTP.
# ---------------------------------------------------------------------------


def test_missing_lead_row_is_served_with_nulls(transaction_connection):
    rows = drop_leads(transaction_connection, base_rows(MONTH), FIRST_ID, MONTH)
    response = get(FIRST_ID, MONTH)
    assert response.status_code == 200, response.text
    assert_payload(
        response.json(), expected_scorecard(FIRST_ID, rows, base_rows(PRIOR))
    )
    assert response.json()["leads"] is None
    assert response.json()["conversion_rank"] is None


def test_empty_populations_are_zero_not_null(transaction_connection):
    isolate(transaction_connection, MONTH, PRIOR)
    rows, prior_rows = blank_rows(MONTH), blank_rows(PRIOR)
    for dealer_id in IDS:
        prior_rows = put(transaction_connection, prior_rows, dealer_id, PRIOR, 10, 1)
        rows = put(transaction_connection, rows, dealer_id, MONTH, 0, 0)
    response = get(FIRST_ID, MONTH)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert_payload(payload, expected_scorecard(FIRST_ID, rows, prior_rows))
    assert payload["ranked_dealers"] == 0 and payload["opportunity_dealers"] == 0
    assert payload["movement_dealers"] == 0
    assert payload["conversion_rank"] is None


def test_year_zero_january_serves_null_prior_without_movement(transaction_connection):
    isolate(transaction_connection, "0000-01")
    rows = put(
        transaction_connection, blank_rows("0000-01"), FIRST_ID, "0000-01", 10, 2
    )
    response = get(FIRST_ID, "0000-01")
    assert response.status_code == 200, response.text
    assert_payload(response.json(), expected_scorecard(FIRST_ID, rows, None))


# ---------------------------------------------------------------------------
# Forwarding, validation and error precedence.
# ---------------------------------------------------------------------------


def test_exact_forwarding_of_dealer_id_and_month(monkeypatch):
    calls = []

    def fake(*args, **kwargs):
        calls.append(
            inspect.signature(db.get_dealer_funnel_scorecard).bind(*args, **kwargs)
        )
        return pd.DataFrame([valid_row()], columns=FIELDS, dtype=object)

    patch_query(monkeypatch, fake)
    assert get(105, "2026-03").status_code == 200
    assert len(calls) == 1
    assert dict(calls[0].arguments) == {"dealer_id": 105, "month": "2026-03"}
    assert type(calls[0].arguments["dealer_id"]) is int
    assert type(calls[0].arguments["month"]) is str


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


@pytest.mark.parametrize("month", INVALID_MONTHS)
def test_invalid_month_is_422_before_the_database(monkeypatch, month):
    calls = []
    patch_query(monkeypatch, lambda *a, **k: calls.append((a, k)))
    response = get(FIRST_ID, month)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert any(item["loc"] == ["query", "month"] for item in detail)
    assert calls == []


def test_missing_month_is_422_before_the_database(monkeypatch):
    calls = []
    patch_query(monkeypatch, lambda *a, **k: calls.append((a, k)))
    response = client.get(path())
    assert response.status_code == 422
    assert any(item["loc"] == ["query", "month"] for item in response.json()["detail"])
    assert calls == []


@pytest.mark.parametrize("dealer_id", ["abc", "1.5", "true", "%20", "10x"])
def test_non_integer_dealer_id_is_422_before_the_database(monkeypatch, dealer_id):
    calls = []
    patch_query(monkeypatch, lambda *a, **k: calls.append((a, k)))
    response = client.get(path(dealer_id), params={"month": MONTH})
    assert response.status_code == 422
    assert any(
        item["loc"] == ["path", "dealer_id"] for item in response.json()["detail"]
    )
    assert calls == []


def test_malformed_month_wins_over_an_unknown_dealer():
    response = get(999999, "2026-13")
    assert response.status_code == 422
    assert any(item["loc"] == ["query", "month"] for item in response.json()["detail"])


def test_unknown_dealer_is_404_with_exact_detail():
    response = get(999999, MONTH)
    assert response.status_code == 404
    assert response.json() == {"detail": "Dealer 999999 not found"}


def test_unknown_dealer_wins_over_an_absent_month():
    response = get(999999, ABSENT_MONTH)
    assert response.status_code == 404
    assert response.json() == {"detail": "Dealer 999999 not found"}


@pytest.mark.parametrize("month", [ABSENT_MONTH, "2024-09", "0000-01"])
def test_absent_month_is_404_with_exact_detail(month):
    response = get(FIRST_ID, month)
    assert response.status_code == 404
    assert response.json() == {"detail": f"Month {month} not found"}


@pytest.mark.parametrize("dealer_id", [0, -1, 2**31, 2**63, 2**70])
def test_unknown_dealer_ids_behave_like_the_funnel_history_route(dealer_id):
    existing = client.get(f"/dealers/{dealer_id}/funnel")
    scorecard = get(dealer_id, MONTH)
    assert existing.status_code == 404
    assert scorecard.status_code == existing.status_code
    assert scorecard.json() == existing.json()


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (db.InvalidMonthError("Invalid month: '2026-09'. Expected YYYY-MM."), 422),
        (db.MonthNotFoundError("Month 2026-09 not found"), 404),
        (db.DealerNotFoundError("Dealer 101 not found"), 404),
    ],
)
def test_database_exception_mapping(monkeypatch, error, status):
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        raise error

    patch_query(monkeypatch, fake)
    response = get(101, MONTH)
    assert response.status_code == status
    assert response.json() == {"detail": str(error)}
    assert len(calls) == 1


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("private internal diagnostic"),
        ValueError("private internal diagnostic"),
        db.ScorecardConsistencyError("private internal diagnostic"),
        db.InvalidLimitError("private internal diagnostic"),
        KeyError("private internal diagnostic"),
        TypeError("private internal diagnostic"),
        OSError("private internal diagnostic"),
        AssertionError("private internal diagnostic"),
        OperationalError(
            "SELECT private_column FROM private_table",
            {},
            Exception("private internal diagnostic"),
        ),
    ],
    ids=lambda error: type(error).__name__,
)
def test_unexpected_and_consistency_errors_are_500_without_leaking(monkeypatch, error):
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        raise error

    patch_query(monkeypatch, fake)
    response = get(101, MONTH)
    assert response.status_code == 500
    for secret in ("private internal diagnostic", "private_table", "private_column"):
        assert secret not in response.text, secret
    assert len(calls) == 1


def test_a_database_raised_invalid_month_is_422_with_one_invocation(monkeypatch):
    calls = []
    message = "Invalid month: '2026-09'. Expected YYYY-MM."

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        raise db.InvalidMonthError(message)

    patch_query(monkeypatch, fake)
    response = get(101, MONTH)
    assert response.status_code == 422
    assert response.json() == {"detail": message}
    assert len(calls) == 1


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
def test_a_contradicting_composed_read_is_500_not_404(monkeypatch, target, failure):
    def failing(*args, **kwargs):
        raise failure

    monkeypatch.setattr(db, target, failing)
    response = get(FIRST_ID, MONTH)
    assert response.status_code == 500
    assert "gone" not in response.text


# ---------------------------------------------------------------------------
# Response validation and serialization.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", FIELDS)
def test_missing_response_field_is_500(monkeypatch, field):
    row = valid_row()
    del row[field]
    patch_query(monkeypatch, lambda *a, **k: pd.DataFrame([row]))
    assert get(101, MONTH).status_code == 500


@pytest.mark.parametrize("field", sorted(NON_NULL))
def test_null_in_a_non_nullable_field_is_500(monkeypatch, field):
    patch_query(monkeypatch, returning(valid_row(**{field: None})))
    assert get(101, MONTH).status_code == 500


@pytest.mark.parametrize("field", NULLABLE)
def test_null_in_a_nullable_field_is_served_as_null(monkeypatch, field):
    patch_query(monkeypatch, returning(valid_row(**{field: None})))
    response = get(101, MONTH)
    assert response.status_code == 200, response.text
    assert response.json()[field] is None
    assert list(response.json()) == FIELDS


@pytest.mark.parametrize("field", sorted(FLOAT_FIELDS))
def test_nan_in_a_nullable_float_is_served_as_null(monkeypatch, field):
    patch_query(monkeypatch, returning(valid_row(**{field: float("nan")})))
    response = get(101, MONTH)
    assert response.status_code == 200, response.text
    assert response.json()[field] is None


@pytest.mark.parametrize("field", FIELDS)
def test_incompatible_response_type_is_500(monkeypatch, field):
    value = 123 if field in STRING_FIELDS else "invalid"
    patch_query(monkeypatch, returning(valid_row(**{field: value})))
    assert get(101, MONTH).status_code == 500


def test_an_empty_result_is_500(monkeypatch):
    patch_query(monkeypatch, lambda *a, **k: pd.DataFrame(columns=FIELDS))
    assert get(101, MONTH).status_code == 500


@pytest.mark.parametrize("count", [2, 3])
def test_a_multi_row_result_is_500_without_leaking(monkeypatch, count):
    rows = [valid_row(dealer_name=f"Private Dealer {n}") for n in range(count)]
    patch_query(
        monkeypatch,
        lambda *a, **k: pd.DataFrame(rows, columns=FIELDS, dtype=object),
    )
    response = get(101, MONTH)
    assert response.status_code == 500
    assert "Private Dealer" not in response.text
    assert "Test Dealer" not in response.text


def test_a_multi_row_result_of_distinct_dealers_is_never_served_first_row_only(
    monkeypatch,
):
    rows = [valid_row(dealer_id=101), valid_row(dealer_id=102)]
    patch_query(
        monkeypatch,
        lambda *a, **k: pd.DataFrame(rows, columns=FIELDS, dtype=object),
    )
    response = get(101, MONTH)
    assert response.status_code != 200
    assert response.status_code == 500


@pytest.mark.parametrize("change", [-12.345678912345, 0.0, 4.7e-36, -4.7e-36, 7.25])
def test_signed_and_tiny_values_are_not_rounded_or_recomputed(monkeypatch, change):
    patch_query(monkeypatch, returning(valid_row(lead_to_sale_change_pp=change)))
    payload = get(101, MONTH).json()
    assert type(payload["lead_to_sale_change_pp"]) is float
    assert payload["lead_to_sale_change_pp"] == change


@pytest.mark.parametrize(
    "field", ["lead_to_sale_gap_pp", "estimated_opportunity_units"]
)
@pytest.mark.parametrize("value", [4.7e-36, 1e-17, 5.8e-9, 9.999999e-7])
def test_tiny_positive_opportunity_values_keep_full_precision(
    monkeypatch, field, value
):
    patch_query(monkeypatch, returning(valid_row(**{field: value})))
    payload = get(101, MONTH).json()
    assert type(payload[field]) is float
    assert payload[field] == value
    assert payload[field] > 0


@pytest.mark.parametrize("value", [4.7e-36, 1e-17, 5.8e-9, 100 / MAX_INT])
def test_tiny_prior_rates_and_movements_keep_full_precision(monkeypatch, value):
    patch_query(
        monkeypatch,
        returning(
            valid_row(prior_lead_to_sale_pct=value, lead_to_sale_change_pp=-value)
        ),
    )
    payload = get(101, MONTH).json()
    assert payload["prior_lead_to_sale_pct"] == value
    assert payload["lead_to_sale_change_pp"] == -value


def test_sub_resolution_gap_and_units_survive_http_end_to_end(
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
    response = get(below, MONTH)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert_payload(payload, expected_scorecard(below, rows, base_rows(PRIOR)))
    assert 0 < payload["lead_to_sale_gap_pp"] < 1e-6
    assert 0 < payload["estimated_opportunity_units"] < 1
    assert payload["opportunity_rank"] is not None


def test_one_unit_movement_at_maximum_leads_survives_http_end_to_end(
    transaction_connection,
):
    prior_rows = put(
        transaction_connection, base_rows(PRIOR), FIRST_ID, PRIOR, MAX_INT, 1000
    )
    rows = put(
        transaction_connection, base_rows(MONTH), FIRST_ID, MONTH, MAX_INT, 1001, 5
    )
    response = get(FIRST_ID, MONTH)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert_payload(payload, expected_scorecard(FIRST_ID, rows, prior_rows))
    assert 0 < payload["lead_to_sale_change_pp"] < 1e-6
    assert payload["lead_to_sale_change_pp"] == pytest.approx(100 / MAX_INT, rel=1e-9)
    assert payload["prior_lead_to_sale_pct"] > 0


def test_movement_below_float_resolution_survives_http_end_to_end(
    transaction_connection,
):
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
    response = get(FIRST_ID, MONTH)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert_payload(payload, expected_scorecard(FIRST_ID, rows, prior_rows))
    assert 0 < payload["lead_to_sale_change_pp"] < 1e-16


def test_genuine_zeros_are_not_nulls(monkeypatch):
    zeros = {
        "leads": 0,
        "test_drives": 0,
        "units_sold": 0,
        "test_drive_rate_pct": 0.0,
        "drive_to_sale_pct": 0.0,
        "lead_to_sale_pct": 0.0,
        "ranked_dealers": 0,
        "regional_lead_to_sale_pct": 0.0,
        "lead_to_sale_gap_pp": 0.0,
        "estimated_opportunity_units": 0.0,
        "opportunity_dealers": 0,
        "prior_lead_to_sale_pct": 0.0,
        "lead_to_sale_change_pp": 0.0,
        "movement_dealers": 0,
    }
    patch_query(monkeypatch, returning(valid_row(**zeros)))
    payload = get(101, MONTH).json()
    for field, value in zeros.items():
        assert payload[field] == value, field
        assert payload[field] is not None, field
        expected_type = float if field in FLOAT_FIELDS else int
        assert type(payload[field]) is expected_type, field


def test_scorecard_delegates_to_the_shared_serializer(monkeypatch):
    frame = pd.DataFrame([valid_row()], columns=FIELDS, dtype=object)
    calls = []
    patch_query(monkeypatch, lambda *a, **k: frame)
    original = api.to_records

    def capture(result):
        calls.append(result)
        return original(result)

    monkeypatch.setattr(api, "to_records", capture)
    response = get(101, MONTH)
    assert response.status_code == 200
    assert len(calls) == 1 and calls[0] is frame
    assert response.json() == original(frame)[0]


# ---------------------------------------------------------------------------
# OpenAPI contract and routing.
# ---------------------------------------------------------------------------


def types_in(schema):
    if "anyOf" in schema:
        return {kind for option in schema["anyOf"] for kind in types_in(option)}
    return {schema.get("type")}


def test_openapi_path_parameters_and_methods():
    paths = app.openapi()["paths"]
    assert set(paths[TEMPLATE]) == {"get"}
    parameters = {p["name"]: p for p in paths[TEMPLATE]["get"]["parameters"]}
    assert set(parameters) == {"dealer_id", "month"}
    assert parameters["dealer_id"]["in"] == "path"
    assert parameters["dealer_id"]["required"] is True
    assert parameters["dealer_id"]["schema"]["type"] == "integer"
    assert parameters["month"]["in"] == "query"
    assert parameters["month"]["required"] is True
    assert parameters["month"]["schema"]["type"] == "string"
    assert parameters["month"]["schema"]["pattern"] == db.MONTH_QUERY_PATTERN
    assert "default" not in parameters["month"]["schema"]


def test_openapi_response_is_one_object_schema():
    schema = app.openapi()
    response = schema["paths"][TEMPLATE]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert response == {"$ref": "#/components/schemas/DealerFunnelScorecard"}


def test_openapi_model_contract():
    model = app.openapi()["components"]["schemas"]["DealerFunnelScorecard"]
    assert model["type"] == "object"
    assert set(model["required"]) == set(FIELDS)
    assert list(model["properties"]) == FIELDS
    for field, prop in model["properties"].items():
        base = (
            {"integer"}
            if field in INTEGER_FIELDS
            else {"number"} if field in FLOAT_FIELDS else {"string"}
        )
        expected = base if field in NON_NULL else base | {"null"}
        assert types_in(prop) == expected, field
        assert "default" not in prop, field
        assert prop["description"].rstrip(".") == DESCRIPTIONS[field], field


def month_pattern_pairs():
    pairs = set()
    for template, item in app.openapi()["paths"].items():
        for operation in item.values():
            for parameter in operation.get("parameters", []):
                schema = parameter["schema"]
                patterns = [schema.get("pattern")] + [
                    option.get("pattern") for option in schema.get("anyOf", [])
                ]
                if db.MONTH_QUERY_PATTERN in patterns:
                    pairs.add((template, parameter["name"]))
    return pairs


def test_openapi_counts_22_required_16_nullable_19_paths_19_month_parameters():
    schema = app.openapi()
    model = schema["components"]["schemas"]["DealerFunnelScorecard"]
    nullable = [
        name for name, prop in model["properties"].items() if "null" in types_in(prop)
    ]
    assert len(model["properties"]) == 22
    assert len(model["required"]) == 22
    assert len(nullable) == 16
    assert len(NON_NULL) == 6
    assert len(schema["paths"]) == 20
    pairs = month_pattern_pairs()
    assert len(pairs) == 20
    assert (TEMPLATE, "month") in pairs


def test_month_parameter_registry_matches_the_openapi_schema():
    assert len(MONTH_PARAMETERS) == 20
    assert len(set(MONTH_PARAMETERS)) == 20
    assert (TEMPLATE, "month") in MONTH_PARAMETERS
    assert set(MONTH_PARAMETERS) == month_pattern_pairs()


def test_the_route_rejects_other_methods():
    assert client.post(path(), params={"month": MONTH}).status_code == 405
    assert client.delete(path(), params={"month": MONTH}).status_code == 405


@pytest.mark.parametrize(
    ("url", "params"),
    [
        ("/performance/funnel/opportunities", {"month": MONTH}),
        ("/performance/funnel/ranking", {"month": MONTH}),
        ("/performance/funnel/movement", {"month": MONTH}),
        ("/performance/funnel/trend", {}),
        ("/performance/funnel", {"month": MONTH}),
        ("/dealers/101/funnel", {}),
        ("/dealers/101", {}),
        ("/dealers/at-risk", {}),
    ],
)
def test_existing_routes_still_work(url, params):
    response = client.get(url, params=params)
    assert response.status_code == 200
    assert response.json()


def test_the_existing_history_route_does_not_swallow_the_scorecard_path():
    scorecard_response = get(FIRST_ID, MONTH)
    history_response = client.get(f"/dealers/{FIRST_ID}/funnel")
    assert scorecard_response.status_code == 200
    assert history_response.status_code == 200
    assert isinstance(scorecard_response.json(), dict)
    assert list(scorecard_response.json()) == FIELDS
    assert isinstance(history_response.json(), list)
