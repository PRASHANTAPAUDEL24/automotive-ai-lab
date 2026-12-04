"""Pure recurrence-first prioritization of existing Day 37 action plans.

Calendar observations distinguish network availability from stage assessment.
Exact Fraction scenario and severity keys are retained through global ranking;
legacy opportunity and movement metadata are validated, not recomputed.
"""

import enum
import math
from dataclasses import dataclass
from fractions import Fraction

import actions

PERSISTENCE_WINDOW_MONTHS = 3
PERSISTENCE_REQUIRED_HITS = 3


class ObservationState(enum.Enum):
    BELOW_BENCHMARK = "below_benchmark"
    AT_OR_ABOVE_BENCHMARK = "at_or_above_benchmark"
    NOT_ASSESSABLE = "not_assessable"
    MONTH_MISSING = "month_missing"
    BEFORE_HISTORY = "before_history"


class HistoryStatus(enum.Enum):
    INSUFFICIENT_HISTORY = "insufficient_history"
    MONTH_MISSING = "month_missing"
    STAGE_NOT_ASSESSABLE = "stage_not_assessable"
    COMPLETE = "complete"


class InterventionTier(enum.IntEnum):
    DATA_QUALITY = 1
    PERSISTENT_BELOW_BENCHMARK = 2
    PERSISTENT_STAGE_SHORTFALL = 3
    BELOW_BENCHMARK_DECLINING = 4
    OTHER_ACTION_REQUIRED = 5


@dataclass(frozen=True)
class StagePersistence:
    history_status: HistoryStatus
    below_months: int
    assessed_months: int
    persistent: bool | None


@dataclass(frozen=True)
class InterventionInputs:
    dealer_id: int
    dealer_name: str
    region: str
    month: str
    current_plan: actions.ActionPlan
    test_drive_history: tuple[ObservationState, ...]
    sale_history: tuple[ObservationState, ...]
    estimated_opportunity_units: float | None
    opportunity_rank: int | None
    lead_to_sale_change_pp: float | None


@dataclass(frozen=True)
class DealerIntervention:
    dealer_id: int
    dealer_name: str
    region: str
    month: str
    tier: InterventionTier
    conversion_status: actions.ConversionStatus
    primary_action_code: actions.ActionCode
    intervention_action_code: actions.ActionCode
    stage_diagnosis: actions.StageDiagnosis | None
    test_drive_persistence: StagePersistence
    sale_persistence: StagePersistence
    persistent_stages: tuple[actions.FunnelStage, ...]
    max_persistent_scenario_units: Fraction | None
    worst_persistent_relative_rate: Fraction | None
    worst_current_relative_rate: Fraction | None
    estimated_opportunity_units: float | None
    opportunity_rank: int | None
    lead_to_sale_change_pp: float | None


@dataclass(frozen=True)
class RankedIntervention:
    intervention_rank: int
    intervention: DealerIntervention


_STAGE_ORDER = (actions.FunnelStage.TEST_DRIVE, actions.FunnelStage.SALE)
_STAGE_CODES = (
    actions.ActionCode.TEST_DRIVE_CONVERSION_REVIEW,
    actions.ActionCode.SALE_CONVERSION_REVIEW,
)
_QUALITY_CODES = (
    actions.ActionCode.DATA_REPORTING_CHECK,
    actions.ActionCode.LEAD_ACTIVITY_CHECK,
)
_DECLINE = actions.ActionCode.CONVERSION_DECLINE_REVIEW
_AVAILABLE = (
    ObservationState.BELOW_BENCHMARK,
    ObservationState.AT_OR_ABOVE_BENCHMARK,
    ObservationState.NOT_ASSESSABLE,
)
_VALID_SHAPES = frozenset(("AAA", "MAA", "AMA", "MMA", "BAA", "BBA"))
_SCENARIO_REASONS = (
    actions.ReasonCode.DEALER_SALES_MISSING,
    actions.ReasonCode.DEALER_ZERO_TEST_DRIVES,
)


def _require_type(value, expected, label, *, nullable=False):
    if value is None and nullable:
        return
    if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
        raise TypeError(f"{label} must be {expected.__name__}")


def _require_month(month):
    _require_type(month, str, "month")
    # Keep this pure boundary independent of the database and its regex.
    if (
        len(month) != 7
        or month[4] != "-"
        or not all("0" <= char <= "9" for char in month[:4] + month[5:])
        or not "01" <= month[5:] <= "12"
    ):
        raise ValueError("month must use ASCII YYYY-MM")


