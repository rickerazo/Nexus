"""Google web search in a Chrome window that the investigator started and controls (the pattern of the Epic Cosmos
scraper). The script never logs in and never solves a CAPTCHA: it attaches to a Chrome running with a debug port,
reads the first page of results, and waits for a person if Google asks for a check.

Start the window once (its own profile, so your everyday browser is untouched):

    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \\
        --remote-debugging-port=9222 --user-data-dir="$HOME/.chrome-mmf-profile"

Needs the optional extra: `uv sync --extra browser`. One query at a time with a fixed pause; results are read from
the page HTML (`parse_results`) so the parser is tested on saved pages.
"""

from __future__ import annotations

import os
import re
import socket
import sys
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

import lxml.html

from mmf.schemas.literature import LitRecord, SearchSnapshot

PORT = 9222
PAUSE = 8.0  # seconds between queries
LOAD_WAIT = 20  # seconds for a results page to appear
CAPTCHA_WAIT = 900  # seconds to wait for a person to clear Google's check
SEARCH_URL = "https://www.google.com/search?{}"

LAUNCH_HELP = """\
No Chrome is listening on port {port}, which the Google part of the literature check needs.

Start a dedicated Chrome window with:

    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \\
        --remote-debugging-port={port} --user-data-dir="$HOME/.chrome-mmf-profile"

leave it open, and rerun. To skip Google, set `literature: {{google: false}}` in the run config.
"""


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def hide_path_chromedrivers() -> None:
    """Selenium tries a chromedriver on PATH first; a quarantined Homebrew one hangs. Without it, Selenium fetches
    a matching driver itself."""
    dirs = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(d for d in dirs if not os.path.exists(os.path.join(d, "chromedriver")))


def search_url(query: str, n: int) -> str:
    # hl=en: English interface; pws=0: no personalised results; filter=0 keeps near-duplicates visible.
    return SEARCH_URL.format(urllib.parse.urlencode({"q": query, "num": n, "hl": "en", "pws": "0"}))


def is_captcha(url: str, html: str) -> bool:
    return "/sorry/" in url or 'id="captcha-form"' in html or "unusual traffic from your computer" in html


def _text(el: Any) -> str:
    return re.sub(r"\s+", " ", el.text_content()).strip()


def _external(href: str) -> str | None:
    if href.startswith("/url?"):
        href = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("q", [""])[0]
    if not href.startswith("http"):
        return None
    host = urllib.parse.urlparse(href).netloc
    if host.endswith("google.com") or host.endswith("googleusercontent.com"):
        return None
    return href


def parse_results(html: str, query: str, n: int) -> SearchSnapshot:
    """The organic results of a Google results page: title (the link's heading), URL and snippet."""
    doc = lxml.html.fromstring(html)
    roots = doc.xpath('//*[@id="rso"]') or doc.xpath('//*[@id="search"]') or [doc]
    root = roots[0]
    out: list[LitRecord] = []
    seen: set[str] = set()
    for h3 in root.xpath(".//a[.//h3]//h3"):
        a = next(x for x in h3.iterancestors() if x.tag == "a")
        url = _external(a.get("href", ""))
        if not url or url in seen:
            continue
        # The result block: the highest ancestor that holds this heading and no other.
        block = a
        for anc in a.iterancestors():
            if anc is root or len(anc.xpath(".//a//h3")) > 1:
                break
            block = anc
        title = _text(h3)
        snips = block.xpath('.//*[@data-sncf] | .//*[contains(concat(" ", @class, " "), " VwiC3b ")]')
        snippet = " ".join(_text(s) for s in snips) if snips else _text(block).replace(title, "", 1).strip()
        seen.add(url)
        out.append(LitRecord(id=f"url:{url}", engine="google", title=title, text=snippet, url=url))
        if len(out) >= n:
            break
    stats = doc.xpath('//*[@id="result-stats"]')
    total = None
    if stats:
        m = re.search(r"([\d,.]+) results?", _text(stats[0]))
        total = int(re.sub(r"[,.]", "", m.group(1))) if m else None
    return SearchSnapshot(engine="google", query=query, total=total, results=out)


class GoogleChrome:
    """One attached Chrome tab, reused for every query of a run."""

    def __init__(self, port: int = PORT, pause: float = PAUSE) -> None:
        try:
            from selenium import webdriver
        except ImportError as e:
            raise RuntimeError("Google search needs selenium: run `uv sync --extra browser`") from e
        if not port_open(port):
            raise RuntimeError(LAUNCH_HELP.format(port=port))
        hide_path_chromedrivers()
        options = webdriver.ChromeOptions()
        options.debugger_address = f"127.0.0.1:{port}"
        self.driver = webdriver.Chrome(options=options)
        self.driver.switch_to.new_window("tab")
        self.pause = pause
        self._last = 0.0

    def _page(self) -> tuple[str, str]:
        return self.driver.current_url, self.driver.page_source

    def _wait_for_results(self, query: str) -> str:
        end = time.time() + LOAD_WAIT
        warned = False
        while True:
            url, html = self._page()
            if is_captcha(url, html):
                if not warned:
                    print(
                        f"\nGoogle is asking for a check in the Chrome window (query: {query!r}). Solve it there; "
                        f"the search resumes by itself (waiting up to {CAPTCHA_WAIT // 60} min).",
                        file=sys.stderr,
                    )
                    warned = True
                    end = time.time() + CAPTCHA_WAIT
            elif 'id="search"' in html or 'id="rso"' in html or "did not match any documents" in html:
                return html
            if time.time() > end:
                raise RuntimeError(f"Google results did not appear for {query!r}")
            time.sleep(1 if not warned else 5)

    def search(self, query: str, n: int) -> SearchSnapshot:
        wait = self.pause - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self.driver.get(search_url(query, n))
        html = self._wait_for_results(query)
        self._last = time.time()
        return parse_results(html, query, n)


def lazy_search(port: int = PORT) -> Callable[[str, int], SearchSnapshot]:
    """A Google searcher that attaches to Chrome on its first call (a rerun served from snapshots needs no browser)."""
    chrome: list[GoogleChrome] = []

    def run(query: str, n: int) -> SearchSnapshot:
        if not chrome:
            chrome.append(GoogleChrome(port=port))
        return chrome[0].search(query, n)

    return run
