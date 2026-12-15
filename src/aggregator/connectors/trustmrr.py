"""TrustMRR verified startup marketplace API connector (optional API key)."""

from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from aggregator.benchmarks import resolve_benchmark
from aggregator.connectors.base import BaseConnector, fetch_json
from aggregator.models import Listing, SourceAttribution

API_URL = "https://trustmrr.com/api/v1/startups"


class TrustMRRConnector(BaseConnector):
    """Fetches payment-verified startups listed for sale on TrustMRR.

    Automatically skipped if TRUSTMRR_API_KEY is not configured.
    """

    source_id = "trustmrr"
    source_name = "TrustMRR (Verified SaaS)"

    def __init__(self, api_key: str | None = None, max_pages: int = 5) -> None:
        self.api_key = api_key or os.environ.get("TRUSTMRR_API_KEY")
        self.max_pages = max_pages

    def fetch(self) -> tuple[list[Listing], dict[str, Any]]:
        if not self.api_key:
            return [], {
                "source_id": self.source_id,
                "source_name": self.source_name,
                "status": "requires_api_key",
                "fetched_count": 0,
                "note": "Set TRUSTMRR_API_KEY secret/env var to ingest payment-verified SaaS listings.",
            }

        fetched_at = datetime.now(timezone.utc).isoformat()
        headers = {"Authorization": f"Bearer {self.api_key}"}
        listings: list[Listing] = []

        for page in range(1, self.max_pages + 1):
            qs = urllib.parse.urlencode({"forSale": "true", "limit": 50, "page": page})
            payload = fetch_json(f"{API_URL}?{qs}", headers=headers)
            rows = payload.get("data") or payload.get("startups") or payload.get("results") or []
            if not rows:
                break

            for row in rows:
                slug = row.get("slug") or row.get("id")
                name = (row.get("name") or row.get("title") or "").strip()
                asking = row.get("askingPrice") or row.get("asking_price")
                if not slug or not name or not asking:
                    continue

                asking_price = float(asking)
                mrr = float(row.get("mrr") or 0)
                arr = float(row.get("arr") or (mrr * 12))
                rev_30d = float(row.get("revenueLast30Days") or row.get("revenue_30d") or 0)
                annual_rev = arr if arr > 0 else (rev_30d * 12 if rev_30d > 0 else None)
                # Typical indie SaaS net margin ~80% if profit not explicitly reported
                explicit_profit = row.get("annualProfit") or row.get("annual_profit")
                cash_flow = float(explicit_profit) if explicit_profit else (round(annual_rev * 0.80, 2) if annual_rev else None)
                multiple = round(asking_price / cash_flow, 2) if (cash_flow and cash_flow > 0) else None
                rev_multiple = round(asking_price / annual_rev, 2) if (annual_rev and annual_rev > 0) else None

                bench = resolve_benchmark(raw_type="saas", title=name)
                url = f"https://trustmrr.com/startup/{slug}"
                listings.append(
                    Listing(
                        canonical_id=f"tmrr-{slug}",
                        title=f"{name} — Verified SaaS",
                        asset_class="saas",
                        sector=bench.sector,
                        sub_industry=bench.sub_industry,
                        country=row.get("country") or "US",
                        is_remote=True,
                        asking_price=asking_price,
                        gross_revenue=annual_rev,
                        cash_flow=cash_flow,
                        cash_flow_type="Net Profit (Est.)" if not explicit_profit else "Net Profit",
                        profit_margin_pct=round((cash_flow / annual_rev) * 100, 1) if (cash_flow and annual_rev) else None,
                        asking_multiple=multiple,
                        revenue_multiple=rev_multiple,
                        summary=row.get("description"),
                        monetizations=["SaaS"],
                        data_providers=["Stripe / Verified Payment Provider"],
                        verification_level="payment_api_verified",
                        revenue_trend_pct=float(row["growth30d"]) if row.get("growth30d") is not None else None,
                        last_seen_at=fetched_at[:10],
                        primary_source=self.source_id,
                        primary_url=url,
                        sources=[
                            SourceAttribution(
                                source_id=self.source_id,
                                source_name=self.source_name,
                                source_listing_id=str(slug),
                                url=url,
                                broker_site="trustmrr.com",
                                buyer_fee_model="free_to_buyer",
                                buyer_fee_pct_est=0.0,
                                fetched_at=fetched_at,
                            )
                        ],
                    )
                )

            if len(rows) < 50:
                break

        return listings, {
            "source_id": self.source_id,
            "source_name": self.source_name,
            "status": "live",
            "fetched_count": len(listings),
            "authenticated": True,
        }
