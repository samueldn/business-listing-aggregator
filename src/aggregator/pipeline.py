"""End-to-end aggregation pipeline: fetch -> deduplicate -> score -> export (+ optional AES-GCM lock)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aggregator.benchmarks import export_benchmarks_table
from aggregator.connectors import DealLedgerConnector, EmpireFlippersConnector, TrustMRRConnector
from aggregator.dedup import deduplicate_listings
from aggregator.models import Listing
from aggregator.scoring import score_listing


def _encrypt_payload_aes_gcm(plaintext_bytes: bytes, passphrase: str) -> dict[str, Any]:
    """Encrypt JSON payload using PBKDF2-HMAC-SHA256 + AES-256-GCM compatible with Web Crypto API.

    Uses Python's hashlib for PBKDF2 and OpenSSL CLI (or cryptography if installed) for AES-256-GCM,
    keeping runtime dependencies minimal.
    """
    salt = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    iterations = 250_000
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, dklen=32)

    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore

        ct_with_tag = AESGCM(key).encrypt(iv, plaintext_bytes, None)
    except ImportError:
        # Pure stdlib fallback via OpenSSL 3 CLI (available on Ubuntu/macOS/GitHub runners)
        # Note: For Web Crypto compatibility (ciphertext || 16-byte tag), use openssl via python ctypes or check availability
        # Let's try Node.js crypto (always preinstalled on GitHub runners and this VM) as a clean zero-dep AES-GCM bridge
        node_script = (
            "const crypto=require('crypto');"
            "const key=Buffer.from(process.argv[1],'hex');"
            "const iv=Buffer.from(process.argv[2],'hex');"
            "const chunks=[];"
            "process.stdin.on('data',c=>chunks.push(c));"
            "process.stdin.on('end',()=>{"
            "const c=crypto.createCipheriv('aes-256-gcm',key,iv);"
            "const enc=Buffer.concat([c.update(Buffer.concat(chunks)),c.final(),c.getAuthTag()]);"
            "process.stdout.write(enc.toString('base64'));"
            "});"
        )
        proc = subprocess.run(
            ["node", "-e", node_script, key.hex(), iv.hex()],
            input=plaintext_bytes,
            capture_output=True,
            check=True,
        )
        ct_with_tag = base64.b64decode(proc.stdout)

    return {
        "encrypted": True,
        "alg": "AES-256-GCM",
        "kdf": "PBKDF2-SHA256",
        "iterations": iterations,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "ciphertext": base64.b64encode(ct_with_tag).decode("ascii"),
    }


def _compute_summary_stats(listings: list[Listing], merged_dups: int) -> dict[str, Any]:
    priced = [l for l in listings if l.asking_price and l.asking_price > 0]
    scored = [l for l in listings if l.score]
    multiples = [l.asking_multiple for l in listings if l.asking_multiple and 0.5 <= l.asking_multiple <= 12.0]
    sba_feasible = [l for l in scored if l.score and l.score.sba and l.score.sba.sba_feasible]
    strong_buys = [l for l in scored if l.score and l.score.tier == "strong_buy"]
    promising = [l for l in scored if l.score and l.score.tier in ("strong_buy", "promising")]
    price_cuts = [l for l in listings if l.price_change and l.price_change.pct_change < 0]

    by_asset: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for l in listings:
        by_asset[l.asset_class] = by_asset.get(l.asset_class, 0) + 1
        by_source[l.primary_source] = by_source.get(l.primary_source, 0) + 1

    return {
        "total_listings": len(listings),
        "priced_listings": len(priced),
        "strong_buy_count": len(strong_buys),
        "recommended_count": len(promising),
        "sba_feasible_count": len(sba_feasible),
        "price_cuts_count": len(price_cuts),
        "duplicates_merged": merged_dups,
        "median_asking_price": round(statistics.median([l.asking_price for l in priced])) if priced else None,
        "median_multiple": round(statistics.median(multiples), 2) if multiples else None,
        "by_asset_class": by_asset,
        "by_source": by_source,
    }


def run_pipeline(
    output_dir: Path,
    catalog_path: Path | None = None,
    dealledger_pages: int | None = None,
    empire_flippers_pages: int = 5,
    passphrase: str | None = None,
) -> dict[str, Any]:
    """Run all P0 connectors, deduplicate, score, and emit static dashboard JSON."""
    connectors = [
        DealLedgerConnector(max_listing_pages=dealledger_pages),
        EmpireFlippersConnector(max_pages=empire_flippers_pages),
        TrustMRRConnector(),
    ]

    all_listings: list[Listing] = []
    connector_telemetry: list[dict[str, Any]] = []

    for conn in connectors:
        try:
            items, meta = conn.fetch()
            all_listings.extend(items)
            connector_telemetry.append(meta)
        except Exception as err:
            connector_telemetry.append(
                {
                    "source_id": conn.source_id,
                    "source_name": conn.source_name,
                    "status": "error",
                    "fetched_count": 0,
                    "error": str(err),
                }
            )

    deduped, merged_dups = deduplicate_listings(all_listings)

    for listing in deduped:
        listing.score = score_listing(listing)

    # Sort by recommendation score descending, then lowest multiple, then newest
    deduped.sort(
        key=lambda l: (
            -(l.score.total_score if l.score else 0.0),
            l.asking_multiple if l.asking_multiple is not None else 999.0,
            l.observed_age_days if l.observed_age_days is not None else 9999,
        )
    )

    catalog_sources: list[dict[str, Any]] = []
    if catalog_path and catalog_path.exists():
        catalog_data = json.loads(catalog_path.read_text(encoding="utf-8"))
        catalog_sources = catalog_data.get("sources") or []

    generated_at = datetime.now(timezone.utc).isoformat()
    stats = _compute_summary_stats(deduped, merged_dups)

    payload = {
        "generated_at": generated_at,
        "stats": stats,
        "connectors": connector_telemetry,
        "benchmarks": export_benchmarks_table(),
        "catalog": catalog_sources,
        "listings": [l.to_dict() for l in deduped],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    deals_path = output_dir / "deals.json"
    enc_path = output_dir / "deals.enc.json"

    effective_passphrase = passphrase if passphrase is not None else os.environ.get("SITE_PASSPHRASE", "").strip()
    if effective_passphrase:
        enc_obj = _encrypt_payload_aes_gcm(raw_bytes, effective_passphrase)
        enc_path.write_text(json.dumps(enc_obj, separators=(",", ":")), encoding="utf-8")
        if deals_path.exists():
            deals_path.unlink()
        mode = "encrypted"
    else:
        deals_path.write_bytes(raw_bytes)
        if enc_path.exists():
            enc_path.unlink()
        mode = "plaintext"

    return {
        "generated_at": generated_at,
        "mode": mode,
        "stats": stats,
        "connectors": connector_telemetry,
    }
