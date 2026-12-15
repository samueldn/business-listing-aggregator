"""Cross-source deduplication and entity resolution for business listings."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from aggregator.models import Listing

BBF_ID_RE = re.compile(r"\bBBF-\d{3,5}-\d{4,6}\b", re.IGNORECASE)
STOPWORDS = frozenset(
    {
        "for",
        "sale",
        "business",
        "the",
        "and",
        "in",
        "of",
        "with",
        "a",
        "an",
        "to",
        "established",
        "profitable",
        "turnkey",
        "opportunity",
    }
)


def _normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{host}{path}{query}"


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _extract_external_key(listing: Listing) -> str | None:
    """Extract deterministic cross-platform broker identifiers like BBF MLS numbers."""
    haystack = f"{listing.title} {listing.primary_url}"
    match = BBF_ID_RE.search(haystack)
    if match:
        return match.group(0).upper()
    return None


def _richness_score(listing: Listing) -> tuple[float, int, int]:
    """Rank which duplicate listing should act as the canonical master record.

    Prefers: lowest buyer fee -> most financial/operational fields -> curated verification.
    """
    min_fee = min((s.buyer_fee_pct_est for s in listing.sources), default=0.0)
    field_count = sum(
        1
        for v in (
            listing.asking_price,
            listing.cash_flow,
            listing.gross_revenue,
            listing.summary,
            listing.price_change,
            listing.years_in_business,
            listing.observed_age_days,
        )
        if v is not None
    )
    ver_rank = {
        "payment_api_verified": 4,
        "curated_audited": 3,
        "broker_direct": 2,
        "self_reported": 1,
    }.get(listing.verification_level, 0)
    return (-min_fee, field_count, ver_rank)


def _merge_pair(master: Listing, dup: Listing) -> Listing:
    """Merge provenance and missing fields from duplicate into canonical master."""
    if _richness_score(dup) > _richness_score(master):
        master, dup = dup, master

    seen_urls = {_normalize_url(s.url) for s in master.sources}
    for src in dup.sources:
        norm = _normalize_url(src.url)
        if norm not in seen_urls:
            master.sources.append(src)
            seen_urls.add(norm)

    # Sort sources so lowest-buyer-fee discovery path is always first
    master.sources.sort(key=lambda s: (s.buyer_fee_pct_est, 0 if s.source_id != "dealledger_record" else 1))
    if master.sources:
        master.primary_url = master.sources[0].url
        master.primary_source = master.sources[0].source_id

    # Fill missing fields from duplicate
    if master.cash_flow is None and dup.cash_flow is not None:
        master.cash_flow = dup.cash_flow
    if master.gross_revenue is None and dup.gross_revenue is not None:
        master.gross_revenue = dup.gross_revenue
    if master.price_change is None and dup.price_change is not None:
        master.price_change = dup.price_change
    if master.summary is None and dup.summary is not None:
        master.summary = dup.summary
    if master.observed_age_days is None and dup.observed_age_days is not None:
        master.observed_age_days = dup.observed_age_days
        master.observed_age_label = dup.observed_age_label

    return master


def deduplicate_listings(listings: list[Listing]) -> tuple[list[Listing], int]:
    """Deduplicate listings using deterministic IDs, URL normalization, and fuzzy clustering.

    Returns:
        (deduplicated_listings, merged_duplicate_count)
    """
    canonical: list[Listing] = []
    by_ext_key: dict[str, int] = {}
    by_url: dict[str, int] = {}
    # Blocking index by (country, state) for fuzzy matching
    by_geo: dict[tuple[str, str | None], list[int]] = {}
    token_cache: list[set[str]] = []
    merged_count = 0

    for item in listings:
        match_idx: int | None = None

        ext_key = _extract_external_key(item)
        if ext_key and ext_key in by_ext_key:
            match_idx = by_ext_key[ext_key]

        norm_url = _normalize_url(item.primary_url) if item.primary_url else ""
        if match_idx is None and norm_url and norm_url in by_url:
            match_idx = by_url[norm_url]

        item_tokens = _title_tokens(item.title)
        if match_idx is None and item.asking_price and item.asking_price >= 50_000:
            geo_key = (item.country, item.state)
            for idx in by_geo.get(geo_key, ()):
                cand = canonical[idx]
                if not cand.asking_price or cand.asking_price < 50_000:
                    continue
                price_diff = abs(item.asking_price - cand.asking_price) / max(item.asking_price, cand.asking_price)
                if price_diff <= 0.05 and _jaccard(item_tokens, token_cache[idx]) >= 0.72:
                    match_idx = idx
                    break

        if match_idx is not None:
            canonical[match_idx] = _merge_pair(canonical[match_idx], item)
            token_cache[match_idx] = _title_tokens(canonical[match_idx].title)
            merged_count += 1
        else:
            new_idx = len(canonical)
            canonical.append(item)
            token_cache.append(item_tokens)
            if ext_key:
                by_ext_key[ext_key] = new_idx
            if norm_url:
                by_url[norm_url] = new_idx
            by_geo.setdefault((item.country, item.state), []).append(new_idx)

    return canonical, merged_count
