# business-listing-aggregator

Tool to aggregate small businesses for sale across marketplaces, brokerages, and open feeds, deduplicate cross-posted listings, and recommend promising acquisition opportunities based on industry valuation multiples, SBA 7(a) DSCR financeability, and market-memory signals.

## Repository Structure

- [`docs/research/listing-sites-landscape.md`](docs/research/listing-sites-landscape.md) — Deep research report covering ~65+ small business-for-sale platforms across 7 categories (Main Street marketplaces, tech-enabled/hybrid platforms, existing aggregators, online/SaaS/e-commerce marketplaces & brokers, major broker networks & MLSes, vertical niches, and international portals), syndication graph, technical ingestion strategy, industry valuation multiples, and scoring signals.
- [`data/sources_catalog.json`](data/sources_catalog.json) — Machine-readable catalog of researched listing sources, API endpoints, buyer fee models, syndication overlap notes, and integration priority tiers (`P0`–`P3`).

## Planned Architecture & Phases

1. **Phase 1 — Open-API MVP (~26,400+ Listings, Zero Scraping):**
   - Connectors for **DealLedger** (CC0 public-domain API covering 23,700+ US broker-direct listings), **Empire Flippers** (public no-auth REST API), and **TrustMRR** (Stripe-verified startup API).
   - Canonical listing schema + v1 valuation multiple & SBA 7(a) DSCR scoring engine.
2. **Phase 2 — Deduplication, Market Memory & Partner/Niche Connectors:**
   - Cross-source entity resolution (broker IDs + fuzzy/embedding matching) and daily price-drop / listing-age tracking.
   - Curated digital brokers, niche verticals, and partner feeds (e.g., BusinessesForSale.com Partner Programme).
3. **Phase 3 — Gated Platform Ingestion & AI Diligence:**
   - User-forwarded email-alert parsing and URL/CIM import for login/NDA-gated platforms (BizBuySell, Axial, Baton, Rejigg, Acquire.com, Dealonomy) with lowest-fee discovery path detection.
