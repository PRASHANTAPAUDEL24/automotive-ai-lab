"""Day 37A pure dealer action engine: from funnel counts to an action plan.

Purpose:
    Turn one dealer-month of funnel counts (leads, test drives, units sold)
    and the same month's regional counts into an ordered list of managerial
    actions: data checks, stage conversion reviews and a month-over-month
    decline review, each with an exact single-step what-if where defined.

Contract:
    The module is pure and imports no database, web, pandas, clock,
    randomness or environment code. Every rate, stage assessment, diagnosis
    and scenario is computed from integer counts with exact Fraction
    arithmetic; no count-derived value is ever converted to or compared as a
    float. The one float is the caller-supplied lead_to_sale_change_pp: it
    is checked to be finite and then used only for its sign, where strictly
    below 0.0 fires the decline review (so -0.0 does not). Funnel ratios are
    same-month operational measures, not customer-cohort probabilities.
    Actions name areas for managerial investigation, not proven causes, and
    scenarios are single-step what-ifs for the month, not forecasts.

Rules:
    Counts are int or None (bool, float and Fraction are rejected with
    TypeError) and never negative (ValueError). Leads and test drives come
    from one record, so they are present or missing together. The prior-month
    lead-to-sale change is a finite float in percentage points or None, and is
    only accepted when the dealer's own lead-to-sale rate is defined.
    build_action_plan() performs all validation; the input dataclasses do
    not, so an invalid FunnelCounts can exist but never yields a plan. All
    outputs are frozen dataclasses with tuple sequences; the catalog is a
    read-only mapping.

How to run:
    python -m pytest tests/test_actions.py -q
"""

import enum
import math
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType

HUNDRED = 100


# Vocabulary ------------------------------------------------------------------


class ActionCode(enum.Enum):
    DATA_REPORTING_CHECK = "DATA_REPORTING_CHECK"
    LEAD_ACTIVITY_CHECK = "LEAD_ACTIVITY_CHECK"
    TEST_DRIVE_CONVERSION_REVIEW = "TEST_DRIVE_CONVERSION_REVIEW"
    SALE_CONVERSION_REVIEW = "SALE_CONVERSION_REVIEW"
    CONVERSION_DECLINE_REVIEW = "CONVERSION_DECLINE_REVIEW"


class ActionCategory(enum.Enum):
    DATA_QUALITY = "data_quality"
    BENCHMARK_GAP = "benchmark_gap"
    TREND = "trend"


class FunnelStage(enum.Enum):
    TEST_DRIVE = "test_drive"
    SALE = "sale"


class StageAssessment(enum.Enum):
    BELOW_BENCHMARK = "below_benchmark"
    AT_OR_ABOVE_BENCHMARK = "at_or_above_benchmark"
    NOT_ASSESSABLE = "not_assessable"


class ConversionStatus(enum.Enum):
    CONVERSION_UNDEFINED = "conversion_undefined"
    BENCHMARK_UNAVAILABLE = "benchmark_unavailable"
    BELOW_BENCHMARK = "below_benchmark"
    AT_OR_ABOVE_BENCHMARK = "at_or_above_benchmark"


class StageDiagnosis(enum.Enum):
    TEST_DRIVE = "test_drive"
    SALE = "sale"
    BOTH = "both"


class ReasonCode(enum.Enum):
    DEALER_LEADS_MISSING = "DEALER_LEADS_MISSING"
    DEALER_ZERO_LEADS = "DEALER_ZERO_LEADS"
    DEALER_SALES_MISSING = "DEALER_SALES_MISSING"
    DEALER_ZERO_TEST_DRIVES = "DEALER_ZERO_TEST_DRIVES"
    REGIONAL_BENCHMARK_UNAVAILABLE = "REGIONAL_BENCHMARK_UNAVAILABLE"


class ScenarioStatus(enum.Enum):
    ESTIMATED = "estimated"
    UNDEFINED = "undefined"
    NOT_APPLICABLE = "not_applicable"


# Catalog ---------------------------------------------------------------------


@dataclass(frozen=True)
class ActionDefinition:
    code: ActionCode
    category: ActionCategory
    stage: FunnelStage | None
    title: str
    investigation_prompt: str


