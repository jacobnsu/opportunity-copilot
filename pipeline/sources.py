"""Readers for each source. Each returns plain dicts ("raw roles") for internship-like titles only.

Employer job systems (official, fastest): Greenhouse, Lever, Ashby, SmartRecruiters, Workable.
Community lists (leads, broadest): Simplify's listings.json, the underclassmen README list.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, quote, urlsplit

from pipeline import classify, net

Role = Dict[str, Any]


def _iso(value: Any) -> Optional[str]:
    """ISO date (YYYY-MM-DD) from epoch seconds/ms or an ISO string; None if unknown."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)):
            seconds = value / 1000.0 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d")
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%d")
    except (ValueError, OverflowError, OSError):
        return None


# ---------------------------------------------------------------------------------------
# Employer job systems
# ---------------------------------------------------------------------------------------

def greenhouse(board: Dict[str, str], cache: Dict[str, Any]) -> List[Role]:
    slug = board["slug"]
    data = net.get_json("https://boards-api.greenhouse.io/v1/boards/%s/jobs" % quote(slug))
    out = []
    for job in data.get("jobs", []):
        title = job.get("title") or ""
        if not classify.is_internship(title):
            continue
        key = "gh:%s:%s" % (slug, job["id"])
        stamp = job.get("updated_at") or ""
        text = None
        cached = cache.get(key)
        if not cached or cached.get("stamp") != stamp:
            try:
                detail = net.get_json("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s" % (quote(slug), job["id"]))
                text = classify.html_to_text(detail.get("content"), escaped=True)
            except net.FetchError:
                text = ""
        out.append({
            "key": key, "stamp": stamp, "ats": "greenhouse", "company": job.get("company_name") or board.get("name") or slug,
            "title": title, "url": job.get("absolute_url"), "locations": [(job.get("location") or {}).get("name") or ""],
            "posted": _iso(job.get("first_published")), "deadline": job.get("application_deadline"), "text": text,
        })
    return out


def lever(board: Dict[str, str], cache: Dict[str, Any]) -> List[Role]:
    slug = board["slug"]
    data = net.get_json("https://api.lever.co/v0/postings/%s?mode=json" % quote(slug))
    out = []
    for job in data if isinstance(data, list) else []:
        title = job.get("text") or ""
        if not classify.is_internship(title) and "intern" not in ((job.get("categories") or {}).get("commitment") or "").lower():
            continue
        parts = [job.get("descriptionPlain") or ""]
        for block in job.get("lists") or []:
            parts.append(block.get("text") or "")
            parts.append(classify.html_to_text(block.get("content")))
        parts.append(job.get("additionalPlain") or "")
        cats = job.get("categories") or {}
        locations = cats.get("allLocations") or [cats.get("location") or ""]
        out.append({
            "key": "lv:%s:%s" % (slug, job.get("id")), "ats": "lever", "company": board.get("name") or slug, "title": title,
            "url": job.get("hostedUrl"), "locations": locations, "remote": (job.get("workplaceType") == "remote"),
            "posted": _iso(job.get("createdAt")), "dept": cats.get("team") or cats.get("department") or "",
            "text": "\n".join(p for p in parts if p),
        })
    return out


