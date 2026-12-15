"""Empire Flippers public Marketplace API connector (curated online businesses)."""

from __future__ import annotations

import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from aggregator.benchmarks import resolve_benchmark
from aggregator.connectors.base import BaseConnector, fetch_json
from aggregator.models import Listing, SourceAttribution

API_URL = "https://api.empireflippers.com/api/v1/listings/list"


def _infer_digital_asset_class(monetizations: list[str]) -> str:
    joined = " ".join(m.lower() for m in monetizations)
    if "saas" in joined or "software" in joined:
        return "saas"
    if "amazon fba" in joined or "amazon kdp" in joined or "amazon merch" in joined:
        return "amazon_fba"
    if "ecommerce" in joined or "e-commerce" in joined or "dropship" in joined:
        return "ecommerce"
    if any(k in joined for k in ("display", "affiliate", "amazon associates", "content", "youtube", "info product", "subscription", "newsletter")):
        return "content_media"
    if "app" in joined:
        return "saas"
    return "ecommerce"


def _years_since(iso_date: str | None) -> float | None:
    if not iso_date:
        return None
    try:
        dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        years = (datetime.now(timezone.utc) - dt).days / 365.25
        return round(max(0.0, years), 1)
    except ValueError:
        return None


class EmpireFlippersConnector(BaseConnector):
    """Fetches all active 'For Sale' listings from Empire Flippers' public REST API."""

    source_id = "empire_flippers"
    source_name = "Empire Flippers"

    def __init__(self, max_pages: int = 5) -> None:
        self.max_pages = max_pages

    def fetch(self) -> tuple[list[Listing], dict[str, Any]]:
        fetched_at = datetime.now(timezone.utc).isoformat()
        listings: list[Listing] = []
        total_upstream = 0

        for page in range(1, self.max_pages + 1):
            qs = urllib.parse.urlencode(
                {
                    "page": page,
                    "limit": 100,
                    "listing_status": "For Sale",
                }
            )
            payload = fetch_json(f"{API_URL}?{qs}")
            data = payload.get("data") or {}
            total_upstream = int(data.get("count") or total_upstream)
            pages = int(data.get("pages") or 1)
            rows = data.get("listings") or []

            for row in rows:
                num = row.get("listing_number")
                title = (row.get("public_title") or "").strip()
                if not num or not title or row.get("unpriced"):
                    continue

                asking_price = float(row["listing_price"]) if row.get("listing_price") else None
                annual_profit = float(row["average_annual_net_profit"]) if row.get("average_annual_net_profit") else None
                annual_rev = float(row["average_annual_gross_revenue"]) if row.get("average_annual_gross_revenue") else None

                monetizations = [
                    m["monetization"]
                    for m in (row.get("monetizations") or [])
                    if isinstance(m, dict) and m.get("monetization")
                ]
                niches = [
                    n["niche"]
                    for n in (row.get("niches") or [])
                    if isinstance(n, dict) and n.get("niche")
                ]

                bench = resolve_benchmark(title=title, monetizations=monetizations)
                asset_class = _infer_digital_asset_class(monetizations)

                multiple = None
                if row.get("annual_listing_multiple"):
                    try:
                        multiple = round(float(row["annual_listing_multiple"]), 2)
                    except (TypeError, ValueError):
                        pass
                if multiple is None and asking_price and annual_profit and annual_profit > 0:
                    multiple = round(asking_price / annual_profit, 2)

                rev_multiple = (
                    round(asking_price / annual_rev, 2) if (asking_price and annual_rev and annual_rev > 0) else None
                )
                margin = (
                    float(row["profit_margin"])
                    if row.get("profit_margin") is not None
                    else (round((annual_profit / annual_rev) * 100, 1) if (annual_profit and annual_rev and annual_rev > 0) else None)
                )

                url = f"https://empireflippers.com/listing/{num}/"
                days_on_market = (
                    int(row["days_on_marketplace"]) if row.get("days_on_marketplace") is not None else None
                )

                listings.append(
                    Listing(
                        canonical_id=f"ef-{num}",
                        title=title,
                        asset_class=asset_class,
                        sector=bench.sector,
                        sub_industry=bench.sub_industry,
                        country=row.get("country") or "US",
                        state=None,
                        city=None,
                        is_remote=True,
                        asking_price=asking_price,
                        gross_revenue=annual_rev,
                        cash_flow=annual_profit,
                        cash_flow_type=row.get("listing_multiple_type") or "Net Profit",
                        profit_margin_pct=margin,
                        asking_multiple=multiple,
                        revenue_multiple=rev_multiple,
                        summary=(row.get("summary") or "").strip()[:1600] or None,
                        opportunities=list(row.get("opportunities") or [])[:6],
                        risks=list(row.get("risks") or [])[:6],
                        reason_for_sale=row.get("reason_for_sale"),
                        years_in_business=_years_since(row.get("first_made_money_at")),
                        hours_worked_per_week=(
                            float(row["hours_worked_per_week"])
                            if row.get("hours_worked_per_week") is not None
                            else None
                        ),
                        customer_type=row.get("customer_type"),
                        monetizations=monetizations,
                        niches=niches,
                        data_providers=list(row.get("data_providers") or []),
                        verification_level="curated_audited",
                        lender_approved=bool(row.get("private_lender_approved")),
                        has_trademark=row.get("has_trademark"),
                        uses_pbn=row.get("uses_pbn"),
                        profit_trend_pct=(
                            float(row["net_profit_trend_percent"])
                            if row.get("net_profit_trend_percent") is not None
                            else None
                        ),
                        revenue_trend_pct=(
                            float(row["gross_revenue_trend_percent"])
                            if row.get("gross_revenue_trend_percent") is not None
                            else None
                        ),
                        traffic_trend_pct=(
                            float(row["unique_users_trend_percent"])
                            if row.get("unique_users_trend_percent") is not None
                            else None
                        ),
                        observed_age_days=days_on_market,
                        observed_age_label=(f"{days_on_market} days on Empire Flippers" if days_on_market is not None else None),
                        first_seen_at=row.get("first_listed_at"),
                        last_seen_at=(row.get("updated_at") or fetched_at)[:10],
                        primary_source=self.source_id,
                        primary_url=url,
                        sources=[
                            SourceAttribution(
                                source_id=self.source_id,
                                source_name=self.source_name,
                                source_listing_id=str(num),
                                url=url,
                                broker_site="empireflippers.com",
                                buyer_fee_model="free_to_buyer",
                                buyer_fee_pct_est=0.0,
                                fetched_at=fetched_at,
                            )
                        ],
                    )
                )

            if page >= pages or not rows:
                break
            # Respect Empire Flippers' 1 req/sec rate limit
            time.sleep(1.1)

        telemetry = {
            "source_id": self.source_id,
            "source_name": self.source_name,
            "status": "live",
            "fetched_count": len(listings),
            "total_matching_upstream": total_upstream,
            "authenticated": False,
        }
        return listings, telemetry