def _require_display(value, label):
    _require_type(value, float, label, nullable=True)
    if value is not None and not math.isfinite(value):
        raise ValueError(f"{label} must be finite")


def _require_rank(value, *, required=False):
    _require_type(value, int, "opportunity_rank", nullable=True)
    if value is None:
        if required:
            raise ValueError("opportunity_rank is required")
    elif value < 1:
        raise ValueError("opportunity_rank must be positive")


def _require_exact(value, label, *, relative=False, required=False):
    _require_type(value, Fraction, label, nullable=True)
    if value is None:
        if required:
            raise ValueError(f"{label} is required")
    elif value < 0 or (relative and value >= 1):
        raise ValueError(f"{label} outside its valid range")


def _calendar_shape(observations):
    return "".join(
        (
            "A"
            if item in _AVAILABLE
            else "M" if item is ObservationState.MONTH_MISSING else "B"
        )
        for item in observations
    )


def evaluate_stage_persistence(
    observations: tuple[ObservationState, ...],
) -> StagePersistence:
    """Validate a chronological window and evaluate three-valued persistence."""
    _require_type(observations, tuple, "observations")
    if len(observations) != PERSISTENCE_WINDOW_MONTHS:
        raise ValueError("observations must contain three positions")
    for observation in observations:
        _require_type(observation, ObservationState, "observation")
    if _calendar_shape(observations) not in _VALID_SHAPES:
        raise ValueError("impossible calendar chronology")

    below = observations.count(ObservationState.BELOW_BENCHMARK)
    above = observations.count(ObservationState.AT_OR_ABOVE_BENCHMARK)
    if above:
        persistent = False
    elif below == PERSISTENCE_REQUIRED_HITS:
        persistent = True
    else:
        persistent = None

    if ObservationState.BEFORE_HISTORY in observations:
        status = HistoryStatus.INSUFFICIENT_HISTORY
    elif ObservationState.MONTH_MISSING in observations:
        status = HistoryStatus.MONTH_MISSING
    elif ObservationState.NOT_ASSESSABLE in observations:
        status = HistoryStatus.STAGE_NOT_ASSESSABLE
    else:
        status = HistoryStatus.COMPLETE
    return StagePersistence(status, below, below + above, persistent)


def _validate_stage(stage):
    _require_type(stage, actions.StageResult, "stage result")
    _require_type(stage.stage, actions.FunnelStage, "stage")
    _require_type(stage.assessment, actions.StageAssessment, "assessment")
    _require_type(stage.reason, actions.ReasonCode, "assessment reason", nullable=True)
    _require_type(stage.relative_rate, Fraction, "relative rate", nullable=True)
    if stage.assessment is actions.StageAssessment.NOT_ASSESSABLE:
        if stage.reason is None or stage.relative_rate is not None:
            raise ValueError("unassessable stage requires reason and no relative rate")
    else:
        if stage.reason is not None:
            raise ValueError("assessed stage cannot have a reason")
        if stage.assessment is actions.StageAssessment.BELOW_BENCHMARK:
            _require_exact(
                stage.relative_rate, "below relative rate", relative=True, required=True
            )
        elif stage.relative_rate is not None and stage.relative_rate < 1:
            raise ValueError("at-or-above relative rate must be at least one")


def _validate_action(action, sequence):
    _require_type(action, actions.ActionResult, "action")
    _require_type(action.sequence, int, "action sequence")
    _require_type(action.code, actions.ActionCode, "action code")
    _require_type(action.category, actions.ActionCategory, "action category")
    _require_type(action.stage, actions.FunnelStage, "action stage", nullable=True)
    _require_type(action.scenario_status, actions.ScenarioStatus, "scenario status")
    _require_type(
        action.scenario_reason, actions.ReasonCode, "scenario reason", nullable=True
    )
    _require_exact(action.scenario_units, "scenario units")
    if action.sequence != sequence:
        raise ValueError("action sequence must be contiguous")
    definition = actions.ACTION_CATALOG[action.code]
    if (
        action.category is not definition.category
        or action.stage is not definition.stage
    ):
        raise ValueError("action category or stage differs from catalog")
    if action.stage is None:
        if (
            action.scenario_status is not actions.ScenarioStatus.NOT_APPLICABLE
            or action.scenario_units is not None
            or action.scenario_reason is not None
        ):
            raise ValueError("non-stage action cannot carry a scenario")
    elif action.scenario_status is actions.ScenarioStatus.ESTIMATED:
        if action.scenario_units is None or action.scenario_reason is not None:
            raise ValueError("estimated scenario requires units and no reason")
    elif action.scenario_status is actions.ScenarioStatus.UNDEFINED:
        if (
            action.scenario_units is not None
            or action.scenario_reason not in _SCENARIO_REASONS
        ):
            raise ValueError("undefined scenario requires a valid reason and no units")
    else:
        raise ValueError("stage review requires a scenario status")


