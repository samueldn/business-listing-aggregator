"""Valuation benchmarking, SBA 7(a) DSCR modeling, and deal recommendation scoring."""

from __future__ import annotations

import re

from aggregator.benchmarks import resolve_benchmark
from aggregator.models import Listing, SBAMetrics, ScoreBreakdown

# Standard SBA 7(a) acquisition underwriting defaults (2026 market baseline)
DEFAULT_DOWN_PAYMENT_PCT = 0.10
DEFAULT_SELLER_NOTE_PCT = 0.10
DEFAULT_SBA_RATE = 0.1025  # Prime + 2.75% illustrative baseline
DEFAULT_SELLER_RATE = 0.07
DEFAULT_TERM_YEARS = 10

MOAT_PATTERNS: list[tuple[re.Pattern[str], str, float]] = [
    (re.compile(r"\b(recurring|subscription|contracted|repeat client|repeat customer|retainer)\b", re.I), "Recurring / repeat revenue", 3.0),
    (re.compile(r"\b(semi[- ]?absentee|absentee|manager[- ]?run|management in place|team in place)\b", re.I), "Manager / semi-absentee operation", 2.5),
    (re.compile(r"\b(retiring|retirement)\b", re.I), "Owner retiring (clean exit catalyst)", 2.0),
    (re.compile(r"\b(b2b|commercial clients?|essential service)\b", re.I), "B2B / essential services", 2.0),
]

SPAM_PATTERNS = re.compile(
    r"\b(no experience needed|build a rewarding .* franchise|hot category|new franchise territory|start your own franchise)\b",
    re.I,
)


def _annual_payment(principal: float, annual_rate: float, years: int) -> float:
    """Standard fixed-rate monthly amortizing loan annualized payment."""
    if principal <= 0 or years <= 0:
        return 0.0
    n = years * 12
    r = annual_rate / 12.0
    if r == 0:
        return (principal / n) * 12.0
    monthly = principal * (r * (1 + r) ** n) / ((1 + r) ** n - 1)
    return monthly * 12.0


def calculate_sba_metrics(
    asking_price: float | None,
    cash_flow: float | None,
    down_payment_pct: float = DEFAULT_DOWN_PAYMENT_PCT,
    seller_note_pct: float = DEFAULT_SELLER_NOTE_PCT,
    sba_rate: float = DEFAULT_SBA_RATE,
    seller_rate: float = DEFAULT_SELLER_RATE,
    term_years: int = DEFAULT_TERM_YEARS,
    owner_replacement_salary: float = 0.0,
) -> SBAMetrics | None:
    """Compute SBA 7(a) acquisition debt service, DSCR, and Cash-on-Cash ROI."""
    if not asking_price or asking_price <= 0:
        return None

    down_payment = asking_price * down_payment_pct
    seller_note = asking_price * seller_note_pct
    loan_amount = max(0.0, asking_price - down_payment - seller_note)

    sba_annual = _annual_payment(loan_amount, sba_rate, term_years)
    seller_annual = _annual_payment(seller_note, seller_rate, term_years)
    annual_debt_service = sba_annual + seller_annual
    monthly_debt_service = annual_debt_service / 12.0

    dscr: float | None = None
    cash_after_debt: float | None = None
    coc_roi: float | None = None
    sba_feasible = False

    if cash_flow is not None and cash_flow > 0 and annual_debt_service > 0:
        available_cf = max(0.0, cash_flow - owner_replacement_salary)
        dscr = round(available_cf / annual_debt_service, 2)
        cash_after_debt = round(available_cf - annual_debt_service, 0)
        if down_payment > 0:
            coc_roi = round((cash_after_debt / down_payment) * 100.0, 1)
        # SBA 7(a) caps at $5M loan size and lenders typically require DSCR >= 1.25x
        sba_feasible = dscr >= 1.25 and loan_amount <= 5_000_000

    return SBAMetrics(
        loan_amount=round(loan_amount, 0),
        down_payment=round(down_payment, 0),
        seller_note=round(seller_note, 0),
        annual_debt_service=round(annual_debt_service, 0),
        monthly_debt_service=round(monthly_debt_service, 0),
        dscr=dscr,
        annual_cash_after_debt=cash_after_debt,
        cash_on_cash_roi_pct=coc_roi,
        sba_feasible=sba_feasible,
    )