def ashby(board: Dict[str, str], cache: Dict[str, Any]) -> List[Role]:
    slug = board["slug"]
    data = net.get_json("https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % quote(slug))
    out = []
    for job in data.get("jobs", []):
        title = job.get("title") or ""
        if not classify.is_internship(title) and (job.get("employmentType") or "") != "Intern":
            continue
        if job.get("isListed") is False:
            continue
        locations = [job.get("location") or ""] + [l.get("location") for l in job.get("secondaryLocations") or [] if l.get("location")]
        comp = job.get("compensation") or {}
        pay = comp.get("compensationTierSummary") if job.get("shouldDisplayCompensationOnJobPostings") else None
        out.append({
            "key": "ab:%s:%s" % (slug, job.get("id")), "ats": "ashby", "company": board.get("name") or slug, "title": title,
            "url": job.get("jobUrl") or job.get("applyUrl"), "locations": locations, "remote": bool(job.get("isRemote")),
            "posted": _iso(job.get("publishedAt")), "dept": job.get("department") or job.get("team") or "",
            "text": job.get("descriptionPlain") or classify.html_to_text(job.get("descriptionHtml")), "pay": pay,
        })
    return out


def smartrecruiters(board: Dict[str, str], cache: Dict[str, Any]) -> List[Role]:
    slug = board["slug"]
    data = net.get_json("https://api.smartrecruiters.com/v1/companies/%s/postings?limit=100&q=intern" % quote(slug))
    out = []
    for job in data.get("content", []):
        title = job.get("name") or ""
        if not classify.is_internship(title):
            continue
        key = "sr:%s:%s" % (slug, job.get("id"))
        stamp = job.get("releasedDate") or ""
        text = None
        cached = cache.get(key)
        if not cached or cached.get("stamp") != stamp:
            try:
                detail = net.get_json("https://api.smartrecruiters.com/v1/companies/%s/postings/%s" % (quote(slug), job["id"]))
                sections = (detail.get("jobAd") or {}).get("sections") or {}
                text = "\n".join(classify.html_to_text((sections.get(k) or {}).get("text"))
                                 for k in ("jobDescription", "qualifications", "additionalInformation"))
            except net.FetchError:
                text = ""
        loc = job.get("location") or {}
        out.append({
            "key": key, "stamp": stamp, "ats": "smartrecruiters", "company": (job.get("company") or {}).get("name") or board.get("name") or slug,
            "title": title, "url": "https://jobs.smartrecruiters.com/%s/%s" % (slug, job.get("id")),
            "locations": [loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x)],
            "remote": bool(loc.get("remote")), "posted": _iso(job.get("releasedDate")), "text": text,
        })
    return out


def workable(board: Dict[str, str], cache: Dict[str, Any]) -> List[Role]:
    slug = board["slug"]
    data = net.get_json("https://apply.workable.com/api/v1/widget/accounts/%s?details=true" % quote(slug))
    out = []
    for job in data.get("jobs", []):
        title = job.get("title") or ""
        if not classify.is_internship(title) and (job.get("employment_type") or "").lower() != "internship":
            continue
        place = ", ".join(x for x in (job.get("city"), job.get("state"), job.get("country")) if x)
        out.append({
            "key": "wk:%s:%s" % (slug, job.get("shortcode")), "ats": "workable", "company": data.get("name") or board.get("name") or slug,
            "title": title, "url": job.get("url") or job.get("application_url"), "locations": [place],
            "remote": bool(job.get("telecommuting")), "posted": _iso(job.get("published_on") or job.get("created_at")),
            "dept": job.get("department") or "", "text": classify.html_to_text(job.get("description")),
        })
    return out


READERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "smartrecruiters": smartrecruiters, "workable": workable}


# ---------------------------------------------------------------------------------------
# Community lists
# ---------------------------------------------------------------------------------------

SIMPLIFY_URL = "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json"
UNDERCLASS_URL = "https://raw.githubusercontent.com/cjxsez/underclassmen-opportunities/main/README.md"


def simplify() -> List[Role]:
    out = []
    for job in net.get_json(SIMPLIFY_URL):
        if not job.get("active") or job.get("is_visible") is False:
            continue
        out.append({
            "key": "sp:%s" % job.get("id"), "ats": "list", "via": "Simplify", "company": job.get("company_name") or "",
            "title": job.get("title") or "", "url": job.get("url"), "locations": job.get("locations") or [],
            "posted": _iso(job.get("date_posted")), "terms_hint": [t for t in job.get("terms") or [] if t and t != "N/A"],
            "category_hint": job.get("category"), "degrees_hint": job.get("degrees") or [],
            "sponsor_hint": job.get("sponsorship"), "text": None,
        })
    return out


_ROW = re.compile(r"^\|(.+)\|\s*$")
_HREF = re.compile(r'href="(https?://[^"]+)"')


