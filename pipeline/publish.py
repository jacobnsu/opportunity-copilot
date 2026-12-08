"""Pages freshness and release checks. Only published data counts as a successful crawl."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from pipeline import net, sources


def published(file):
    owner, project = os.environ["GITHUB_REPOSITORY"].lower().split("/")
    return net.get_json(f"https://{owner}.github.io/{project}/data/{file}.json")


def recent(meta, now):
    try:
        age = (now - datetime.fromisoformat(meta["updated"].replace("Z", "+00:00"))).total_seconds()
        return 0 <= age < 2400 and meta["count"] >= 1000 and meta["boards"]["ok"] >= 1000
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def check(meta, prior):
    print("Candidate", meta)
    boards = meta["boards"]
    if (meta["count"] < max(1000, .80 * prior.get("count", 0))
            or boards["ok"] < max(1000, .80 * boards["polled"], .80 * prior.get("boards", {}).get("ok", 0))):
        raise ValueError("Degraded board coverage or role count")
    for name in ("Simplify", "Underclassmen list"):
        source = meta["lists"].get(name, {})
        if not source.get("ok") or source.get("count", 0) < max(1, .7 * prior.get("lists", {}).get(name, {}).get("count", 0)):
            raise ValueError(f"Missing or degraded list: {name}")
    desc = meta["descriptions"]
    if desc.get("failed", 0) > max(10, .15 * sum(desc.values())):
        raise ValueError("Too many missing employer descriptions")


def restore(roles):
    # A cache eviction must never reassign old numeric permalinks to unrelated postings.
    previous = {}
    for r in roles:
        key = sources.posting_key(r["u"])
        if key and key not in previous:
            previous[key] = {"id": r["id"], "first_seen": r["f"], "aliases": list(r.get("aliases", []))}
        elif key:
            previous[key]["aliases"].extend([r["id"], *r.get("aliases", [])])
    return {"roles": previous, "next_id": max(int(datetime.now().timestamp()), max(r["id"] for r in roles) + 1)}


def main(command):
    if command == "gate" and os.getenv("GITHUB_EVENT_NAME") != "schedule":
        print("run=true")
        return
    try:
        prior = published("meta")
        if not isinstance(prior, dict):
            prior = {}
    except (net.FetchError, ValueError) as error:
        print("Published baseline unavailable:", error, file=sys.stderr)
        prior = {}
    if command == "gate":
        skip = recent(prior, datetime.now(timezone.utc))
        print("run=" + ("false" if skip else "true"))
        print("Published crawl", prior.get("updated"), "skip build", skip, file=sys.stderr)
    elif command == "restore":
        path = Path("data/state.json")
        if path.exists():
            state = json.loads(path.read_text())
            if not state.get("roles") or not state.get("next_id"):
                raise ValueError("Invalid cached state")
        else:
            path.write_text(json.dumps(restore(published("roles"))))
    elif command == "check":
        if not prior.get("count") or not prior.get("boards"):
            raise ValueError("Cannot compare with published baseline. Keeping previous deployment.")
        check(json.loads(Path("site/data/meta.json").read_text()), prior)


if __name__ == "__main__":
    main(sys.argv[1])