def _validate_plan(plan):
    _require_type(plan, actions.ActionPlan, "current_plan")
    _require_type(plan.conversion_status, actions.ConversionStatus, "conversion status")
    _require_type(
        plan.stage_diagnosis, actions.StageDiagnosis, "stage diagnosis", nullable=True
    )
    _require_type(plan.rates, actions.FunnelRates, "rates")
    _require_type(plan.stages, tuple, "stages")
    _require_type(plan.actions, tuple, "actions")
    if len(plan.stages) != len(_STAGE_ORDER):
        raise ValueError("exactly two ordered stage results required")
    for stage in plan.stages:
        _validate_stage(stage)
    if tuple(stage.stage for stage in plan.stages) != _STAGE_ORDER:
        raise ValueError("stages must be in funnel order")
    for sequence, action in enumerate(plan.actions, 1):
        _validate_action(action, sequence)
    codes = tuple(action.code for action in plan.actions)
    if len(set(codes)) != len(codes):
        raise ValueError("duplicate action code")
    for stage, code in zip(plan.stages, _STAGE_CODES):
        is_below = stage.assessment is actions.StageAssessment.BELOW_BENCHMARK
        if is_below != (code in codes):
            raise ValueError("stage review membership contradicts assessment")
    return codes


def _validate_metadata(inputs, codes):
    units = inputs.estimated_opportunity_units
    rank = inputs.opportunity_rank
    change = inputs.lead_to_sale_change_pp
    _require_display(units, "estimated_opportunity_units")
    _require_rank(rank)
    _require_display(change, "lead_to_sale_change_pp")
    below = (
        inputs.current_plan.conversion_status
        is actions.ConversionStatus.BELOW_BENCHMARK
    )
    if (units is not None) != (rank is not None) or (units is not None) != below:
        raise ValueError("opportunity metadata contradicts conversion status")
    if units is not None and units <= 0:
        raise ValueError("opportunity units must be positive")
    if (_DECLINE in codes) != (change is not None and change < 0):
        raise ValueError("decline action contradicts movement")
    if change is not None:
        _require_exact(
            inputs.current_plan.rates.dealer_lead_to_sale_pct,
            "current dealer conversion rate",
            required=True,
        )


