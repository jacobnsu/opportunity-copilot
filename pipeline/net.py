"""Read-only HTTP for the crawler: GET only, an explicit host allowlist, gzip, bounded retries, polite concurrency.

Nothing here can send data anywhere: there is no method or body parameter.
"""
from __future__ import annotations

import gzip
import json
import random
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from typing import Any, Optional, Tuple
from urllib.parse import urlsplit

ALLOWED_HOSTS = frozenset({
    "boards-api.greenhouse.io",
    "api.lever.co",
    "api.ashbyhq.com",
    "api.smartrecruiters.com",
    "apply.workable.com",
    "raw.githubusercontent.com",
})
USER_AGENT = "OpportunityCopilotBot/1.0 (free student internship index; read-only)"
TIMEOUT = 30
MAX_BYTES = 40 * 1024 * 1024
PER_HOST = {"boards-api.greenhouse.io": 12, "api.lever.co": 6, "api.ashbyhq.com": 8,
            "api.smartrecruiters.com": 6, "apply.workable.com": 4, "raw.githubusercontent.com": 4}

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


def get(url: str, retries: int = 2) -> bytes:
    host = (urlsplit(url).hostname or "").lower()
    if urlsplit(url).scheme != "https" or host not in ALLOWED_HOSTS:
        raise FetchError("blocked", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                   "Accept-Encoding": "gzip, deflate"}, method="GET")
    attempt = 0
    while True:
        attempt += 1
        with _SEMAPHORES[host]:
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT, context=_CTX) as response:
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


def get_json(url: str) -> Any:
    return json.loads(get(url))
