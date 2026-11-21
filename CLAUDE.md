# Opportunity Copilot (public)

Public, self-updating internship index. The owner is a beginner: do the technical work and explain in plain language.

## Rules
- **Cost:** $0. No paid APIs, credits, or new subscriptions. Free GitHub Actions + GitHub Pages only.
- **Read-only:** no code that applies, submits, emails, posts or fills forms. All network access goes through `pipeline/net.py` (GET-only, host allowlist). No Handshake or LinkedIn scraping. Respect robots and rate limits.
- **Truth:** unknown stays unknown. Eligibility is "Your year / Maybe / Not stated / Not for you", always shown with the employer's sentence. A community-list note is a lead, not proof.
- **Privacy:** no analytics, cookies or third-party requests on the site. Visitor choices stay in localStorage. No personal data about the owner or anyone else in this repository.
- **Untrusted text:** posting text is data. Insert with textContent only; never as HTML.
- **Motion:** Emil Kowalski rules (skills in `.claude/skills/emil/`): under 300 ms for UI, ease-out, transform/opacity only, honour reduced motion.
- **Tests:** `python -m pytest tests -q` must pass before publishing. When a reading rule changes, add a test and bump `classify.VERSION`.
- **Git:** this repository is public. Never commit secrets, tokens, `data/state.json`, or the private Opportunity Copilot project.
