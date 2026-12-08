import json
import urllib.error
from datetime import datetime, timezone

import pytest

from pipeline import build, net, publish, sources


def test_redirects_checked_before_following(monkeypatch):
    seen = []
    def request(req, **kwargs):
        seen.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 302, "Moved", {"Location": "https://example.org/foo"}, None)
    monkeypatch.setattr(net._OPENER, "open", request)
    monkeypatch.setattr(net, "_permitted", lambda *args: None)
    with pytest.raises(net.FetchError, match="blocked"):
        net.get(sources.SIMPLIFY_URL)
    assert seen == [sources.SIMPLIFY_URL]


def test_robots_disallow_and_disabled_board(monkeypatch):
    monkeypatch.setattr(net, "_rules", {})
    monkeypatch.setattr(net, "_get", lambda *a, **kw: b"User-agent: *\nDisallow: /blocked")
    with pytest.raises(net.FetchError, match="robots"):
        net._permitted("https://api.lever.co/blocked", "api.lever.co")
    assert "api.smartrecruiters.com" not in net.ALLOWED_HOSTS
    assert build.poll_boards([{"ats": "smartrecruiters", "slug": "test"}], {}) == ({}, {})


def test_posting_identity():
    key = sources.posting_key
    url = "https://EXAMPLE.org/Apply?job=ABC"
    assert key(url) == key("https://example.org/Apply?utm_source=x&job=ABC&gclid=123")
    for distinct in ["apply?job=ABC", "Apply?job=abc", "Apply?job=ABC&team=A", "Apply?job=ABC#2"]:
        assert key(url) != key("https://example.org/" + distinct)
    assert key("https://job-boards.greenhouse.io/test/jobs/12345?x=1") == key("https://example.net/?gh_jid=12345")
    assert key("https://example.net/?gh_jid=12345") == sources.record_key({"ats": "greenhouse", "key": "gh:a:12345"})


def setup_build(tmp_path, monkeypatch, boards):
    monkeypatch.setattr(build, "DATA", tmp_path)
    monkeypatch.setattr(build, "SITE_DATA", tmp_path / "site")
    (tmp_path / "registry.json").write_text(json.dumps(boards))
    (tmp_path / "SOURCES.md").write_text("")
    monkeypatch.setattr(build.hiring, "monthly", lambda *args: [])
    monkeypatch.setattr(sources, "underclassmen", lambda: [])


def test_rebuild_split_and_stable_links(tmp_path, monkeypatch):
    setup_build(tmp_path, monkeypatch, [])
    url = "https://example.org/Apply?id=2"
    state = {"next_id": 90, "roles": {"url:example.org/apply": {
        "id": 51, "first_seen": "2026-02-01T01:00Z", "snapshot": {"url": url}}}}
    (tmp_path / "state.json").write_text(json.dumps(state))
    def rows():
        return [dict(company="Test", title="Winternship", url=url[:-1] + suffix,
                     key=suffix, ats="list", via="Simplify") for suffix in ["1", "2&utm_medium=foo", "2"]]
    monkeypatch.setattr(sources, "simplify", rows)
    for _ in range(2):
        assert build.run()["count"] == 2
        result = json.loads((tmp_path / "site/roles.json").read_text())
        ids = {r["u"].split("&")[0]: r["id"] for r in result}
        assert ids == {url: 51, url[:-1] + "1": 90}
        assert publish.restore(result)["roles"][sources.posting_key(url)]["id"] == 51


def test_description_retry_and_three_poll_misses(tmp_path, monkeypatch):
    setup_build(tmp_path, monkeypatch, [{"ats": "greenhouse", "slug": "test"}])
    detail_calls = []
    def fetch(url):
        if url.endswith("/jobs"):
            return {"jobs": [{"id": 12345, "updated_at": "same", "title": "Investment Fellow",
                              "absolute_url": "https://example.org/?gh_jid=12345"}]}
        detail_calls.append(url)
        if len(detail_calls) == 1:
            raise net.FetchError(503, url)
        return {"content": "<p>Open to students graduating in 2029.</p>"}
    monkeypatch.setattr(net, "get_json", fetch)
    for outcome in ("failed", "read", "cached"):
        meta = build.run(skip_lists=True)
        assert meta["descriptions"] == {outcome: 1} and meta["boards"]["ok"] == 1
    assert len(detail_calls) == 2
    def fail(url):
        raise net.FetchError(404, url)
    monkeypatch.setattr(net, "get_json", fail)
    for action in ("retained", "retained", "removed"):
        meta = build.run(skip_lists=True)
        assert meta["poll_errors"] == {"404": 1} and meta["stale"] == {action: 1}
        assert meta["count"] == int(action == "retained")
        assert len(json.loads((tmp_path / "registry.json").read_text())) == 1


