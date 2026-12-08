"""Read-only HTTP for the crawler: GET only, an explicit host allowlist, gzip, bounded retries, polite concurrency.

Nothing here can send data anywhere: there is no method or body parameter.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import random
import ssl
import urllib.robotparser
import threading
import time
import urllib.error
import urllib.request
import zlib
from typing import Any, Optional, Tuple
from urllib.parse import urlsplit, urljoin

ALLOWED_HOSTS = frozenset({
    "boards-api.greenhouse.io",
    "api.lever.co",
    "api.ashbyhq.com",
    "hacker-news.firebaseio.com",
    "apply.workable.com",
    "raw.githubusercontent.com",
})
USER_AGENT = "OpportunityCopilotBot/1.0 (free student internship index; read-only)"
TIMEOUT = 30
MAX_BYTES = 40 * 1024 * 1024
PER_HOST = {"boards-api.greenhouse.io": 12, "api.lever.co": 6, "api.ashbyhq.com": 8,
            "hacker-news.firebaseio.com": 3, "apply.workable.com": 4, "raw.githubusercontent.com": 4}

# Only the Pages host of this Actions repository may supply a release baseline.
_owner = os.getenv("GITHUB_REPOSITORY", "").partition("/")[0].lower()
if re.fullmatch(r"[a-z0-9-]+", _owner):
    _pages = _owner + ".github.io"
    ALLOWED_HOSTS |= {_pages}
    PER_HOST[_pages] = 1

try:
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # GitHub's runners have system certificates
    _CTX = ssl.create_default_context()

_SEMAPHORES = {host: threading.BoundedSemaphore(n) for host, n in PER_HOST.items()}


class FetchError(Exception):
    def __init__(self, status: Any, url: str):
        super().__init__("%s %s" % (status, url))
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect(), urllib.request.HTTPSHandler(context=_CTX))
_rules = {}
_locks = {host: threading.Lock() for host in ALLOWED_HOSTS}
_next = {}


def _permitted(url, host):
    # Serialize the initial policy read and honor any per-host crawl delay.
    with _locks[host]:
        if host not in _rules:
            parser = urllib.robotparser.RobotFileParser()
            try:
                policy = _get("https://" + host + "/robots.txt", 1, robots=True)
                parser.parse(policy.decode("utf-8-sig", "replace").splitlines())
            except FetchError as error:
                # RFC 9309 §2.3.1.3: absent/unavailable policy. Never bypass endpoint auth.
                if error.status in (401, 404, 410):
                    parser.allow_all = True
                else:
                    parser.disallow_all = True
            _rules[host] = parser
        rules = _rules[host]
        if not rules.can_fetch(USER_AGENT, url):
            raise FetchError("robots", url)
        delay = rules.crawl_delay(USER_AGENT)
        if delay:
            time.sleep(max(0, _next.get(host, 0) - time.monotonic()))
            _next[host] = time.monotonic() + delay


def get(url: str, retries: int = 2) -> bytes:
    return _get(url, retries)


def _get(url: str, retries: int, robots=False, hops=0) -> bytes:
    host = (urlsplit(url).hostname or "").lower()
    if urlsplit(url).scheme != "https" or host not in ALLOWED_HOSTS or urlsplit(url).netloc.lower() != host or hops > 4:
        raise FetchError("blocked", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                   "Accept-Encoding": "gzip, deflate"}, method="GET")
    attempt = 0
    while True:
        attempt += 1
        if not robots:
            _permitted(url, host)
        with _SEMAPHORES[host]:
            try:
                with _OPENER.open(request, timeout=TIMEOUT) as response:
                    final = (urlsplit(response.geturl()).hostname or "").lower()
                    if final not in ALLOWED_HOSTS:
                        raise FetchError("redirected off allowlist", url)
                    body = response.read(MAX_BYTES + 1)
                    if len(body) > MAX_BYTES:
                        raise FetchError("too large", url)
                    encoding = (response.headers.get("Content-Encoding") or "").lower()
                    if encoding == "gzip":
                        body = gzip.decompress(body)
                    elif encoding == "deflate":
                        body = zlib.decompress(body)
                    return body
            except urllib.error.HTTPError as error:
                status = error.code
                if status in (301, 302, 303, 307, 308) and error.headers.get("Location"):
                    target = urljoin(url, error.headers["Location"])
                    if robots and (urlsplit(target).hostname != host or urlsplit(target).path != "/robots.txt"):
                        raise FetchError("robots redirect", url)
                    break  # release the host semaphore before checking the destination
                if status in (429, 500, 502, 503, 504) and attempt <= retries:
                    wait = error.headers.get("Retry-After") if error.headers else None
                    time.sleep(min(int(wait), 30) if wait and wait.isdigit() else (2 ** attempt) + random.random())
                    continue
                raise FetchError(status, url)
            except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as error:
                if attempt <= retries:
                    time.sleep((2 ** attempt) + random.random())
                    continue
                raise FetchError(type(error).__name__, url)
    return _get(target, retries, robots, hops + 1)


def get_json(url: str) -> Any:
    return json.loads(get(url))
