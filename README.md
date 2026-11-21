# Opportunity Copilot — internships you can actually apply to

A free, public, self-updating list of internships for college students. Every hour it reads thousands of employers'
own job boards and the best community lists, keeps the internships, and reads each posting for **who can apply**:
graduation dates, class years, degree level and visa sponsorship. Pick your graduation year and the list shows what
is open to you, with the employer's own sentence highlighted.

- **No accounts, no tracking.** Your choices stay in your own browser.
- **Honest about unknowns.** When a posting doesn't say who can apply, the site says "Not stated" rather than guessing.
- **Read-only.** The crawler only reads public job-board APIs. It never applies, submits or posts anything.

## How it works

| Part | What it does |
| --- | --- |
| `pipeline/sources.py` | Readers for Greenhouse, Lever, Ashby, SmartRecruiters and Workable public job-board APIs, plus the Simplify and underclassmen community lists |
| `pipeline/classify.py` | Finds internships, terms, fields, and eligibility sentences (graduation windows, class standing, degree, sponsorship, pay) |
| `pipeline/build.py` | Polls every board, merges and de-duplicates, keeps stable IDs, writes `site/data/*` |
| `pipeline/net.py` | The only network code: GET-only, fixed host allowlist, polite per-host limits |
| `site/` | The static website (no frameworks, no third-party requests) |
| `.github/workflows/update.yml` | Runs everything hourly and publishes to GitHub Pages |

## Run it yourself

```bash
python3 -m pip install pytest
python3 -m pytest tests -q
python3 -m pipeline.build            # full crawl, a few minutes
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

## Add an employer

Add a line to `data/registry.json` with the board's `ats` (greenhouse, lever, ashby, smartrecruiters, workable) and
`slug` (the part of the job-board URL after the domain). New boards linked from the community lists are added automatically.

## Sources and licenses

Code: MIT. Font: SIL OFL. Job data belongs to the employers and list maintainers listed in `data/SOURCES.md`.
Not affiliated with any employer, university or list. Always confirm details on the employer's page.
