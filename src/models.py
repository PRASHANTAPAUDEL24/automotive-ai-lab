# Program: src/models.py
# Day 13: Pydantic response models
# Created on: 2026-11-03
# Author: Prashanta Paudel
# Purpose: Define validated API response schemas for dealer and regional analytics.

from typing import Literal

from pydantic import BaseModel, Field


class Dealer(BaseModel):
    """One dealer's scorecard for the reporting month."""

    dealer_id: int
    dealer_name: str
    region: str
    size_class: str
    units_sold: int

    target_units: int | None = Field(
        description="Monthly target units. Null when the dealer has no target row."
    )

    achievement_pct: float | None = Field(
        description="Sales achievement versus target. Null when the target is missing or zero."
    )

    available_units: int
    aged_units: int

    avg_days_available: float | None = Field(
        description="Average days in stock for available units. Null when no units are available."
    )

    aged_pct: float | None = Field(
        description="Percent of available units older than 90 days. Null when no units are available."
    )

    months_of_supply: float | None = Field(
        description="Available units divided by monthly sales. Null when inventory exists but sales are zero."
    )

    high_supply: bool
    inventory_risk: bool
    sales_risk: bool
    combined_risk: bool
    early_overstock_watch: bool


class RegionSummary(BaseModel):
    """Risk summary for one dealer region."""

    region: str = Field(description="Dealer region.")
    dealers: int = Field(description="Number of dealers in the region.")
    sales_risk_dealers: int = Field(
        description="Dealers with September achievement below 80%."
    )
    inventory_risk_dealers: int = Field(
        description="Dealers meeting the inventory-risk rule."
    )
    combined_risk_dealers: int = Field(
        description="Dealers with both sales risk and inventory risk."
    )
    early_overstock_watch_dealers: int = Field(
        description="Dealers on the early-overstock watch list."
    )


class RankedDealer(Dealer):
    """Dealer ranked by management urgency."""

    rank: int = Field(description="Global urgency rank; 1 is the most urgent dealer.")
    risk_tier: int = Field(
        description=(
            "Risk tier: 1 = combined risk, "
            "2 = early overstock watch, "
            "3 = sales risk only, "
            "4 = inventory risk only."
        )
    )


class MonthlyPerformance(BaseModel):
    """Sales and target performance for one dealer and month."""

    dealer_id: int
    dealer_name: str
    month: str
    units_sold: int
    target_units: int | None = Field(
        description="Monthly target units. Null when the dealer has no target row."
    )
    achievement_pct: float | None = Field(
        description="Sales achievement versus target. Null when the target is missing or zero."
    )


class DealerMonthlyFunnel(BaseModel):
    """Lead-funnel performance for one dealer and month."""

    dealer_id: int
    dealer_name: str
    month: str

    leads: int | None = Field(
        ...,
        description="Monthly leads. Null when the dealer has no lead row.",
    )
    test_drives: int | None = Field(
        ...,
        description="Monthly test drives. Null when the dealer has no lead row.",
    )
    units_sold: int | None = Field(
        ...,
        description="Monthly units sold. Null when the dealer has no sales rows.",
    )
    test_drive_rate_pct: float | None = Field(
        ...,
        description=(
            "Test drives as a percentage of leads. "
            "Null when leads are missing or zero."
        ),
    )
    drive_to_sale_pct: float | None = Field(
        ...,
        description=(
            "Units sold as a percentage of test drives. "
            "Null when sales are missing or test drives are missing or zero."
        ),
    )
    lead_to_sale_pct: float | None = Field(
        ...,
        description=(
            "Units sold as a percentage of leads. "
            "Null when sales are missing or leads are missing or zero."
        ),
    )


class ModelMonthlyPerformance(BaseModel):
    """Network sales performance for one vehicle model and month."""

    model: str
    segment: str
    msrp: int
    units_sold: int

    share_pct: float | None = Field(
        description=(
            "Share of network units sold for the requested month. "
            "Null when total network units are zero."
        )
    )

    avg_sale_price: float | None = Field(
        description=(
            "Unit-weighted average sale price using only rows with "
            "a non-null price. Null when priced units total zero."
        )
    )


