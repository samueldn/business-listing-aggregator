"""DealLedger CC0 open-data API connector (broker-direct US small businesses)."""

from __future__ import annotations

import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from aggregator.benchmarks import resolve_benchmark
from aggregator.connectors.base import BaseConnector, fetch_json
from aggregator.models import Listing, PriceChange, SourceAttribution

API_BASE = "https://dealledger.org/api/v1"

FRANCHISE_RE = re.compile(r"\b(franchise|franchised|dq\b|subway|jamba|yogasix|orangetheory)\b", re.IGNORECASE)
REAL_ESTATE_RE = re.compile(r"\b(real estate|with property|property included|building included|free[- ]?standing)\b", re.IGNORECASE)
SELLER_FIN_RE = re.compile(r"\b(seller financ|owner financ|seller carry)\b", re.IGNORECASE)
SBA_RE = re.compile(r"\b(sba|pre[- ]?qualified|lender pre[- ]?approved)\b", re.IGNORECASE)


def _infer_asset_class(business_type: str | None, title: str) -> str:
    btype = (business_type or "").lower()
    if btype in ("delivery_route", "vending_route", "vending", "atm_route"):
        return "route"
    if btype in ("technology",):
        return "saas" if "saas" in title.lower() else "main_street"
    if FRANCHISE_RE.search(title):
        return "franchise_resale"
    if REAL_ESTATE_RE.search(title) or btype in ("car_wash", "gas_station"):
        return "cre_business"
    return "main_street"


