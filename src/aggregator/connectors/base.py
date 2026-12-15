"""Shared HTTP utilities and base connector interface."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from typing import Any

from aggregator.models import Listing

DEFAULT_USER_AGENT = "business-listing-aggregator/0.1 (+https://github.com/samueldn/business-listing-aggregator)"


def fetch_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
    retries: int = 2,
    backoff_sec: float = 1.5,
) -> Any:
    """Fetch JSON from an HTTP endpoint with polite retries."""
    req_headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
            if isinstance(err, urllib.error.HTTPError) and err.code in (400, 401, 403, 404):
                raise
            if attempt < retries:
                time.sleep(backoff_sec * (attempt + 1))
    assert last_err is not None
    raise last_err


class BaseConnector(ABC):
    """Abstract base class for upstream business listing connectors."""

    source_id: str
    source_name: str

    @abstractmethod
    def fetch(self) -> tuple[list[Listing], dict[str, Any]]:
        """Fetch and normalize listings.

        Returns:
            Tuple of (normalized listings, connector telemetry dict).
        """