class NetworkMonthlyFunnel(BaseModel):
    """Network-wide lead-funnel performance for one month."""

    month: str

    leads: int | None = Field(
        ...,
        description=("Network leads. Null when any dealer is missing its lead row."),
    )

    test_drives: int | None = Field(
        ...,
        description=(
            "Network test drives. Null when any dealer is missing its lead row."
        ),
    )

    units_sold: int | None = Field(
        ...,
        description=(
            "Network units sold. Null when any dealer is missing its sales rows."
        ),
    )

    test_drive_rate_pct: float | None = Field(
        ...,
        description=(
            "Network test drives as a percentage of leads. "
            "Null when lead data is incomplete or leads are zero."
        ),
    )

    drive_to_sale_pct: float | None = Field(
        ...,
        description=(
            "Network units sold as a percentage of test drives. "
            "Null when lead or sales data is incomplete or test drives are zero."
        ),
    )

    lead_to_sale_pct: float | None = Field(
        ...,
        description=(
            "Network units sold as a percentage of leads. "
            "Null when lead or sales data is incomplete or leads are zero."
        ),
    )


class RegionalFunnel(BaseModel):
    """Regional lead funnel metrics for one requested month."""

    region: str

    leads: int | None = Field(
        description="Total leads for the region. Null when regional lead data is incomplete."
    )
    test_drives: int | None = Field(
        description=(
            "Total test drives for the region. "
            "Null when regional lead data is incomplete."
        )
    )
    units_sold: int | None = Field(
        description=(
            "Total units sold for the region. "
            "Null when regional sales data is incomplete."
        )
    )
    test_drive_rate_pct: float | None = Field(
        description=(
            "Test drives as a percentage of leads using regional sums. "
            "Null when lead data is incomplete or regional leads are zero."
        )
    )
    drive_to_sale_pct: float | None = Field(
        description=(
            "Units sold as a percentage of test drives using regional sums. "
            "Null when lead or sales data is incomplete or regional test drives are zero."
        )
    )
    lead_to_sale_pct: float | None = Field(
        description=(
            "Units sold as a percentage of leads using regional sums. "
            "Null when lead or sales data is incomplete or regional leads are zero."
        )
    )


class RankedMonthlyPerformance(BaseModel):
    """One dealer's ranked performance for a required month."""

    dealer_id: int
    dealer_name: str
    month: str
    units_sold: int
    target_units: int = Field(description="Monthly target units for a rankable dealer.")
    achievement_pct: float = Field(
        description="Sales achievement versus target for a rankable dealer."
    )
    rank: int = Field(
        description="Monthly performance rank; 1 is the highest achievement."
    )


class RegionMonthlyPerformance(BaseModel):
    """Aggregated sales and target performance for one region and month."""

    region: str
    month: str
    dealer_count: int
    units_sold: int
    target_units: int | None = Field(
        description=(
            "Regional monthly target units. Null when any contributing "
            "dealer has no target."
        )
    )
    achievement_pct: float | None = Field(
        description=(
            "Regional sales achievement based on total units divided by "
            "total target. Null when a target is missing or the total target "
            "is zero."
        )
    )


class NetworkMonthlyPerformance(BaseModel):
    """Aggregated sales and target performance for the full dealer network."""

    month: str
    dealer_count: int
    units_sold: int
    target_units: int | None = Field(
        description=(
            "Network monthly target units. Null when any contributing "
            "dealer has no target."
        )
    )
    achievement_pct: float | None = Field(
        description=(
            "Network sales achievement based on total units divided by "
            "total target. Null when a target is missing or the total target "
            "is zero."
        )
    )


class RankedDealerFunnel(BaseModel):
    """One dealer's ranked lead-funnel performance for a month."""

    dealer_id: int
    dealer_name: str
    region: str
    month: str
    leads: int
    test_drives: int
    units_sold: int
    test_drive_rate_pct: float
    drive_to_sale_pct: float | None = Field(
        ...,
        description="Sales per 100 test drives. Null when test drives are zero.",
    )
    lead_to_sale_pct: float
    rank: int = Field(
        description="Monthly conversion rank; 1 is the highest conversion."
    )