def test_published_crawl_gate_and_guard():
    now = datetime(2026, 12, 8, 18, tzinfo=timezone.utc)
    good = {"count": 8000, "boards": {"ok": 2800, "polled": 3000}, "updated": "2026-12-08T17:21Z",
            "lists": {k: {"ok": True, "count": 100} for k in ["Simplify", "Underclassmen list"]},
            "descriptions": {"read": 1000}}
    assert publish.recent(good, now)
    for stamp in (None, "bad", "2026-12-08T17:20Z", "2026-12-08T18:01Z"):
        assert not publish.recent(dict(good, updated=stamp), now)
    assert not publish.recent({}, now)
    publish.check(good, good)
    for change in (dict(count=2284), dict(boards={"ok": 1700, "polled": 3000}),
                   dict(lists={}), dict(descriptions={"failed": 300, "cached": 200})):
        with pytest.raises(ValueError):
            publish.check(dict(good, **change), good)


def test_hiring_requires_correct_thread_and_minimizes_data(monkeypatch):
    from pipeline import hiring
    now = datetime(2026, 12, 8, tzinfo=timezone.utc)
    story = dict(type="story", by="whoishiring", time=now.timestamp(), kids=[3, 4, 5, 6])
    comment = dict(parent=2, time=now.timestamp(), by="private")
    items = {
        1: dict(story, id=1, title="Ask HN: Who wants to be hired? (December 2026)"),
        2: dict(story, id=2, title="Ask HN: Who is hiring? (December 2026)"),
        3: dict(comment, id=3, text="Example | Software Engineer Intern | Tokyo<p>private@example.org"),
        4: dict(comment, id=4, text="Example | Tools for students"),
        5: dict(comment, id=5, text="Example | No internships available"),
        6: dict(comment, id=6, text="Example | Intern", dead=True),
    }
    monkeypatch.setattr(net, "get_json", lambda url: {"submitted": [1, 2]})
    monkeypatch.setattr(hiring, "item", items.get)
    state = {}
    rows = hiring.monthly(now, state)
    assert len(rows) == 1 and rows[0]["url"].endswith("item?id=3")
    assert "private" not in json.dumps(state)
    items.clear()
    assert hiring.monthly(now, state) == rows


def test_vc_boards_dedupe_and_source_tag(tmp_path, monkeypatch):
    board = {"ats": "greenhouse", "slug": "firm"}
    setup_build(tmp_path, monkeypatch, [board])
    (tmp_path / "vc.json").write_text(json.dumps([board]))
    def poll(boards, cache):
        assert len(boards) == 1
        return {"greenhouse:firm": [dict(ats="greenhouse", key="gh:firm:12345", title="Investment Fellow",
            url="https://example.org/?gh_jid=12345", text="Student position", company="Test")]}, {}
    monkeypatch.setattr(build, "poll_boards", poll)
    build.run(skip_lists=True)
    row, = json.loads((tmp_path / "site/roles.json").read_text())
    assert row["vc_firm"] and row["k"] == "vc"


def test_program_seeds_are_separate_and_dated():
    from pathlib import Path
    from datetime import date
    seeds = json.loads((Path(__file__).parents[1] / "data/programs.json").read_text())
    assert len(set(r["employer_url"] for r in seeds)) == len(seeds)
    for seed in seeds:
        assert all(seed[k] for k in ("firm", "program", "eligible_class", "dates", "status", "employer_url", "guide_url"))
        assert seed["employer_url"].startswith("https://") and seed["guide_url"] != seed["employer_url"]
        if seed["deadline"]:
            date.fromisoformat(seed["deadline"])


def test_firebase_robots_json_only(monkeypatch):
    monkeypatch.setattr(net, "_rules", {})
    policy = b"User-agent: *\nAllow: /*.json$\nAllow: /*.json?*$\nDisallow: /\n"
    monkeypatch.setattr(net, "_get", lambda *a, **kw: policy)
    host = "hacker-news.firebaseio.com"
    net._permitted(f"https://{host}/v0/item/100.json", host)
    with pytest.raises(net.FetchError, match="robots"):
        net._permitted(f"https://{host}/v0/item/100", host)


def test_greenhouse_embeds_merge_with_employer_and_preserve_alias():
    url = "https://boards.greenhouse.io/embed/job_app?for=test&token=12345"
    assert sources.posting_key(url) == "gh-job:12345"
    state = {"roles": {"gh-job:12345": {"id": 2}, "url:boards.greenhouse.io/embed/job_app": {
        "id": 4, "snapshot": {"url": url}}}}
    build.migrate_keys(state)
    assert state["roles"] == {"gh-job:12345": {"id": 2, "aliases": [4]}}