def underclassmen() -> List[Role]:
    """Rows of a curated first/second-year list. The list's wording is a lead, never employer evidence."""
    text = net.get("https://raw.githubusercontent.com/cjxsez/underclassmen-opportunities/main/README.md").decode("utf-8", "replace")
    out, header, section = [], None, ""
    for line in text.splitlines():
        if line.startswith("#"):
            section, header = line.lstrip("# ").strip(), None
            continue
        m = _ROW.match(line)
        if not m:
            header = None
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", m.group(1))]
        lowered = [c.lower() for c in cells]
        if "status" in lowered and "application" in lowered:
            header = lowered
            continue
        if header is None or set(line.replace("|", "").strip()) <= set("-: ") or len(cells) != len(header):
            continue
        row = dict(zip(header, cells))
        if "scholarship" in section.lower() or "scholarship" in header:
            continue
        link = _HREF.search(row.get("application", ""))
        title_cell = row.get("role") or row.get("program") or row.get("opportunity") or ""
        if not link or not title_cell:
            continue
        clean = re.sub(r"<[^>]+>|\*\*", "", title_cell).strip()
        title = re.split(r"\s+[—–-]\s+Deadline:", clean)[0]
        title = re.sub(r"\s*\([^()]{30,}\)\s*$", "", title).strip()
        out.append({
            "key": "uc:%s" % link.group(1), "ats": "list", "via": "Underclassmen list", "company": re.sub(r"<[^>]+>|\*\*", "", row.get("organization") or row.get("university/organization") or "").strip(),
            "title": title[:200], "url": link.group(1).replace("&amp;", "&"), "locations": [re.sub(r"<[^>]+>", "", row.get("location") or "").strip()],
            "posted": None, "list_note": clean[:600], "text": None,
        })
    return out


# ---------------------------------------------------------------------------------------
# Identity: the same posting found by several routes
# ---------------------------------------------------------------------------------------

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def posting_key(url: Optional[str]) -> Optional[str]:
    """A job-system identity for a posting URL, so list entries merge with employer records."""
    if not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host, path = (parts.hostname or "").lower(), parts.path
    query = parse_qs(parts.query)
    m = re.search(r"/jobs/(\d{4,})", path)
    if "greenhouse.io" in host and m:
        return "gh-job:%s" % m.group(1)
    if "gh_jid" in query:
        return "gh-job:%s" % query["gh_jid"][0]
    m = re.search(r"(" + _UUID + r")", path, re.I)
    if host == "jobs.lever.co" and m:
        return "lever-job:%s" % m.group(1).lower()
    if host == "jobs.ashbyhq.com" and m:
        return "ashby-job:%s" % m.group(1).lower()
    m = re.search(r"/(\d{6,})", path)
    if "smartrecruiters.com" in host and m:
        return "sr-job:%s" % m.group(1)
    m = re.search(r"/j/([A-Z0-9]{6,})", path, re.I)
    if "workable.com" in host and m:
        return "wk-job:%s" % m.group(1).upper()
    if "myworkdayjobs.com" in host:
        return "wd:%s%s" % (host, re.sub(r"/+$", "", path.lower()))
    return "url:%s%s" % (host, re.sub(r"/+$", "", path.lower()))


def record_key(role: Role) -> Optional[str]:
    ats, key = role["ats"], role["key"]
    job = key.split(":")[-1]
    return {"greenhouse": "gh-job:%s" % job, "lever": "lever-job:%s" % job.lower(), "ashby": "ashby-job:%s" % job.lower(),
            "smartrecruiters": "sr-job:%s" % job, "workable": "wk-job:%s" % job.upper()}.get(ats) or posting_key(role.get("url"))


def board_from_url(url: Optional[str]) -> Optional[Dict[str, str]]:
    """Discover an employer board from a posting link found in a list."""
    if not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host, segs = (parts.hostname or "").lower(), [s for s in parts.path.split("/") if s]
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") and segs and segs[0] != "embed":
        return {"ats": "greenhouse", "slug": segs[0]}
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") and segs[:2] == ["embed", "job_app"]:
        slug = parse_qs(parts.query).get("for", [None])[0]
        return {"ats": "greenhouse", "slug": slug} if slug else None
    if host == "jobs.lever.co" and segs:
        return {"ats": "lever", "slug": segs[0]}
    if host == "jobs.ashbyhq.com" and segs:
        return {"ats": "ashby", "slug": segs[0]}
    if host == "jobs.smartrecruiters.com" and segs:
        return {"ats": "smartrecruiters", "slug": segs[0]}
    if host == "apply.workable.com" and segs:
        return {"ats": "workable", "slug": segs[0]}
    return None
