# Opportunity Copilot — internships you can actually apply to

A free, public, self-updating list of internships for college students. On a best-effort schedule it reads thousands of public employer
boards and community lists, keeps the internships, and reads each posting for **who can apply**:
graduation dates, class years, degree level and visa sponsorship. Pick your graduation year and the list shows what
is open to you, with the employer's own sentence highlighted.

- **No accounts, no tracking.** Your choices stay in your own browser.
- **Honest about unknowns.** When a posting doesn't say who can apply, the site says "Not stated" rather than guessing.
- **Read-only.** The crawler only reads public sources. It never applies, submits or posts anything.

## How it works

| Part | What it does |
| --- | --- |
| `pipeline/sources.py` | Readers for Greenhouse, Lever, Ashby and Workable public job-board APIs, plus the Simplify and underclassmen community lists |
| `pipeline/classify.py` | Finds internships, terms, fields, and eligibility sentences (graduation windows, class standing, degree, sponsorship, pay) |
| `pipeline/build.py` | Polls permitted boards, merges and de-duplicates, keeps stable IDs, writes `site/data/*` |
| `pipeline/net.py` | The only network code: GET-only, fixed host allowlist, polite per-host limits |
| `site/` | The static website (no frameworks, no third-party requests) |
| `.github/workflows/update.yml` | Checks published freshness and deploys healthy builds to GitHub Pages |

## Profiles and evidence

The public defaults are unchanged. The optional 2030 preset keeps a separate browser profile. It starts with all terms and fields, preserves the sponsorship answer, and shows Bay Area and broadly available remote positions. Select it again to return to the original settings. Location filters use posting labels, so verify remote restrictions. Japan and winterships are separate options. The preset orders VC first, then consulting and MBB, then other roles. Within a group, eligibility and recency matter. Pay is displayed only.

When May 2029 fits but May 2030 does not, the 2030 view flags a possible early graduation. Employer evidence stays visible. List-only leads are unconfirmed. Degree and sponsorship exclusions still apply.

## Publication and health

Actions schedules two chances each hour at :17 and :47 UTC. GitHub may delay or skip either. The gate skips only for a healthy published crawl less than 40 minutes old. Missing or invalid timestamps allow a build. Pushes and manual triggers bypass the gate. The site shows the crawl start in UTC. Check the build and deploy step in Actions for failures or skips. Neither changes the published timestamp.

A release requires a readable published baseline, at least 1,000 roles and successful boards each, 80% of the previous role and successful board counts, 80% board success, both core lists at 70% of prior volume, and no more than 15% missing employer descriptions (10 tolerated). A rejected build leaves Pages and the last deployed cache intact. When the cache is absent, published URLs recover known IDs where possible. The public export cannot reconstruct private snapshots or every custom ATS URL.

Poll errors, missing descriptions, disabled boards and stale counts are separate in meta.json. Actions logs board IDs and retention decisions. Two misses retain a snapshot, the third drops it. A successful board response replaces its inventory immediately. SmartRecruiters is disabled, so its employer-only rows leave the index without a grace period. Registry entries are preserved. The source audit and program directory are in data/SOURCES.md and data/programs.json.

## Run it yourself

Use an up-to-date Python 3.14 for wildcard robots rules. Browser checks use Playwright with Chromium and WebKit when installed.

```bash
python3 -m pip install pytest
python3 -m pytest tests -q
python3 -m pipeline.build            # full crawl, subject to host crawl delays
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

## Add an employer

Add a line to `data/registry.json` with the board's `ats` (greenhouse, lever, ashby, workable) and
`slug` (the part of the job-board URL after the domain). New boards linked from the community lists are added automatically.

## Sources and licenses

Code: MIT. Font: SIL OFL. Job data belongs to the employers and list maintainers listed in `data/SOURCES.md`.
Not affiliated with any employer, university or list. Always confirm details on the employer's page.