class RankedDealerOpportunity(BaseModel):
    """One dealer's estimated conversion opportunity for a month."""

    dealer_id: int = Field(description="Unique dealer identifier.")
    dealer_name: str = Field(description="Dealer business name.")
    region: str = Field(description="Dealer sales region.")
    month: str = Field(description="Reporting month in YYYY-MM format.")
    leads: int = Field(description="Recorded monthly leads.")
    units_sold: int = Field(description="Actual monthly vehicle sales.")
    dealer_lead_to_sale_pct: float = Field(description="Dealer sales per 100 leads.")
    regional_lead_to_sale_pct: float = Field(
        description="Regional ratio-of-sums conversion rate, including the dealer."
    )
    conversion_gap_pp: float = Field(
        description="Regional minus dealer conversion rate, in percentage points."
    )
    estimated_opportunity_units: float = Field(
        description=(
            "Estimated additional units at the regional benchmark; "
            "not a sales forecast."
        )
    )
    rank: int = Field(
        description=(
            "Global opportunity rank; 1 represents the largest estimated opportunity."
        )
    )


class RankedDealerMovement(BaseModel):
    """One dealer's month-over-month lead-to-sale conversion movement."""

    dealer_id: int = Field(description="Unique dealer identifier.")
    dealer_name: str = Field(description="Dealer business name.")
    region: str = Field(description="Dealer sales region.")
    month: str = Field(description="Reporting month in YYYY-MM format.")
    prior_month: str = Field(
        description="Immediately preceding calendar month in YYYY-MM format."
    )
    leads: int = Field(description="Recorded leads in the reporting month.")
    prior_leads: int = Field(description="Recorded leads in the prior month.")
    units_sold: int = Field(
        description="Aggregated vehicle sales in the reporting month."
    )
    prior_units_sold: int = Field(
        description="Aggregated vehicle sales in the prior month."
    )
    conversion_pct: float = Field(description="Reporting-month sales per 100 leads.")
    prior_conversion_pct: float = Field(description="Prior-month sales per 100 leads.")
    conversion_change_pp: float = Field(
        description=(
            "Reporting-month minus prior-month conversion rate, in percentage "
            "points; negative values are deterioration."
        )
    )
    rank: int = Field(
        description="Global movement rank; 1 represents the largest deterioration."
    )


class DealerFunnelScorecard(BaseModel):
    """One dealer's funnel, ranking, benchmark, opportunity and movement for a month."""

    dealer_id: int = Field(
        ...,
        description="Unique dealer identifier.",
    )
    dealer_name: str = Field(
        ...,
        description="Dealer business name.",
    )
    region: str = Field(
        ...,
        description="Dealer sales region.",
    )
    month: str = Field(
        ...,
        description="Reporting month in YYYY-MM format.",
    )
    leads: int | None = Field(
        ...,
        description="Recorded leads in the reporting month. Null when the dealer has no lead row.",
    )
    test_drives: int | None = Field(
        ...,
        description="Recorded test drives in the reporting month. Null when the dealer has no lead row.",
    )
    units_sold: int | None = Field(
        ...,
        description="Aggregated vehicle sales in the reporting month. Null when the dealer has no sales rows.",
    )
    test_drive_rate_pct: float | None = Field(
        ...,
        description="Test drives as a percentage of leads. Null when leads are missing or zero.",
    )
    drive_to_sale_pct: float | None = Field(
        ...,
        description="Units sold as a percentage of test drives. Null when sales are missing or test drives are missing or zero.",
    )
    lead_to_sale_pct: float | None = Field(
        ...,
        description="Units sold as a percentage of leads. Null when sales are missing or leads are missing or zero.",
    )
    conversion_rank: int | None = Field(
        ...,
        description="Network rank by lead-to-sale conversion; 1 is the highest. Null when the dealer's conversion is undefined.",
    )
    ranked_dealers: int = Field(
        ...,
        description="Number of dealers with a defined lead-to-sale conversion in the reporting month.",
    )
    regional_lead_to_sale_pct: float | None = Field(
        ...,
        description="Regional units sold as a percentage of regional leads. Null when the regional benchmark is unavailable.",
    )
    lead_to_sale_gap_pp: float | None = Field(
        ...,
        description="Regional minus dealer lead-to-sale rate, in percentage points. Positive only for dealers below the benchmark; zero or negative otherwise. Null when either rate is unavailable.",
    )
    estimated_opportunity_units: float | None = Field(
        ...,
        description="Estimated units the dealer would add at the regional rate. Null unless the dealer is below its regional benchmark.",
    )
    opportunity_rank: int | None = Field(
        ...,
        description="Network rank by estimated opportunity units; 1 is the largest. Null unless the dealer is below its regional benchmark.",
    )
    opportunity_dealers: int = Field(
        ...,
        description="Number of dealers below their regional benchmark in the reporting month.",
    )
    prior_month: str | None = Field(
        ...,
        description="Immediately preceding calendar month in YYYY-MM format. Null when that month has no lead data.",
    )
    prior_lead_to_sale_pct: float | None = Field(
        ...,
        description="Prior-month units sold as a percentage of leads. Null when unavailable.",
    )
    lead_to_sale_change_pp: float | None = Field(
        ...,
        description="Reporting-month minus prior-month lead-to-sale rate, in percentage points; negative values are deterioration. Null when the dealer is not comparable in both months.",
    )
    movement_rank: int | None = Field(
        ...,
        description="Network movement rank; 1 represents the largest deterioration. Null when the dealer is not comparable.",
    )
    movement_dealers: int | None = Field(
        ...,
        description="Number of dealers comparable in both months. Null when the prior month has no lead data.",
    )


