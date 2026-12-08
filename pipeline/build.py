"""One crawl: poll every registered employer board, read the community lists, merge, classify, publish.

    python -m pipeline.build                 # full run (what the scheduled job does)
    python -m pipeline.build --limit 200     # quick local run on 200 boards

Writes site/data/roles.json, site/data/meta.json, site/data/roles.csv and updates data/state.json and
data/registry.json. A failed board keeps its previous roles (three consecutive misses are needed to drop one).
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import os
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline import classify, hiring, net, sources

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE_DATA = ROOT / "site" / "data"
NOW = datetime.now(timezone.utc)

US_STATES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
             "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
             "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR"}
US_NAMES = re.compile(r"\b(united states|usa|u\.s\.a?\.?|us-remote|remote[- ]us|alabama|alaska|arizona|arkansas|california|colorado|"
                      r"connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|"
                      r"maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|"
                      r"new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|"
                      r"south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming|nyc|san francisco|"
                      r"seattle|boston|chicago|austin|los angeles|atlanta|denver|miami|dallas|houston|philadelphia|pittsburgh|san jose|san diego|"
                      r"palo alto|mountain view|sunnyvale|menlo park|redwood city|santa clara|cupertino|oakland|berkeley|irvine|"
                      r"portland|phoenix|minneapolis|detroit|nashville|charlotte|raleigh|durham|columbus|cleveland|cincinnati|"
                      r"indianapolis|st\.? louis|kansas city|salt lake city|las vegas|baltimore|providence|new haven|hoboken|"
                      r"jersey city|princeton|stamford|greenwich|arlington|reston|mclean|bethesda|tampa|orlando|jacksonville|"
                      r"san antonio|boulder|ann arbor|madison|milwaukee|brooklyn|manhattan|bay area|silicon valley)\b", re.I)
FOREIGN = re.compile(r"\b(united kingdom|uk|england|scotland|london|manchester|edinburgh|ireland|dublin|germany|berlin|munich|m\u00fcnchen|"
                     r"hamburg|frankfurt|france|paris|netherlands|amsterdam|rotterdam|spain|madrid|barcelona|italy|milan|rome|switzerland|"
                     r"zurich|z\u00fcrich|geneva|poland|warsaw|krak\u00f3w|krakow|india|bangalore|bengaluru|hyderabad|mumbai|pune|delhi|"
                     r"gurgaon|gurugram|noida|chennai|singapore|japan|tokyo|china|shanghai|beijing|shenzhen|hong kong|taiwan|taipei|korea|"
                     r"seoul|australia|sydney|melbourne|brisbane|brazil|s\u00e3o paulo|sao paulo|mexico|guadalajara|argentina|buenos aires|"
                     r"colombia|bogot\u00e1|bogota|medell\u00edn|chile|santiago|peru|lima|israel|tel aviv|uae|dubai|abu dhabi|saudi|riyadh|"
                     r"qatar|doha|philippines|manila|vietnam|ho chi minh|hanoi|indonesia|jakarta|malaysia|kuala lumpur|thailand|bangkok|"
                     r"sweden|stockholm|denmark|copenhagen|norway|oslo|finland|helsinki|belgium|brussels|austria|vienna|portugal|lisbon|"
                     r"porto|czech|prague|romania|bucharest|hungary|budapest|greece|athens|turkey|istanbul|egypt|cairo|nigeria|lagos|kenya|"
                     r"nairobi|south africa|cape town|johannesburg|new zealand|auckland|pakistan|karachi|lahore|bangladesh|dhaka|estonia|"
                     r"tallinn|lithuania|vilnius|latvia|riga|ukraine|kyiv|serbia|belgrade|bulgaria|sofia|croatia|zagreb|luxembourg|"
                     r"cyprus|malta|emea|apac|latam|europe|asia)\b", re.I)
CANADA = re.compile(r"\b(canada|ontario|toronto|vancouver|montreal|quebec|alberta|calgary|waterloo|ottawa|british columbia)\b", re.I)


def place(locations: List[str], remote_flag: bool) -> Dict[str, Any]:
    joined = " | ".join(l for l in locations if l)
    remote = bool(remote_flag) or bool(re.search(r"\bremote\b", joined, re.I))
    us = bool(US_NAMES.search(joined)) or any(re.search(r"(?:,|\b)\s*%s\b" % s, l) for l in locations if l for s in US_STATES)
    if CANADA.search(joined) and not us:
        country = "CA"
    elif us:
        country = "US"
    elif remote and not joined.replace("Remote", "").strip(" ,-|"):
        country = "US"  # a bare "Remote" on these boards is almost always US-based; shown as "Remote"
    else:
        # A bare city we don't recognise stays unknown rather than being guessed foreign.
        country = "INTL" if FOREIGN.search(joined) else "?"
    return {"remote": remote, "country": country}


def past_term(label: str) -> bool:
    season, year = label.split()
    end_month = {"Spring": 5, "Summer": 8, "Fall": 12, "Winter": 3}[season]
    end = datetime(int(year) + (1 if season == "Winter" and end_month == 3 else 0), end_month, 28, tzinfo=timezone.utc)
    return end < NOW


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def poll_boards(boards: List[Dict[str, str]], cache: Dict[str, Any], workers: int = 48):
    results, status = {}, {}
    started = time.time()
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(sources.READERS[b["ats"]], b, cache): b for b in boards if b["ats"] in sources.READERS}
        for future in as_completed(futures):
            board = futures[future]
            bid = "%s:%s" % (board["ats"], board["slug"])
            try:
                results[bid] = future.result()
                status[bid] = {"ok": True}
            except net.FetchError as error:
                status[bid] = {"ok": False, "error": str(error.status)}
            except Exception as error:  # a malformed board must never stop the run
                status[bid] = {"ok": False, "error": type(error).__name__}
    print("polled %d boards in %.0fs: %d ok" % (len(futures), time.time() - started, sum(1 for s in status.values() if s["ok"])), flush=True)
    return results, status


def classify_role(role: Dict[str, Any], facts: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Facts from the posting text (or from the cache when the text did not change)."""
    text = role.get("text")
    if text is None and facts is not None:
        return facts
    term_labels, term_basis = classify.terms(role["title"], text or "", role.get("terms_hint"))
    found = {"terms": term_labels, "term_basis": term_basis,
             "elig": classify.eligibility(text, term_labels) if text else {},
             "has_text": bool(text)}
    return found


