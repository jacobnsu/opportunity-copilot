"""Monthly first-party HN leads. No post bodies, author names or contact fields leave this reader."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from pipeline import classify, net

API = "https://hacker-news.firebaseio.com/v0/"
NAME = "HN Who Is Hiring"
SIGNAL = re.compile(r"\b(interns?|internships?|co-?ops?|working students?|students welcome|open to students)\b", re.I)
NEGATIVE = re.compile(r"\b(no|not|without|former|previous|seeking an?|looking for an?)\b.{0,35}\b(interns?|internships?|co-?ops?)\b", re.I)
PLACES = ("San Francisco", "Bay Area", "Berkeley", "Palo Alto", "Mountain View", "Oakland", "San Jose",
          "Los Angeles", "Seattle", "New York", "Boston", "London", "Tokyo", "Japan", "Canada",
          "Germany", "India", "Australia", "Switzerland", "Toronto", "USA", "Worldwide")


def item(i):
    return net.get_json(API + "item/%d.json" % int(i))


def lead(comment, thread_id):
    if not comment or comment.get("deleted") or comment.get("dead") or comment.get("parent") != thread_id:
        return None
    lines = classify.html_to_text(comment.get("text")).splitlines()
    if not lines:
        return None
    header = lines[0][:350]
    # Only explicit availability in a structured hiring headline. A mention in prose
    # (e.g. software used by students) is insufficient.
    if "|" not in header or not SIGNAL.search(header) or NEGATIVE.search(header):
        return None
    locations = [place for place in PLACES if re.search(r"\b" + place + r"\b", header, re.I)]
    if re.search(r"\bSF\b", header) and "San Francisco" not in locations:
        locations.append("San Francisco")
    remote = bool(re.search(r"\bremote\b", header, re.I) and not re.search(r"\b(no|not)\s+remote\b", header, re.I))
    if remote and not locations:
        locations = ["Remote · check location restrictions"]
    post = int(comment["id"])
    title = "Internship lead" if re.search(r"\bintern", header, re.I) else "Student opportunity"
    if re.search(r"\bsoftware engineer(ing)? intern\b", header, re.I):
        title = "Software Engineering Intern"
    return {"key": f"hn:{post}", "company": NAME, "title": title, "ats": "list", "via": NAME,
            "locations": locations, "remote": remote, "url": f"https://news.ycombinator.com/item?id={post}",
            "posted": datetime.fromtimestamp(comment["time"], timezone.utc).date().isoformat(), "text": None}


def monthly(now, state):
    month = now.strftime("%Y-%m")
    cache = state.get("hiring", {})
    if cache.get("month") == month:
        return cache["rows"]
    # Allow time for monthly replies. Retry unavailable threads at most once a day.
    day = now.date().isoformat()
    if now.day < 5:
        return []
    if state.get("hiring_attempt") == day:
        raise ValueError("Monthly hiring thread unavailable")
    state["hiring_attempt"] = day
    account = net.get_json(API + "user/whoishiring.json")
    for i in account["submitted"][:6]:
        thread = item(i)
        if (thread and thread.get("by") == "whoishiring" and thread.get("type") == "story"
                and thread.get("title") == now.strftime("Ask HN: Who is hiring? (%B %Y)")
                and datetime.fromtimestamp(thread["time"], timezone.utc).strftime("%Y-%m") == month):
            with ThreadPoolExecutor(3) as pool:
                rows = [row for c in pool.map(item, thread["kids"]) if (row := lead(c, thread["id"]))]
            state["hiring"] = {"month": month, "thread": thread["id"], "rows": rows}
            return rows
    raise ValueError("No matching monthly hiring thread")