class StageAssessmentItem(BaseModel):
    """One funnel stage's assessment against its regional benchmark."""

    stage: Literal["test_drive", "sale"]
    dealer_rate_pct: float | None
    regional_rate_pct: float | None
    relative_rate: float | None
    assessment: Literal["below_benchmark", "at_or_above_benchmark", "not_assessable"]
    reason: (
        Literal[
            "DEALER_LEADS_MISSING",
            "DEALER_ZERO_LEADS",
            "DEALER_SALES_MISSING",
            "DEALER_ZERO_TEST_DRIVES",
            "REGIONAL_BENCHMARK_UNAVAILABLE",
        ]
        | None
    )


class DealerAction(BaseModel):
    """An investigation action with evidence and an optional single-stage scenario."""

    sequence: int = Field(..., ge=1)
    code: Literal[
        "DATA_REPORTING_CHECK",
        "LEAD_ACTIVITY_CHECK",
        "TEST_DRIVE_CONVERSION_REVIEW",
        "SALE_CONVERSION_REVIEW",
        "CONVERSION_DECLINE_REVIEW",
    ]
    category: Literal["data_quality", "benchmark_gap", "trend"]
    stage: Literal["test_drive", "sale"] | None
    title: str
    investigation_prompt: str
    dealer_value: float | None
    comparison_value: float | None
    comparison_basis: Literal["regional_rate", "prior_month_rate"] | None
    missing_fields: list[str]
    scenario_units: float | None
    scenario_status: Literal["estimated", "undefined", "not_applicable"]
    scenario_reason: Literal["DEALER_ZERO_TEST_DRIVES", "DEALER_SALES_MISSING"] | None


class DealerActionPlan(BaseModel):
    """A dealer-month's managerial investigations, not causal claims or forecasts."""

    dealer_id: int
    dealer_name: str
    region: str
    month: str
    conversion_status: Literal[
        "conversion_undefined",
        "benchmark_unavailable",
        "below_benchmark",
        "at_or_above_benchmark",
    ]
    lead_to_sale_pct: float | None
    regional_lead_to_sale_pct: float | None
    estimated_opportunity_units: float | None
    prior_lead_to_sale_pct: float | None
    lead_to_sale_change_pp: float | None
    stage_diagnosis: Literal["test_drive", "sale", "both"] | None
    stages: list[StageAssessmentItem] = Field(..., min_length=2, max_length=2)
    actions: list[DealerAction] = Field(..., max_length=5)