def _size_adjusted_benchmark(base_multiple: float, asking_price: float | None) -> float:
    """Adjust industry median earnings multiple for deal-size tier (IBBA/BizBuySell pattern)."""
    if not asking_price:
        return base_multiple
    if asking_price < 350_000:
        return round(base_multiple * 0.88, 2)
    if asking_price < 1_000_000:
        return round(base_multiple, 2)
    if asking_price < 3_000_000:
        return round(base_multiple * 1.12, 2)
    return round(base_multiple * 1.25, 2)


def score_listing(listing: Listing) -> ScoreBreakdown:
    """Compute a transparent 0-100 Deal Attractiveness Score for a normalized listing."""
    bench = resolve_benchmark(raw_type=None, title=listing.title, monetizations=listing.monetizations)
    # Prefer already-resolved sector/sub_industry benchmark if present
    from aggregator.benchmarks import SUB_INDUSTRY_BENCHMARKS

    for candidate in SUB_INDUSTRY_BENCHMARKS.values():
        if candidate.sub_industry == listing.sub_industry:
            bench = candidate
            break

    adj_multiple = _size_adjusted_benchmark(bench.earnings_multiple, listing.asking_price)
    sba = calculate_sba_metrics(listing.asking_price, listing.cash_flow)

    highlights: list[str] = []
    red_flags: list[str] = []

    # 1. Valuation vs. Peer Benchmark (0 - 25 pts)
    valuation_score = 0.0
    mult_vs_bench_pct: float | None = None
    mult = listing.asking_multiple
    if mult is None and listing.asking_price and listing.cash_flow and listing.cash_flow > 0:
        mult = round(listing.asking_price / listing.cash_flow, 2)
        listing.asking_multiple = mult

    if mult is not None and adj_multiple > 0:
        mult_vs_bench_pct = round(((mult - adj_multiple) / adj_multiple) * 100.0, 1)
        if mult < 0.75:
            # Suspiciously cheap multiple often signals expiring lease, distress, or bad parse
            valuation_score = 10.0
            red_flags.append(f"Unusually low multiple ({mult:.2f}x) — verify liabilities & lease")
        elif mult_vs_bench_pct <= -25.0:
            valuation_score = 25.0
            highlights.append(f"{abs(mult_vs_bench_pct):.0f}% below peer multiple ({mult:.2f}x vs {adj_multiple:.2f}x)")
        elif mult_vs_bench_pct <= -10.0:
            valuation_score = 21.0
            highlights.append(f"{abs(mult_vs_bench_pct):.0f}% below peer multiple ({mult:.2f}x vs {adj_multiple:.2f}x)")
        elif mult_vs_bench_pct <= 5.0:
            valuation_score = 16.0
        elif mult_vs_bench_pct <= 20.0:
            valuation_score = 10.0
        elif mult_vs_bench_pct <= 40.0:
            valuation_score = 5.0
            red_flags.append(f"Priced {mult_vs_bench_pct:.0f}% above peer multiple ({mult:.2f}x vs {adj_multiple:.2f}x)")
        else:
            valuation_score = 1.0
            red_flags.append(f"Rich valuation: {mult:.2f}x vs {adj_multiple:.2f}x peer avg")
    elif listing.revenue_multiple is not None and bench.revenue_multiple > 0:
        rev_diff_pct = ((listing.revenue_multiple - bench.revenue_multiple) / bench.revenue_multiple) * 100.0
        if rev_diff_pct <= -15.0:
            valuation_score = 14.0
            highlights.append(f"Attractive revenue multiple ({listing.revenue_multiple:.2f}x vs {bench.revenue_multiple:.2f}x)")
        elif rev_diff_pct <= 10.0:
            valuation_score = 9.0
        else:
            valuation_score = 4.0

    # 2. SBA 7(a) Financeability & DSCR (0 - 25 pts)
    financeability_score = 0.0
    if sba and sba.dscr is not None:
        if sba.dscr >= 2.0:
            financeability_score = 22.0
            highlights.append(f"Strong SBA DSCR {sba.dscr:.2f}x")
        elif sba.dscr >= 1.6:
            financeability_score = 19.0
            highlights.append(f"Healthy SBA DSCR {sba.dscr:.2f}x")
        elif sba.dscr >= 1.35:
            financeability_score = 15.0
            highlights.append(f"SBA-bankable DSCR {sba.dscr:.2f}x")
        elif sba.dscr >= 1.25:
            financeability_score = 11.0
        elif sba.dscr >= 1.0:
            financeability_score = 6.0
            red_flags.append(f"Tight debt coverage (DSCR {sba.dscr:.2f}x < 1.25x SBA floor)")
        else:
            financeability_score = 1.0
            red_flags.append(f"Cash flow does not cover standard SBA debt (DSCR {sba.dscr:.2f}x)")

    if listing.lender_approved:
        financeability_score = min(25.0, financeability_score + 4.0)
        highlights.append("SBA / private lender pre-approved")
    if listing.seller_financing_hint:
        financeability_score = min(25.0, financeability_score + 3.0)
        highlights.append("Seller financing indicated")

    # 3. Business Quality & Durability (0 - 25 pts)
    quality_score = 0.0
    # Verification tier
    if listing.verification_level == "payment_api_verified":
        quality_score += 7.0
        highlights.append("Payment-provider verified revenue")
    elif listing.verification_level == "curated_audited":
        quality_score += 6.0
        highlights.append("Vetted & audited financials")
    elif listing.verification_level == "broker_direct":
        quality_score += 3.0

    # Operating history
    if listing.years_in_business is not None:
        if listing.years_in_business >= 7:
            quality_score += 5.0
            highlights.append(f"{listing.years_in_business:.0f}+ yr operating history")
        elif listing.years_in_business >= 3:
            quality_score += 3.5
        elif listing.years_in_business >= 1.5:
            quality_score += 1.5
        else:
            red_flags.append("Short operating history (<1.5 yrs)")

    # Profit margin health
    if listing.profit_margin_pct is not None:
        if listing.profit_margin_pct >= 35:
            quality_score += 4.5
            highlights.append(f"High profit margin ({listing.profit_margin_pct:.0f}%)")
        elif listing.profit_margin_pct >= 20:
            quality_score += 3.0
        elif listing.profit_margin_pct >= 10:
            quality_score += 1.5
        elif listing.profit_margin_pct < 8:
            red_flags.append(f"Thin operating margin ({listing.profit_margin_pct:.1f}%)")

    # Growth trends (Empire Flippers / TrustMRR)
    if listing.profit_trend_pct is not None:
        if listing.profit_trend_pct >= 15:
            quality_score += 4.0
            highlights.append(f"Profit growing +{listing.profit_trend_pct:.0f}%")
        elif listing.profit_trend_pct >= 0:
            quality_score += 2.0
        elif listing.profit_trend_pct <= -20:
            red_flags.append(f"Declining profit trend ({listing.profit_trend_pct:.0f}%)")

    # Operational leverage / moats
    if listing.hours_worked_per_week is not None and listing.hours_worked_per_week <= 15:
        quality_score += 3.0
        highlights.append(f"Low owner workload ({listing.hours_worked_per_week:.0f} hrs/wk)")
    if listing.has_trademark:
        quality_score += 1.5
    if listing.real_estate_hint:
        quality_score += 2.5
        highlights.append("Real estate / property included")

    text_blob = f"{listing.title} {listing.summary or ''}"
    for pattern, label, pts in MOAT_PATTERNS:
        if pattern.search(text_blob):
            quality_score += pts
            if label not in highlights:
                highlights.append(label)

    quality_score = min(25.0, round(quality_score, 1))

    # 4. Market Momentum & Negotiation Leverage (0 - 15 pts)
    momentum_score = 4.0  # neutral baseline
    if listing.price_change and listing.price_change.pct_change < 0:
        drop = abs(listing.price_change.pct_change)
        if drop >= 20:
            momentum_score += 10.0
        elif drop >= 10:
            momentum_score += 7.5
        else:
            momentum_score += 4.5
        highlights.insert(0, f"Price cut {listing.price_change.pct_change:.1f}%")

    if listing.observed_age_days is not None:
        if listing.observed_age_days <= 14:
            momentum_score += 3.5
            highlights.append("Fresh listing (<14 days)")
        elif listing.observed_age_days >= 120 and not listing.price_change:
            momentum_score += 2.0  # negotiation leverage on aged inventory

    momentum_score = min(15.0, round(momentum_score, 1))

    # 5. Financial Transparency (0 - 10 pts)
    transparency_bonus = 0.0
    if listing.asking_price and listing.asking_price > 0:
        transparency_bonus += 2.5
    if listing.cash_flow and listing.cash_flow > 0:
        transparency_bonus += 3.5
    if listing.gross_revenue and listing.gross_revenue > 0:
        transparency_bonus += 2.0
    if listing.summary or listing.data_providers:
        transparency_bonus += 2.0
    transparency_bonus = min(10.0, round(transparency_bonus, 1))

    # 6. Risk / Red-Flag Penalties
    risk_penalty = 0.0
    if not listing.cash_flow:
        risk_penalty -= 12.0
        red_flags.append("Cash flow / SDE not disclosed")
    if not listing.asking_price or listing.asking_price < 10_000:
        risk_penalty -= 15.0
        red_flags.append("Missing or placeholder asking price")
    if listing.uses_pbn:
        risk_penalty -= 8.0
        red_flags.append("Uses Private Blog Network (SEO penalty risk)")
    if listing.relist_signal and listing.relist_signal not in ("no_relist_evidence", "none"):
        risk_penalty -= 4.0
        red_flags.append("Possible relist under new listing ID")
    if SPAM_PATTERNS.search(text_blob):
        risk_penalty -= 20.0
        red_flags.append("Possible franchise lead-gen / new territory ad")
    if listing.asking_multiple and listing.asking_multiple > 5.5:
        risk_penalty -= 6.0

    raw_total = (
        valuation_score
        + financeability_score
        + quality_score
        + momentum_score
        + transparency_bonus
        + risk_penalty
    )
    total_score = round(max(0.0, min(100.0, raw_total)), 1)

    if not listing.cash_flow or not listing.asking_price:
        tier = "incomplete"
    elif total_score >= 78.0:
        tier = "strong_buy"
    elif total_score >= 64.0:
        tier = "promising"
    elif total_score >= 48.0:
        tier = "watchlist"
    else:
        tier = "pass"

    return ScoreBreakdown(
        total_score=total_score,
        tier=tier,
        valuation_score=round(valuation_score, 1),
        financeability_score=round(financeability_score, 1),
        quality_score=round(quality_score, 1),
        momentum_score=round(momentum_score, 1),
        transparency_bonus=round(transparency_bonus, 1),
        risk_penalty=round(risk_penalty, 1),
        benchmark_sector=bench.sector,
        benchmark_multiple=adj_multiple,
        multiple_vs_benchmark_pct=mult_vs_bench_pct,
        sba=sba,
        highlights=highlights[:8],
        red_flags=red_flags[:5],
    )