def compact(role: Dict[str, Any], facts: Dict[str, Any], seen: Dict[str, Any]) -> Dict[str, Any]:
    elig = facts.get("elig") or {}
    where = place(role.get("locations") or [], role.get("remote"))
    out = {
        "id": seen["id"], "c": role["company"].strip()[:120], "t": role["title"].strip()[:200], "u": role["url"],
        "l": [l for l in (role.get("locations") or []) if l][:6], "co": where["country"], "r": 1 if where["remote"] else 0,
        "k": classify.category(role["title"], role.get("dept") or "", role.get("category_hint"), role.get("vc_firm", False)),
        "kind": classify.kind_of(role["title"]), "s": facts.get("terms") or [], "sb": facts.get("term_basis"),
        "p": role.get("posted"), "f": seen["first_seen"], "src": role["src"], "ats": role["ats"],
    }
    if role.get("vc_firm"):
        out["vc_firm"] = True
    if role.get("_kept"):
        out["stale"] = True
    if role.get("pay") or elig.get("pay"):
        out["$"] = role.get("pay") or elig.get("pay")
    if elig.get("window"):
        out["w"], out["wq"] = elig["window"], elig["window_q"]
        if elig.get("window_pref"):
            out["wp"] = 1
    if elig.get("standing"):
        out["g"], out["gq"] = elig["standing"], elig["standing_q"]
        if elig.get("standing_alt"):
            out["ga"] = elig["standing_alt"]
        if elig.get("standing_pref"):
            out["gp"] = 1
    if elig.get("all_years"):
        out["ay"], out["ayq"] = 1, elig["all_years_q"]
    if elig.get("degree"):
        out["d"], out["dq"] = elig["degree"], elig["degree_q"]
    elif classify.title_degree(role["title"]):
        out["d"], out["dq"] = classify.title_degree(role["title"]), role["title"].strip()
    elif any(d == "PhD" for d in role.get("degrees_hint") or []) and not any(d in ("Bachelor's",) for d in role.get("degrees_hint") or []):
        out["d"] = "grad_hint"
    if elig.get("sponsor"):
        out["v"], out["vq"] = elig["sponsor"], elig["sponsor_q"]
    elif role.get("sponsor_hint") in ("Does Not Offer Sponsorship", "U.S. Citizenship is Required"):
        out["v"] = "none_hint" if role["sponsor_hint"].startswith("Does") else "citizen_hint"
    if role.get("list_note"):
        out["ln"] = role["list_note"]
    out["e"] = 1 if facts.get("has_text") else 0
    return out