def build_intervention(inputs: InterventionInputs) -> DealerIntervention | None:
    """Validate an existing plan and select its first applicable priority tier."""
    _require_type(inputs, InterventionInputs, "inputs")
    _require_type(inputs.dealer_id, int, "dealer_id")
    _require_type(inputs.dealer_name, str, "dealer_name")
    _require_type(inputs.region, str, "region")
    _require_month(inputs.month)
    plan = inputs.current_plan
    codes = _validate_plan(plan)
    drive = evaluate_stage_persistence(inputs.test_drive_history)
    sale = evaluate_stage_persistence(inputs.sale_history)
    if _calendar_shape(inputs.test_drive_history) != _calendar_shape(
        inputs.sale_history
    ):
        raise ValueError("stage calendars disagree")
    for history, stage in zip(
        (inputs.test_drive_history, inputs.sale_history), plan.stages
    ):
        if history[-1].value != stage.assessment.value:
            raise ValueError("current history contradicts stage assessment")
    _validate_metadata(inputs, codes)
    if not codes:
        return None

    persistent = tuple(
        stage
        for stage, result in zip(_STAGE_ORDER, (drive, sale))
        if result.persistent is True
    )
    matching = tuple(action for action in plan.actions if action.stage in persistent)
    quality = tuple(code for code in codes if code in _QUALITY_CODES)
    below = plan.conversion_status is actions.ConversionStatus.BELOW_BENCHMARK
    if quality:
        tier, selected = InterventionTier.DATA_QUALITY, quality[0]
    elif persistent:
        # Stage membership and history agreement have already established that
        # every confirmed persistent stage has its corresponding action.
        tier = (
            InterventionTier.PERSISTENT_BELOW_BENCHMARK
            if below
            else InterventionTier.PERSISTENT_STAGE_SHORTFALL
        )
        selected = matching[0].code
    elif below and _DECLINE in codes:
        tier, selected = InterventionTier.BELOW_BENCHMARK_DECLINING, _DECLINE
    else:
        tier, selected = InterventionTier.OTHER_ACTION_REQUIRED, codes[0]

    return DealerIntervention(
        dealer_id=inputs.dealer_id,
        dealer_name=inputs.dealer_name,
        region=inputs.region,
        month=inputs.month,
        tier=tier,
        conversion_status=plan.conversion_status,
        primary_action_code=codes[0],
        intervention_action_code=selected,
        stage_diagnosis=plan.stage_diagnosis,
        test_drive_persistence=drive,
        sale_persistence=sale,
        persistent_stages=persistent,
        max_persistent_scenario_units=max(
            (
                action.scenario_units
                for action in matching
                if action.scenario_units is not None
            ),
            default=None,
        ),
        worst_persistent_relative_rate=min(
            (stage.relative_rate for stage in plan.stages if stage.stage in persistent),
            default=None,
        ),
        worst_current_relative_rate=min(
            (
                stage.relative_rate
                for stage in plan.stages
                if stage.assessment is actions.StageAssessment.BELOW_BENCHMARK
            ),
            default=None,
        ),
        estimated_opportunity_units=inputs.estimated_opportunity_units,
        opportunity_rank=inputs.opportunity_rank,
        lead_to_sale_change_pp=inputs.lead_to_sale_change_pp,
    )


def _ordering_key(row):
    tier = row.tier
    if tier is InterventionTier.DATA_QUALITY:
        if row.intervention_action_code not in _QUALITY_CODES:
            raise ValueError("tier 1 requires a data-quality action")
        return (
            tier.value,
            _QUALITY_CODES.index(row.intervention_action_code),
            row.dealer_id,
        )
    if tier in (
        InterventionTier.PERSISTENT_BELOW_BENCHMARK,
        InterventionTier.PERSISTENT_STAGE_SHORTFALL,
    ):
        scenario = row.max_persistent_scenario_units
        return (
            tier.value,
            scenario is None,
            -scenario if scenario is not None else Fraction(0),
            row.worst_persistent_relative_rate,
            row.dealer_id,
        )
    if tier is InterventionTier.BELOW_BENCHMARK_DECLINING:
        return (tier.value, row.opportunity_rank, row.dealer_id)
    severity = row.worst_current_relative_rate
    return (
        tier.value,
        severity is None,
        severity if severity is not None else Fraction(0),
        row.dealer_id,
    )


def rank_interventions(
    interventions: tuple[DealerIntervention, ...],
) -> tuple[RankedIntervention, ...]:
    """Validate ordering keys and assign deterministic global row numbers."""
    _require_type(interventions, tuple, "interventions")
    seen = set()
    month = None
    for row in interventions:
        _require_type(row, DealerIntervention, "intervention")
        _require_type(row.dealer_id, int, "dealer_id")
        _require_month(row.month)
        _require_type(row.tier, InterventionTier, "tier")
        _require_type(
            row.intervention_action_code, actions.ActionCode, "intervention action code"
        )
        _require_exact(row.max_persistent_scenario_units, "max persistent scenario")
        _require_exact(
            row.worst_persistent_relative_rate,
            "worst persistent relative rate",
            relative=True,
            required=row.tier
            in (
                InterventionTier.PERSISTENT_BELOW_BENCHMARK,
                InterventionTier.PERSISTENT_STAGE_SHORTFALL,
            ),
        )
        _require_exact(
            row.worst_current_relative_rate,
            "worst current relative rate",
            relative=True,
        )
        _require_rank(
            row.opportunity_rank,
            required=row.tier is InterventionTier.BELOW_BENCHMARK_DECLINING,
        )
        if row.dealer_id in seen:
            raise ValueError("duplicate dealer ID")
        if month is not None and row.month != month:
            raise ValueError("mixed reporting months")
        seen.add(row.dealer_id)
        month = row.month
    return tuple(
        RankedIntervention(index, row)
        for index, row in enumerate(sorted(interventions, key=_ordering_key), 1)
    )
