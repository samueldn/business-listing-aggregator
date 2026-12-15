# business-listing-aggregator (DealDesk)

Tool to aggregate small businesses for sale across open APIs and marketplaces, deduplicate cross-posted listings, and recommend promising acquisition targets using 5-year BizBuySell industry multiples, SBA 7(a) DSCR modeling, and broker-direct price-cut history.

## What's Included (Phase 1 MVP)

- **Live P0 API Connectors (`src/aggregator/connectors/`)**
  - **DealLedger (CC0)** — Broker-direct US small businesses + verified asking-price cuts (`DEALLEDGER_API_KEY` optional; works out of the box up to 50 req/day or 10,000 req/day with a free key).
  - **Empire Flippers** — Public no-auth REST API fetching all live curated online/eCommerce/FBA/SaaS/content listings.
  - **TrustMRR** — Payment-provider-verified SaaS startups (auto-enabled when `TRUSTMRR_API_KEY` is set).
- **Cross-Source Deduplication (`src/aggregator/dedup.py`)** — Deterministic broker ID matching (e.g., BBF MLS numbers), URL normalization, fuzzy `(state, price, title)` clustering, and lowest-buyer-fee canonical link selection.
- **Valuation & SBA 7(a) DSCR Scoring Engine (`src/aggregator/scoring.py`, `src/aggregator/benchmarks.py`)** — Transparent 0–100 score combining peer-multiple discount (25%), SBA 7(a) DSCR financeability (25%), business quality (25%), market momentum / price cuts (15%), financial transparency (10%), and red-flag penalties.
- **Interactive Static Web App (`site/`)** — Zero-build-step Vanilla HTML/CSS/JS financial desk with buy-box filters, Verified Price Cuts view, Industry Multiples table, 73-source Registry, CSV export, live interactive SBA 7(a) underwriting calculator, and optional in-browser **AES-256-GCM passphrase lock**.
- **Research Deliverables**
  - [`docs/research/listing-sites-landscape.md`](docs/research/listing-sites-landscape.md) — Deep research across 73 listing sites & aggregators.
  - [`data/sources_catalog.json`](data/sources_catalog.json) — Machine-readable catalog of all 73 sources.

## Quickstart (Local)

Zero third-party Python dependencies required (Python 3.11+ standard library only):

```bash
# 1. Sync live listings from DealLedger + Empire Flippers (+ TrustMRR if TRUSTMRR_API_KEY is set)
PYTHONPATH=src python3 -m aggregator.cli sync

# 2. Serve the interactive dashboard locally
PYTHONPATH=src python3 -m aggregator.cli serve --port 8080
```

## GitHub Pages & Privacy Guide

> **Important GitHub Platform Constraint:** On GitHub, **repository visibility and GitHub Pages visibility are separate**.
> - Publishing GitHub Pages from a **private personal repository** requires **GitHub Pro**, and the resulting `https://<user>.github.io/<repo>/` URL is **publicly accessible** to anyone who knows the link.
> - True **privately published GitHub Pages** (`public: false`, requiring GitHub sign-in with repo read access) is only available on **GitHub Enterprise Cloud** for organization-owned repositories.

This repo includes two privacy layers for non-Enterprise accounts:
1. **No-index defaults:** `site/robots.txt` (`Disallow: /`) and `<meta name="robots" content="noindex, nofollow">`.
2. **Optional AES-256-GCM Client-Side Passphrase Encryption:** Set a `SITE_PASSPHRASE` repository secret in **Settings → Secrets and variables → Actions**. When present, `.github/workflows/deploy-pages.yml` encrypts `site/data/deals.json` into `site/data/deals.enc.json` (PBKDF2-SHA256 + AES-256-GCM) and deletes the plaintext JSON before deploying. Visitors must enter the passphrase to decrypt listings in-browser.

### Enabling GitHub Pages Deployment
1. Merge the Phase 1 PR into `main`.
2. (Recommended for privacy on personal accounts) Add `SITE_PASSPHRASE` (and optionally `DEALLEDGER_API_KEY`, `TRUSTMRR_API_KEY`) under **Settings → Secrets and variables → Actions**.
3. Go to **Settings → Pages** → set **Build and deployment → Source** to **GitHub Actions**.
4. Trigger **Actions → Sync Deals & Deploy GitHub Pages → Run workflow** (and it will automatically refresh daily at 12:00 UTC).

For true server-side authentication on a free personal plan without GitHub Enterprise, deploy the `site/` folder to **Cloudflare Pages + Cloudflare Access** (free tier for up to 50 users).