def _parse_observed_age_days(observed_age: dict[str, Any] | None) -> tuple[int | None, str | None]:
    if not observed_age:
        return None, None
    label = observed_age.get("label")
    days = observed_age.get("days")
    if isinstance(days, (int, float)):
        return int(days), label
    # Fallback: parse days from label or first_seen
    first_seen = observed_age.get("first_seen") or observed_age.get("listed_on")
    if isinstance(first_seen, str):
        try:
            dt = datetime.fromisoformat(first_seen.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delta = (datetime.now(timezone.utc) - dt).days
            return max(0, delta), label
        except ValueError:
            pass
    return None, label


class DealLedgerConnector(BaseConnector):
    """Fetches US broker-direct listings and reviewed price changes from DealLedger (CC0)."""

    source_id = "dealledger"
    source_name = "DealLedger (Broker-Direct)"

    def __init__(
        self,
        api_key: str | None = None,
        max_listing_pages: int | None = None,
        max_price_change_pages: int = 4,
        min_cash_flow: int = 50_000,
    ) -> None:
        self.api_key = api_key or os.environ.get("DEALLEDGER_API_KEY")
        # Without key, DealLedger allows 50 calls/day per IP; keep default budget polite (~18 calls).
        # With a free API key, DealLedger allows 10,000 calls/day.
        if max_listing_pages is None:
            self.max_listing_pages = 60 if self.api_key else 12
        else:
            self.max_listing_pages = max_listing_pages
        self.max_price_change_pages = max_price_change_pages
        self.min_cash_flow = min_cash_flow

    def _headers(self) -> dict[str, str]:
        if self.api_key:
            return {"X-API-Key": self.api_key}
        return {}

    def _fetch_price_changes(self) -> tuple[dict[int, PriceChange], dict[int, dict[str, Any]]]:
        changes: dict[int, PriceChange] = {}
        raw_pc_rows: dict[int, dict[str, Any]] = {}
        offset = 0
        limit = 50
        for _ in range(self.max_price_change_pages):
            qs = urllib.parse.urlencode({"direction": "down", "limit": limit, "offset": offset})
            data = fetch_json(f"{API_BASE}/price-changes?{qs}", headers=self._headers())
            rows = data.get("results") or []
            for row in rows:
                num = row.get("listing_number")
                from_p = row.get("from_price")
                to_p = row.get("to_price")
                pct = row.get("pct_change")
                if num is None or not from_p or not to_p:
                    continue
                inum = int(num)
                if inum not in changes:
                    changes[inum] = PriceChange(
                        from_price=float(from_p),
                        to_price=float(to_p),
                        pct_change=float(pct) if pct is not None else round(((to_p - from_p) / from_p) * 100, 1),
                        changed_after=row.get("changed_after"),
                        changed_on_or_before=row.get("changed_on_or_before"),
                        confidence=row.get("confidence"),
                    )
                    raw_pc_rows[inum] = row
            next_offset = data.get("next_offset")
            if not rows or next_offset is None or len(rows) < limit:
                break
            offset = int(next_offset)
            time.sleep(0.25)
        return changes, raw_pc_rows

    def fetch(self) -> tuple[list[Listing], dict[str, Any]]:
        fetched_at = datetime.now(timezone.utc).isoformat()
        price_changes, raw_pc_rows = self._fetch_price_changes()

        raw_rows: dict[int, dict[str, Any]] = {}
        total_available = 0

        # Pass 1: Cash-flow-disclosed listings (highest underwriting signal)
        offset = 0
        limit = 50
        for _ in range(self.max_listing_pages):
            qs = urllib.parse.urlencode(
                {
                    "min_cash_flow": self.min_cash_flow,
                    "min_price": 50_000,
                    "sort": "newest",
                    "limit": limit,
                    "offset": offset,
                }
            )
            data = fetch_json(f"{API_BASE}/listings?{qs}", headers=self._headers())
            total_available = int(data.get("total") or total_available)
            rows = data.get("results") or []
            for row in rows:
                num = row.get("listing_number")
                if num is not None:
                    raw_rows[int(num)] = row
            next_offset = data.get("next_offset")
            if not rows or next_offset is None or len(rows) < limit:
                break
            offset = int(next_offset)
            time.sleep(0.25)

        # Pass 2: Materialize verified price-cut listings not already in Pass 1
        for num, pc_row in raw_pc_rows.items():
            if num not in raw_rows:
                raw_rows[num] = {
                    "listing_number": num,
                    "dealledger_url": pc_row.get("dealledger_url"),
                    "title": pc_row.get("title"),
                    "city": pc_row.get("city"),
                    "state": pc_row.get("state"),
                    "business_type": pc_row.get("business_type"),
                    "asking_price": pc_row.get("to_price"),
                    "cash_flow": None,
                    "revenue": None,
                    "broker_site": pc_row.get("broker_site"),
                    "broker_page": pc_row.get("dealledger_url"),
                    "last_seen": pc_row.get("changed_on_or_before"),
                }

        listings: list[Listing] = []
        for num, row in raw_rows.items():
            title = (row.get("title") or "").strip()
            if not title:
                continue

            asking_price = float(row["asking_price"]) if row.get("asking_price") else None
            cash_flow = float(row["cash_flow"]) if row.get("cash_flow") else None
            revenue = float(row["revenue"]) if row.get("revenue") else None
            btype = row.get("business_type")
            bench = resolve_benchmark(raw_type=btype, title=title)
            asset_class = _infer_asset_class(btype, title)

            multiple = None
            if row.get("price_to_cash_flow"):
                multiple = round(float(row["price_to_cash_flow"]), 2)
            elif asking_price and cash_flow and cash_flow > 0:
                multiple = round(asking_price / cash_flow, 2)

            rev_multiple = round(asking_price / revenue, 2) if (asking_price and revenue and revenue > 0) else None
            margin = round((cash_flow / revenue) * 100, 1) if (cash_flow and revenue and revenue > 0) else None

            age_days, age_label = _parse_observed_age_days(row.get("observed_age"))
            broker_url = row.get("broker_page") or row.get("dealledger_url") or f"https://dealledger.org/listing/{num}"
            broker_site = row.get("broker_site")
            dl_url = row.get("dealledger_url") or f"https://dealledger.org/listing/{num}"

            sources = [
                SourceAttribution(
                    source_id=self.source_id,
                    source_name=f"Broker Direct ({broker_site})" if broker_site else self.source_name,
                    source_listing_id=str(num),
                    url=broker_url,
                    broker_site=broker_site,
                    buyer_fee_model="free_to_buyer",
                    buyer_fee_pct_est=0.0,
                    fetched_at=fetched_at,
                )
            ]
            if dl_url != broker_url:
                sources.append(
                    SourceAttribution(
                        source_id="dealledger_record",
                        source_name="DealLedger Record",
                        source_listing_id=str(num),
                        url=dl_url,
                        broker_site="dealledger.org",
                        buyer_fee_model="free_to_buyer",
                        buyer_fee_pct_est=0.0,
                        fetched_at=fetched_at,
                    )
                )

            listings.append(
                Listing(
                    canonical_id=f"dl-{num}",
                    title=title,
                    asset_class=asset_class,
                    sector=bench.sector,
                    sub_industry=bench.sub_industry,
                    country="US",
                    state=row.get("state"),
                    city=row.get("city"),
                    is_remote=False,
                    asking_price=asking_price,
                    gross_revenue=revenue,
                    cash_flow=cash_flow,
                    cash_flow_type="SDE",
                    profit_margin_pct=margin,
                    asking_multiple=multiple,
                    revenue_multiple=rev_multiple,
                    verification_level="broker_direct",
                    lender_approved=True if SBA_RE.search(title) else None,
                    seller_financing_hint=bool(SELLER_FIN_RE.search(title)),
                    real_estate_hint=bool(REAL_ESTATE_RE.search(title)),
                    observed_age_days=age_days,
                    observed_age_label=age_label,
                    last_seen_at=row.get("last_seen"),
                    relist_signal=row.get("relist_signal"),
                    price_change=price_changes.get(num),
                    primary_source=self.source_id,
                    primary_url=broker_url,
                    sources=sources,
                )
            )

        telemetry = {
            "source_id": self.source_id,
            "source_name": self.source_name,
            "status": "live",
            "fetched_count": len(listings),
            "total_matching_upstream": total_available,
            "price_changes_tracked": len(price_changes),
            "authenticated": bool(self.api_key),
            "license": "CC0-1.0",
        }
        return listings, telemetry
