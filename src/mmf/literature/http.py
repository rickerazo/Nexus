"""HTTPS GET for the literature APIs, verified against the operating system's trust store (`truststore`), so it
works behind institutional TLS inspection (e.g. Zscaler) whose root is trusted by the system but not by certifi."""

from __future__ import annotations

import ssl
import urllib.request

import truststore

_CTX: ssl.SSLContext = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "mmf-literature-check"})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        data: bytes = r.read()
    return data
