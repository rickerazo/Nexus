"""HTTPS GET for the literature APIs, verified against the operating system's trust store (`truststore`), so it
works behind institutional TLS inspection (e.g. Zscaler) whose root is trusted by the system but not by certifi."""

from __future__ import annotations

import ssl
import time
import urllib.error
import urllib.request

import truststore

_CTX: ssl.SSLContext = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF = (2, 5, 15, 30)


def get(url: str, timeout: int = 60, backoff: tuple[int, ...] = BACKOFF) -> bytes:
    """GET with retries on rate limits (429) and server errors, waiting `backoff` seconds between attempts."""
    req = urllib.request.Request(url, headers={"User-Agent": "mmf-literature-check"})
    for wait in (*backoff, None):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
                data: bytes = r.read()
            return data
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or wait is None:
                raise
            retry_after = e.headers.get("Retry-After", "") if e.headers else ""
            time.sleep(int(retry_after) if retry_after.isdigit() else wait)
    raise AssertionError("unreachable")