_DEFINITIONS = (
    ActionDefinition(
        code=ActionCode.DATA_REPORTING_CHECK,
        category=ActionCategory.DATA_QUALITY,
        stage=None,
        title="Check monthly data reporting",
        investigation_prompt=(
            "Lead or sales records are missing for this month. Confirm reporting "
            "is complete before drawing conclusions about conversion."
        ),
    ),
    ActionDefinition(
        code=ActionCode.LEAD_ACTIVITY_CHECK,
        category=ActionCategory.DATA_QUALITY,
        stage=None,
        title="Check lead activity",
        investigation_prompt=(
            "No leads are recorded for this month. Confirm whether lead intake "
            "or lead recording needs attention."
        ),
    ),
    ActionDefinition(
        code=ActionCode.TEST_DRIVE_CONVERSION_REVIEW,
        category=ActionCategory.BENCHMARK_GAP,
        stage=FunnelStage.TEST_DRIVE,
        title="Review lead-to-test-drive conversion",
        investigation_prompt=(
            "The test-drive rate is below the regional rate. Areas to look into "
            "include lead follow-up and test-drive booking."
        ),
    ),
    ActionDefinition(
        code=ActionCode.SALE_CONVERSION_REVIEW,
        category=ActionCategory.BENCHMARK_GAP,
        stage=FunnelStage.SALE,
        title="Review test-drive-to-sale conversion",
        investigation_prompt=(
            "The drive-to-sale rate is below the regional rate. Areas to look "
            "into include post-drive follow-up and closing."
        ),
    ),
    ActionDefinition(
        code=ActionCode.CONVERSION_DECLINE_REVIEW,
        category=ActionCategory.TREND,
        stage=None,
        title="Review month-over-month conversion decline",
        investigation_prompt=(
            "Lead-to-sale conversion is lower than in the prior month. Look into "
            "what changed between the two months."
        ),
    ),
)

ACTION_CATALOG = MappingProxyType({item.code: item for item in _DEFINITIONS})


# Inputs ----------------------------------------------------------------------


@dataclass(frozen=True)
class FunnelCounts:
    """One month of funnel counts; None means the source record is missing."""

    leads: int | None
    test_drives: int | None
    units_sold: int | None


@dataclass(frozen=True)
class ActionInputs:
    dealer: FunnelCounts
    region: FunnelCounts
    lead_to_sale_change_pp: float | None = None


# Outputs ---------------------------------------------------------------------


@dataclass(frozen=True)
class FunnelRates:
    """Exact percentages (0-100 scale, may exceed 100); None when undefined."""

    dealer_test_drive_rate_pct: Fraction | None
    dealer_drive_to_sale_pct: Fraction | None
    dealer_lead_to_sale_pct: Fraction | None
    regional_test_drive_rate_pct: Fraction | None
    regional_drive_to_sale_pct: Fraction | None
    regional_lead_to_sale_pct: Fraction | None


@dataclass(frozen=True)
class StageResult:
    stage: FunnelStage
    assessment: StageAssessment
    reason: ReasonCode | None
    relative_rate: Fraction | None


@dataclass(frozen=True)
class ActionResult:
    """One recommended action in a plan (contract term: ActionResult)."""

    sequence: int
    code: ActionCode
    category: ActionCategory
    stage: FunnelStage | None
    title: str
    investigation_prompt: str
    missing_fields: tuple[str, ...]
    scenario_status: ScenarioStatus
    scenario_units: Fraction | None
    scenario_reason: ReasonCode | None


@dataclass(frozen=True)
class ActionPlan:
    conversion_status: ConversionStatus
    stage_diagnosis: StageDiagnosis | None
    rates: FunnelRates
    stages: tuple[StageResult, ...]
    actions: tuple[ActionResult, ...]


# Validation ------------------------------------------------------------------

_COUNT_FIELDS = ("leads", "test_drives", "units_sold")


def _validate_counts(counts, label):
    if not isinstance(counts, FunnelCounts):
        raise TypeError(f"{label} must be FunnelCounts")
    for name in _COUNT_FIELDS:
        number = getattr(counts, name)
        if number is not None and (type(number) is bool or not isinstance(number, int)):
            raise TypeError(f"{label}.{name} must be int or None")
    if (counts.leads is None) != (counts.test_drives is None):
        raise ValueError(f"{label} leads and test_drives must be present together")
    for name in _COUNT_FIELDS:
        number = getattr(counts, name)
        if number is not None and number < 0:
            raise ValueError(f"{label}.{name} must not be negative")


