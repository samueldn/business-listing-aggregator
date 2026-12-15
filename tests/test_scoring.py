"""Unit tests for SBA 7(a) DSCR underwriting and deal scoring."""

from aggregator.models import Listing, PriceChange, SourceAttribution
from aggregator.scoring import calculate_sba_metrics, score_listing


def _make_listing(**overrides) -> Listing:
    defaults = dict(
        canonical_id="test-1",
        title="Established HVAC Service Company — Recurring Maintenance Contracts",
        asset_class="main_street",
        sector="Building & Construction",
        sub_industry="HVAC Businesses",
        country="US",
        state="TX",
        asking_price=600_000.0,
        gross_revenue=1_200_000.0,
        cash_flow=280_000.0,
        profit_margin_pct=23.3,
        asking_multiple=2.14,
        years_in_business=12.0,
        verification_level="curated_audited",
        lender_approved=True,
        seller_financing_hint=True,
        observed_age_days=5,
        primary_source="dealledger",
        primary_url="https://example.com/deal/1",
        sources=[
            SourceAttribution(
                source_id="dealledger",
                source_name="Broker Direct",
                source_listing_id="1",
                url="https://example.com/deal/1",
            )
        ],
    )
    defaults.update(overrides)
    return Listing(**defaults)


def test_sba_metrics_healthy_deal():
    sba = calculate_sba_metrics(asking_price=600_000, cash_flow=280_000)
    assert sba is not None
    assert sba.down_payment == 60_000
    assert sba.seller_note == 60_000
    assert sba.loan_amount == 480_000
    assert sba.dscr is not None and sba.dscr > 2.5
    assert sba.sba_feasible is True
    assert sba.cash_on_cash_roi_pct is not None and sba.cash_on_cash_roi_pct > 150


def test_sba_metrics_overpriced_deal_not_feasible():
    sba = calculate_sba_metrics(asking_price=1_000_000, cash_flow=120_000)
    assert sba is not None
    assert sba.dscr is not None and sba.dscr < 1.0
    assert sba.sba_feasible is False


def test_strong_buy_scores_high():
    listing = _make_listing(
        price_change=PriceChange(from_price=720_000, to_price=600_000, pct_change=-16.7)
    )
    score = score_listing(listing)
    assert score.total_score >= 78.0
    assert score.tier == "strong_buy"
    assert any("below peer multiple" in h for h in score.highlights)
    assert any("Price cut" in h for h in score.highlights)


def test_missing_cash_flow_marked_incomplete():
    listing = _make_listing(cash_flow=None, asking_multiple=None)
    score = score_listing(listing)
    assert score.tier == "incomplete"
    assert any("not disclosed" in f for f in score.red_flags)


def test_pbn_and_franchise_spam_penalized():
    listing = _make_listing(
        title="Build a rewarding HVAC franchise — No experience needed!",
        uses_pbn=True,
        asking_multiple=6.2,
    )
    score = score_listing(listing)
    assert score.risk_penalty <= -25.0
    assert any("PBN" in f or "Private Blog Network" in f for f in score.red_flags)
    assert any("franchise lead-gen" in f for f in score.red_flags)