def migrate_keys(state):
    """Rekey from the saved URL itself. Only its exact successor inherits a legacy ID."""
    prior = state["roles"]
    facts = state.setdefault("facts", {})
    for key, old in list(prior.items()):
        if not key.startswith(("url:", "wd:")):
            continue
        url = (old.get("snapshot") or {}).get("url")
        new = sources.posting_key(url)
        if new and new != key and new in prior:
            # An embedded listing can already have a direct employer record.
            target = prior[new]
            aliases = target.setdefault("aliases", [])
            for alias in [old["id"], *old.get("aliases", [])]:
                if alias != target["id"] and alias not in aliases:
                    aliases.append(alias)
            prior.pop(key)
            facts.pop(key, None)
        elif new and new != key:
            prior[new] = prior.pop(key)
            if key in facts:
                facts[new] = facts.pop(key)


def run(limit: Optional[int] = None, skip_lists: bool = False) -> Dict[str, Any]:
    DATA.mkdir(exist_ok=True)
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    registry = load(DATA / "registry.json", [])
    state = load(DATA / "state.json", {"roles": {}, "next_id": 1})
    if state.get("facts_version") != classify.VERSION:
        state["facts"] = {}
        state["facts_version"] = classify.VERSION
    migrate_keys(state)
    cache = state.setdefault("facts", {})
    # Layer the curated set over discovery without rewriting or double-polling registry entries.
    index = {(b["ats"], b["slug"].lower()): dict(b) for b in registry}
    for firm in load(DATA / "vc.json", []):
        index.setdefault((firm["ats"], firm["slug"].lower()), firm)["vc_firm"] = True
    boards = list(index.values())[:limit]

    results, board_status = poll_boards(boards, cache)
    vc_boards = {"%(ats)s:%(slug)s" % b for b in boards if b.get("vc_firm")}
    failures = Counter(s["error"] for s in board_status.values() if not s["ok"])
    descriptions = Counter()
    stale = Counter()
    for bid, rows in results.items():
        for role in rows:
            if bid in vc_boards:
                role["vc_firm"] = True
            if role.get("text") is None:
                descriptions["cached"] += 1
            elif role["text"].strip():
                descriptions["read"] += 1
            else:
                descriptions["failed"] += 1
                board_status[bid]["missing_text"] = board_status[bid].get("missing_text", 0) + 1
    list_roles: List[Dict[str, Any]] = []
    list_status = {}
    if not skip_lists:
        for name, reader in (("Simplify", sources.simplify), ("Underclassmen list", sources.underclassmen),
                             (hiring.NAME, lambda: hiring.monthly(NOW, state))):
            try:
                rows = reader()
                list_roles += rows
                list_status[name] = {"ok": True, "count": len(rows)}
            except Exception as error:
                list_status[name] = {"ok": False, "error": str(error)[:120]}
        print("lists:", list_status, flush=True)

    # Discover employer boards from list links (they are polled from the next run on).
    known = set(index)
    added = 0
    for row in list_roles:
        found = sources.board_from_url(row.get("url"))
        if found and found["ats"] in sources.READERS and (found["ats"], found["slug"].lower()) not in known and added < 400:
            registry.append({"ats": found["ats"], "slug": found["slug"], "name": row.get("company") or found["slug"], "from": "list"})
            known.add((found["ats"], found["slug"].lower()))
            added += 1

    # Merge: employer records first, then list records that point at the same posting.
    merged: Dict[str, Dict[str, Any]] = {}
    for bid, roles in results.items():
        for role in roles:
            rk = sources.record_key(role) or role["key"]
            role["src"] = ["employer"]
            merged.setdefault(rk, role)
    for role in list_roles:
        if not classify.is_internship(role["title"]) and role.get("via") not in ("Underclassmen list", hiring.NAME):
            continue
        rk = sources.posting_key(role.get("url")) or role["key"]
        if rk in merged:
            target = merged[rk]
            for k in ("terms_hint", "category_hint", "degrees_hint", "sponsor_hint", "list_note"):
                if role.get(k) and not target.get(k):
                    target[k] = role[k]
            if role["via"] not in target["src"]:
                target["src"].append(role["via"])
            continue
        role["src"] = [role["via"]]
        merged[rk] = role

    # Keep roles from boards that failed this run (three misses in a row are needed to drop them).
    previous = state.get("roles", {})
    failed_boards = {bid for bid, s in board_status.items() if not s["ok"]}
    for rk, old in previous.items():
        if rk in merged:
            continue
        bid = old.get("board")
        if bid in failed_boards:
            misses = old.get("misses", 0) + 1
            action = "removed"
            if misses < 3 and old.get("snapshot"):
                merged[rk] = dict(old["snapshot"], _kept=True)
                action = "retained"
            stale[action] += 1
            print("Board failure", bid, "role", old["id"], "miss", misses, action)
        elif bid and bid.startswith("smartrecruiters:"):
            stale["disabled_source"] += 1

    for bid, status in sorted(board_status.items()):
        if not status["ok"] or status.get("missing_text"):
            print("Board audit", bid, status)
    out_roles, new_state = [], {}
    for rk, role in merged.items():
        old = previous.get(rk)
        seen = {"id": old["id"] if old else state["next_id"], "first_seen": old["first_seen"] if old else NOW.strftime("%Y-%m-%dT%H:%MZ")}
        if not old:
            state["next_id"] += 1
        facts = classify_role(role, cache.get(rk))
        if role.get("text") is not None or rk not in cache:
            cache[rk] = facts
            if role.get("stamp") is not None:
                cache[rk]["stamp"] = role.get("stamp")
        if facts["terms"] and all(past_term(t) for t in facts["terms"]):
            continue
        if not role.get("url") or not role["url"].startswith("https://"):
            continue
        item = compact(role, facts, seen)
        if old and old.get("aliases"):
            item["aliases"] = old["aliases"]
        out_roles.append(item)
        board = "%s:%s" % (role["ats"], role["key"].split(":")[1]) if role["ats"] in sources.READERS else None
        snapshot = {k: v for k, v in role.items() if k not in ("text",)}
        new_state[rk] = {"id": seen["id"], "first_seen": seen["first_seen"], "board": board,
                         "misses": (old.get("misses", 0) + 1) if role.get("_kept") else 0, "snapshot": snapshot}
        if item.get("aliases"):
            new_state[rk]["aliases"] = item["aliases"]
    for obsolete in set(cache) - set(new_state):
        cache.pop(obsolete, None)

    out_roles.sort(key=lambda r: (r["f"], r["p"] or ""), reverse=True)
    state["roles"] = new_state
    meta = {
        "updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "count": len(out_roles),
        "boards": {"registered": len(index) + added, "polled": len(board_status), "ok": sum(1 for s in board_status.values() if s["ok"])},
        "commit": os.getenv("GITHUB_SHA"), "run": os.getenv("GITHUB_RUN_ID"),
        "disabled": {"SmartRecruiters": sum(b["ats"] == "smartrecruiters" for b in boards)},
        "poll_errors": dict(failures), "descriptions": dict(descriptions), "stale": dict(stale),
        "lists": list_status, "new_24h": sum(1 for r in out_roles if r["f"] >= (NOW - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%MZ")),
        "categories": classify.CATEGORY_LABELS,
    }
    if (DATA / "programs.json").exists():
        (SITE_DATA / "programs.json").write_bytes((DATA / "programs.json").read_bytes())
    (SITE_DATA / "roles.json").write_text(json.dumps(out_roles, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (SITE_DATA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["company", "title", "terms", "field", "locations", "posted", "first_seen", "url", "class_year_evidence", "pay"])
    for r in out_roles:
        writer.writerow([r["c"], r["t"], "; ".join(r["s"]), classify.CATEGORY_LABELS.get(r["k"], ""), "; ".join(r["l"]), r["p"] or "",
                         r["f"], r["u"], r.get("wq") or r.get("gq") or r.get("ayq") or "", r.get("$") or ""])
    (SITE_DATA / "roles.csv").write_text(buf.getvalue(), encoding="utf-8")
    (SITE_DATA / "SOURCES.md").write_text((DATA / "SOURCES.md").read_text(encoding="utf-8"), encoding="utf-8")
    (DATA / "registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=0), encoding="utf-8")
    (DATA / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("built %d roles (%d new in 24h); registry %d boards (+%d discovered)" % (len(out_roles), meta["new_24h"], len(registry), added))
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--skip-lists", action="store_true")
    args = parser.parse_args()
    run(args.limit, args.skip_lists)
    sys.exit(0)