def _validate(inputs):
    if not isinstance(inputs, ActionInputs):
        raise TypeError("inputs must be ActionInputs")
    _validate_counts(inputs.dealer, "dealer")
    _validate_counts(inputs.region, "region")
    change = inputs.lead_to_sale_change_pp
    if change is None:
        return
    if not isinstance(change, float):
        raise TypeError("lead_to_sale_change_pp must be float or None")
    if not math.isfinite(change):
        raise ValueError("lead_to_sale_change_pp must be finite")
    dealer = inputs.dealer
    if not dealer.leads or dealer.units_sold is None:
        raise ValueError(
            "lead_to_sale_change_pp needs a defined dealer lead-to-sale rate"
        )


# Exact arithmetic ------------------------------------------------------------


def _pct(numerator, denominator):
    """Exact percentage, or None when either count is missing or the base is 0."""
    if numerator is None or not denominator:
        return None
    return Fraction(HUNDRED * numerator, denominator)


def _rates(dealer, region):
    return FunnelRates(
        dealer_test_drive_rate_pct=_pct(dealer.test_drives, dealer.leads),
        dealer_drive_to_sale_pct=_pct(dealer.units_sold, dealer.test_drives),
        dealer_lead_to_sale_pct=_pct(dealer.units_sold, dealer.leads),
        regional_test_drive_rate_pct=_pct(region.test_drives, region.leads),
        regional_drive_to_sale_pct=_pct(region.units_sold, region.test_drives),
        regional_lead_to_sale_pct=_pct(region.units_sold, region.leads),
    )


def _conversion_status(rates):
    dealer = rates.dealer_lead_to_sale_pct
    regional = rates.regional_lead_to_sale_pct
    if dealer is None:
        return ConversionStatus.CONVERSION_UNDEFINED
    if regional is None:
        return ConversionStatus.BENCHMARK_UNAVAILABLE
    if dealer < regional:
        return ConversionStatus.BELOW_BENCHMARK
    return ConversionStatus.AT_OR_ABOVE_BENCHMARK


def _compare(stage, dealer_rate, regional_rate):
    """Assess a stage whose dealer and regional rates are both defined."""
    if regional_rate == 0:
        return StageResult(stage, StageAssessment.AT_OR_ABOVE_BENCHMARK, None, None)
    relative = dealer_rate / regional_rate
    if relative < 1:
        assessment = StageAssessment.BELOW_BENCHMARK
    else:
        assessment = StageAssessment.AT_OR_ABOVE_BENCHMARK
    return StageResult(stage, assessment, None, relative)


def _not_assessable(stage, reason):
    return StageResult(stage, StageAssessment.NOT_ASSESSABLE, reason, None)


def _test_drive_stage(dealer, rates):
    stage = FunnelStage.TEST_DRIVE
    if dealer.leads is None:
        return _not_assessable(stage, ReasonCode.DEALER_LEADS_MISSING)
    if dealer.leads == 0:
        return _not_assessable(stage, ReasonCode.DEALER_ZERO_LEADS)
    if rates.regional_test_drive_rate_pct is None:
        return _not_assessable(stage, ReasonCode.REGIONAL_BENCHMARK_UNAVAILABLE)
    return _compare(
        stage, rates.dealer_test_drive_rate_pct, rates.regional_test_drive_rate_pct
    )


def _sale_stage(dealer, rates):
    stage = FunnelStage.SALE
    if dealer.test_drives is None:
        return _not_assessable(stage, ReasonCode.DEALER_LEADS_MISSING)
    if dealer.units_sold is None:
        return _not_assessable(stage, ReasonCode.DEALER_SALES_MISSING)
    if dealer.test_drives == 0:
        return _not_assessable(stage, ReasonCode.DEALER_ZERO_TEST_DRIVES)
    if rates.regional_drive_to_sale_pct is None:
        return _not_assessable(stage, ReasonCode.REGIONAL_BENCHMARK_UNAVAILABLE)
    return _compare(
        stage, rates.dealer_drive_to_sale_pct, rates.regional_drive_to_sale_pct
    )


def _diagnosis(test_drive, sale):
    test_drive_below = test_drive.assessment is StageAssessment.BELOW_BENCHMARK
    sale_below = sale.assessment is StageAssessment.BELOW_BENCHMARK
    if test_drive_below and sale_below:
        if test_drive.relative_rate < sale.relative_rate:
            return StageDiagnosis.TEST_DRIVE
        if sale.relative_rate < test_drive.relative_rate:
            return StageDiagnosis.SALE
        return StageDiagnosis.BOTH
    if test_drive_below:
        return StageDiagnosis.TEST_DRIVE
    if sale_below:
        return StageDiagnosis.SALE
    return None


