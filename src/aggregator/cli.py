"""CLI entrypoint for syncing business listings and serving the dashboard locally."""

from __future__ import annotations

import argparse
import http.server
import json
import os
import socketserver
import sys
from pathlib import Path

from aggregator.pipeline import run_pipeline

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "site" / "data"
DEFAULT_CATALOG = REPO_ROOT / "data" / "sources_catalog.json"
DEFAULT_SITE_DIR = REPO_ROOT / "site"


def cmd_sync(args: argparse.Namespace) -> int:
    result = run_pipeline(
        output_dir=Path(args.output_dir),
        catalog_path=Path(args.catalog),
        dealledger_pages=args.dealledger_pages,
        empire_flippers_pages=args.ef_pages,
        passphrase=args.passphrase,
    )
    print(json.dumps(result, indent=2))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    site_dir = Path(args.dir).resolve()
    if not site_dir.exists():
        print(f"Site directory not found: {site_dir}", file=sys.stderr)
        return 1

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *h_args, **h_kwargs):
            super().__init__(*h_args, directory=str(site_dir), **h_kwargs)

    with socketserver.TCPServer(("127.0.0.1", args.port), Handler) as httpd:
        print(f"Serving {site_dir} at http://127.0.0.1:{args.port}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="biz-agg",
        description="Aggregate and score small businesses for sale across open APIs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Fetch live listings, deduplicate, score, and export site/data/")
    p_sync.add_argument("--output-dir", default=str(DEFAULT_DATA_DIR), help="Directory to write deals.json")
    p_sync.add_argument("--catalog", default=str(DEFAULT_CATALOG), help="Path to sources_catalog.json")
    p_sync.add_argument("--dealledger-pages", type=int, default=None, help="Max DealLedger pages (50/page)")
    p_sync.add_argument("--ef-pages", type=int, default=5, help="Max Empire Flippers pages (100/page)")
    p_sync.add_argument(
        "--passphrase",
        default=None,
        help="Optional passphrase to encrypt deals into deals.enc.json (overrides SITE_PASSPHRASE env var)",
    )
    p_sync.set_defaults(func=cmd_sync)

    p_serve = sub.add_parser("serve", help="Serve the static dashboard locally")
    p_serve.add_argument("--dir", default=str(DEFAULT_SITE_DIR), help="Static site directory")
    p_serve.add_argument("--port", type=int, default=8080, help="Port to bind on 127.0.0.1")
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
