"""Canonical data models for normalized business-for-sale listings and scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SourceAttribution:
    """Provenance record for a listing from a specific upstream platform or broker."""

    source_id: str
    source_name: str
    source_listing_id: str
    url: str
    broker_site: str | None = None
    buyer_fee_model: str = "free_to_buyer"
    buyer_fee_pct_est: float = 0.0
    fetched_at: str | None = None


@dataclass
class PriceChange:
    """Documented asking-price change event."""

    from_price: float
    to_price: float
    pct_change: float
    changed_after: str | None = None
    changed_on_or_before: str | None = None
    confidence: str | None = None


@dataclass
class SBAMetrics:
    """Underwriting metrics modeled under standard SBA 7(a) acquisition financing."""

    loan_amount: float
    down_payment: float
    seller_note: float
    annual_debt_service: float
    monthly_debt_service: float
    dscr: float | None
    annual_cash_after_debt: float | None
    cash_on_cash_roi_pct: float | None
    sba_feasible: bool


@dataclass
class ScoreBreakdown:
    """Explainable 0-100 deal attractiveness score breakdown."""

    total_score: float
    tier: str  # strong_buy | promising | watchlist | pass | incomplete
    valuation_score: float  # max 25
    financeability_score: float  # max 25
    quality_score: float  # max 25
    momentum_score: float  # max 15
    transparency_bonus: float  # max 10
    risk_penalty: float  # negative adjustment
    benchmark_sector: str
    benchmark_multiple: float
    multiple_vs_benchmark_pct: float | None
    sba: SBAMetrics | None
    highlights: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)


@dataclass
class Listing:
    """Normalized business-for-sale listing across Main Street and digital marketplaces."""

    canonical_id: str
    title: str
    asset_class: str  # main_street | ecommerce | saas | amazon_fba | content_media | route | franchise_resale | cre_business
    sector: str
    sub_industry: str
    country: str = "US"
    state: str | None = None
    city: str | None = None
    is_remote: bool = False

    # Financials (USD annualized)
    asking_price: float | None = None
    gross_revenue: float | None = None
    cash_flow: float | None = None  # SDE or annual net profit
    cash_flow_type: str = "SDE"  # SDE | EBITDA | Net Profit
    profit_margin_pct: float | None = None
    asking_multiple: float | None = None
    revenue_multiple: float | None = None

    # Operational & verification metadata
    summary: str | None = None
    opportunities: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    reason_for_sale: str | None = None
    years_in_business: float | None = None
    hours_worked_per_week: float | None = None
    customer_type: str | None = None
    monetizations: list[str] = field(default_factory=list)
    niches: list[str] = field(default_factory=list)
    data_providers: list[str] = field(default_factory=list)
    verification_level: str = "broker_direct"  # payment_api_verified | curated_audited | broker_direct | self_reported
    lender_approved: bool | None = None
    seller_financing_hint: bool = False
    real_estate_hint: bool = False
    has_trademark: bool | None = None
    uses_pbn: bool | None = None
    profit_trend_pct: float | None = None
    revenue_trend_pct: float | None = None
    traffic_trend_pct: float | None = None

    # Market memory
    observed_age_days: int | None = None
    observed_age_label: str | None = None
    first_seen_at: str | None = None
    last_seen_at: str | None = None
    relist_signal: str | None = None
    price_change: PriceChange | None = None

    # Provenance & scoring
    primary_source: str = ""
    primary_url: str = ""
    sources: list[SourceAttribution] = field(default_factory=list)
    score: ScoreBreakdown | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
