"""Browser checks for the public site against a tiny fictional dataset (TEST ONLY - not real postings).

Runs only where Playwright and its browsers are installed; skipped otherwise (for example in the hourly workflow).
"""
from __future__ import annotations

import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

SITE = Path(__file__).resolve().parents[2] / "site"
CATEGORIES = {"software": "Software", "finance": "Finance & Accounting", "other": "Other"}


def role(i, title, **extra):
    base = {"id": i, "c": "TEST ONLY Co %d" % i, "t": title, "u": "https://example.com/jobs/%d" % i, "l": ["Boston, MA"],
            "co": "US", "r": 0, "k": "software", "kind": "internship", "s": ["Summer 2027"], "sb": "stated",
            "p": "2026-11-20", "f": "2026-11-21T06:00Z", "src": ["employer"], "ats": "greenhouse", "e": 1}
    base.update(extra)
    return base


ROLES = [
    role(1, "Sophomore Software Intern", g=[2029, 2030], gq="Open to rising sophomores and juniors."),
    role(2, "Senior-year Finance Intern", k="finance", g=[2028], gq="Open to students graduating in 2028."),
    role(3, "Corporate Development Intern - MBA", d="masters", dq="Corporate Development Intern - MBA"),
    role(4, "Window Intern", w={"from": "2029-12", "to": "2030-06"}, wq="Graduating between December 2029 and June 2030."),
    role(5, "Quiet Intern"),
    role(6, "No Sponsorship Intern", v="none", vq="We will not sponsor visas for this role.", ay=1, ayq="All class years welcome."),
    role(7, "<img src=x onerror=alert(1)> Injected Intern", gq="<b>bold</b>", g=[2030]),
    role(8, "London Intern", l=["London"], co="INTL"),
]
META = {"updated": "2026-11-21T06:00Z", "count": len(ROLES), "boards": {"registered": 10, "polled": 10, "ok": 10},
        "lists": {"Simplify": {"ok": True, "count": 1}}, "new_24h": 1, "categories": CATEGORIES}


@pytest.fixture(scope="module")
def site_url(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    shutil.copytree(SITE, root, dirs_exist_ok=True)
    (root / "data").mkdir(exist_ok=True)
    (root / "data" / "roles.json").write_text(json.dumps(ROLES))
    (root / "data" / "meta.json").write_text(json.dumps(META))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % server.server_port
    server.shutdown()


@pytest.fixture(scope="module", params=["chromium", "webkit"])
def browser(request):
    with sync_api.sync_playwright() as p:
        try:
            b = getattr(p, request.param).launch()
        except Exception as error:  # browser not installed
            pytest.skip("%s not available: %s" % (request.param, error))
        yield b
        b.close()


def open_page(browser, url, width=1280, reduced=True):
    context = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce" if reduced else "no-preference")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    def on_console(m):
        # WebKit reports its own built-in <select> styling as blocked by our strict style-src; it isn't our CSS.
        if m.type == "error" and not (browser.browser_type.name == "webkit" and m.text.startswith("Refused to apply a stylesheet")):
            errors.append(m.text)
    page.on("console", on_console)
    page.on("dialog", lambda d: errors.append("dialog: " + d.message))
    page.goto(url)
    page.wait_for_selector("#list .row")
    return page, errors


def titles(page):
    return page.locator("#list .row-title").all_inner_texts()


def test_default_profile_filters_by_year(browser, site_url):
    page, errors = open_page(browser, site_url)
    shown = titles(page)
    assert "Sophomore Software Intern" in shown and "Window Intern" in shown and "Quiet Intern" in shown
    assert "Senior-year Finance Intern" not in shown           # Class of 2028 only
    assert "Corporate Development Intern - MBA" not in shown   # graduate students only
    assert "London Intern" not in shown                        # US by default
    assert shown.index("Sophomore Software Intern") < shown.index("Quiet Intern")  # "Your year" sorts before "Not stated"
    assert page.locator("#count-sr").inner_text().endswith("internships")
    assert not errors


def test_changing_the_sentence_refilters_and_persists(browser, site_url):
    page, errors = open_page(browser, site_url)
    page.select_option("#grad", "2028")
    expect(page.locator("#list .row-title", has_text="Senior-year")).to_have_count(1)
    assert "Sophomore Software Intern" not in titles(page)
    page.reload()
    page.wait_for_selector("#list .row")
    assert page.input_value("#grad") == "2028"
    page.select_option("#grad", "2030")
    page.select_option("#visa", "yes")
    expect(page.locator("#list .row-title", has_text="No Sponsorship")).to_have_count(0)
    page.click(".seg[data-show='all']")
    expect(page.locator("#list .row", has_text="No Sponsorship Intern")).to_contain_text("Not for you")
    page.select_option("#visa", "no")
    page.click(".seg[data-show='fit']")
    assert not errors


def test_sheet_opens_quotes_employer_and_closes(browser, site_url):
    page, errors = open_page(browser, site_url)
    page.locator("#list .row-hit", has_text="Sophomore Software Intern").click()
    sheet = page.locator("#sheet")
    sheet.locator(".d-title").wait_for()
    assert page.url.endswith("#r-1")
    assert "Open to rising sophomores and juniors." in sheet.locator(".d-quote").first.inner_text()
    assert sheet.locator("a.button").get_attribute("rel") == "noopener noreferrer"
    page.keyboard.press("Escape")
    expect(sheet).to_be_hidden()
    assert "#r-" not in page.url
    page.goto(site_url + "#r-4")
    page.locator("#sheet .d-title", has_text="Window Intern").wait_for()
    assert not errors


def test_posting_text_is_never_html(browser, site_url):
    page, errors = open_page(browser, site_url)
    assert page.locator("#list img").count() == 0
    assert page.locator("#list .row-title", has_text="<img src=x").count() == 1
    assert not errors


def test_phone_width_has_no_sideways_scroll(browser, site_url):
    page, errors = open_page(browser, site_url, width=375, reduced=False)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    page.locator("#list .row-hit").first.click()
    page.locator("#sheet .d-title").wait_for()
    assert not errors