# Scenarios -------------------------------------------------------------------


def _test_drive_scenario(dealer, region):
    """Units at the regional test-drive rate and the dealer's own close rate.

    Cross-multiplied form of leads * (RTD / RL) * (units / TD) - units:
    units * (leads * RTD - TD * RL) / (RL * TD).
    """
    if dealer.units_sold is None:
        return ScenarioStatus.UNDEFINED, None, ReasonCode.DEALER_SALES_MISSING
    if dealer.test_drives == 0:
        return ScenarioStatus.UNDEFINED, None, ReasonCode.DEALER_ZERO_TEST_DRIVES
    gap = dealer.leads * region.test_drives - dealer.test_drives * region.leads
    units = Fraction(dealer.units_sold * gap, region.leads * dealer.test_drives)
    return ScenarioStatus.ESTIMATED, units, None


def _sale_scenario(dealer, region):
    """Units at the dealer's own test drives and the regional close rate.

    Cross-multiplied form of TD * (RU / RTD) - units:
    (TD * RU - units * RTD) / RTD.
    """
    units = Fraction(
        dealer.test_drives * region.units_sold - dealer.units_sold * region.test_drives,
        region.test_drives,
    )
    return ScenarioStatus.ESTIMATED, units, None


_NOT_APPLICABLE = (ScenarioStatus.NOT_APPLICABLE, None, None)


# Assembly --------------------------------------------------------------------


def _missing_fields(dealer):
    return tuple(name for name in _COUNT_FIELDS if getattr(dealer, name) is None)


def _ordered_codes(inputs, test_drive, sale, diagnosis):
    dealer = inputs.dealer
    found = []
    if _missing_fields(dealer):
        found.append(ActionCode.DATA_REPORTING_CHECK)
    if dealer.leads == 0:
        found.append(ActionCode.LEAD_ACTIVITY_CHECK)
    reviews = []
    if test_drive.assessment is StageAssessment.BELOW_BENCHMARK:
        reviews.append(ActionCode.TEST_DRIVE_CONVERSION_REVIEW)
    if sale.assessment is StageAssessment.BELOW_BENCHMARK:
        reviews.append(ActionCode.SALE_CONVERSION_REVIEW)
    if diagnosis is StageDiagnosis.SALE:
        reviews.reverse()
    found.extend(reviews)
    change = inputs.lead_to_sale_change_pp
    if change is not None and change < 0:
        found.append(ActionCode.CONVERSION_DECLINE_REVIEW)
    return found


def _action_result(sequence, code, inputs):
    definition = ACTION_CATALOG[code]
    dealer, region = inputs.dealer, inputs.region
    missing = ()
    scenario = _NOT_APPLICABLE
    if code is ActionCode.DATA_REPORTING_CHECK:
        missing = _missing_fields(dealer)
    elif code is ActionCode.TEST_DRIVE_CONVERSION_REVIEW:
        scenario = _test_drive_scenario(dealer, region)
    elif code is ActionCode.SALE_CONVERSION_REVIEW:
        scenario = _sale_scenario(dealer, region)
    status, units, reason = scenario
    return ActionResult(
        sequence=sequence,
        code=code,
        category=definition.category,
        stage=definition.stage,
        title=definition.title,
        investigation_prompt=definition.investigation_prompt,
        missing_fields=missing,
        scenario_status=status,
        scenario_units=units,
        scenario_reason=reason,
    )


def build_action_plan(inputs):
    """Validate one dealer-month and return its ordered, frozen action plan."""
    _validate(inputs)
    dealer, region = inputs.dealer, inputs.region
    rates = _rates(dealer, region)
    test_drive = _test_drive_stage(dealer, rates)
    sale = _sale_stage(dealer, rates)
    diagnosis = _diagnosis(test_drive, sale)
    codes = _ordered_codes(inputs, test_drive, sale, diagnosis)
    return ActionPlan(
        conversion_status=_conversion_status(rates),
        stage_diagnosis=diagnosis,
        rates=rates,
        stages=(test_drive, sale),
        actions=tuple(
            _action_result(sequence, code, inputs)
            for sequence, code in enumerate(codes, start=1)
        ),
    )
