# Where the data comes from

| Source | What it gives | License / terms |
|---|---|---|
| Employer job boards on Greenhouse, Lever, Ashby and Workable | The employer's own postings and full text, read through each system's public, documented read-only job-board API | Public job-board APIs; facts and short quotes only, always linked to the employer |
| [SimplifyJobs/Summer2027-Internships](https://github.com/SimplifyJobs/Summer2027-Internships) `listings.json` | Broad coverage, including employers on Workday and other systems without a public API | Community list; facts (company, title, location, link) with attribution |
| [cjxsez/underclassmen-opportunities](https://github.com/cjxsez/underclassmen-opportunities) | Programs aimed at first- and second-years across majors | Community list; facts with attribution |
| Initial employer registry from [zshah101/Automated-List-Of-Summer-2027-and-Fall-2026-Tech-Internships](https://github.com/zshah101/Automated-List-Of-Summer-2027-and-Fall-2026-Tech-Internships) `data/companies.json` | Which employers use which job system | MIT License, © the repository's authors |

Supported boards linked by the lists can enter the registry. A separate curated set in data/vc.json is deduplicated by system and board slug. Investor context is used only with role signals. Portfolio employers are never tagged solely because their investor listed them.

[Who Is Hiring](https://news.ycombinator.com/user?id=whoishiring) uses the official Firebase API. A monthly snapshot starting on the fifth checks author, title, month and direct replies, with daily retries if unavailable. Only structured headlines offering internships or student work qualify. The index keeps a neutral label, coarse locations and a discussion permalink. It omits authors, contact details and post text. A post may describe several roles.

The program directory contains dated, one-time employer checks from [Paperclip](https://www.meetpaperclip.com/guides/freshman-sophomore-finance-programs) and [Management Consulted](https://managementconsulted.com/sophomore-summer-internships-consulting/). Programs are separate from jobs. A form or link does not guarantee admission or continued availability. Missing deadlines stay null. Forecasts are excluded.

## Coverage and pilots · 8 December 2026

- [SmartRecruiters robots](https://api.smartrecruiters.com/robots.txt) excludes this crawler. No API polls or pagination. List links may remain.
- [Vansh](https://github.com/vanshb03/Summer2027-Internships) showed MIT metadata, 4,895 records and 2,625 active visible rows. Every URL used [a restricted redirect](https://go.vansh.nyc/robots.txt). Zero exact URL matches with the 7,982-role snapshot and zero active ID matches against Simplify. All 2,625 remain unresolved. No fuzzy joins or redirect requests.
- [Real Work From Anywhere](https://www.realworkfromanywhere.com/rss.xml) was a one-time pilot. Strict XML failed at line 127, column 82 on an unescaped ampersand. An offline scan of 130 item blocks found one relevant title and one distinct feed link absent from the published URLs. Employer uniqueness is unconfirmed. No /go/ links were fetched. No production ingestion.
- Optional SpeedyApply was omitted. No list content was imported.

## VC audit · 8 December 2026

Each row records the public response at the linked URL. A 404, a policy check failure or an interactive page does not establish an empty hiring pipeline. Only identified, supported firm boards enter the curated set.

| Firm | Result |
|---|---|

| [Sequoia](https://jobs.sequoiacap.com/jobs) | Jobs and companies search with a company-stage filter. Portfolio only. |
| [a16z](https://boards-api.greenhouse.io/v1/boards/a16z/jobs) | Added Greenhouse firm board. 22 positions, no qualifying titles. |
| [Accel](https://jobs.accel.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [Bessemer](https://jobs.bvp.com/jobs) | Portfolio Careers with internships and remote filters. |
| [Greylock](https://greylock.com/jobs/portfolio-jobs) | Redirect checked separately. Portfolio companies. |
| [Lightspeed](https://jobs.lsvp.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [Khosla](https://jobs.khoslaventures.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [Kleiner Perkins](https://jobs.kleinerperkins.com/jobs) | Multi-company filters including internships. Fellows navigation is separate. |
| [First Round](https://jobs.firstround.com/jobs) | Sign-in talent network. A candidate Ashby slug returned zero jobs but ownership could not be established. |
| [Founders Fund](https://jobs.foundersfund.com/jobs) | Policy unavailable or blocked. Inventory unverified. |
| [General Catalyst](https://jobs.generalcatalyst.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [Pear VC](https://jobs.pear.vc/jobs) | Policy unavailable or blocked. Inventory unverified. |
| [NEA](https://jobs.nea.com/jobs) | Policy unavailable or blocked. Inventory unverified. |
| [Menlo Ventures](https://jobs.menlovc.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [Index](https://www.indexventures.com/jobs/) | HTTP 404. No board established at this URL. |
| [GV](https://jobs.gv.com/our-jobs) | Separate firm filter on portfolio site. No verifiable inventory in returned HTML. |
| [Initialized](https://jobs.initialized.com/jobs) | Policy unavailable or blocked. Inventory unverified. |
| [Uncork](https://jobs.uncorkcapital.com/jobs) | Company listings including Inscribe and Wrapbook. Portfolio only. |
| [Felicis](https://jobs.felicis.com/jobs) | Multi-company portfolio job search. No verified firm inventory. |
| [8VC](https://jobs.8vc.com/jobs) | Portfolio roles and separate fellowship navigation. |
| [CRV](https://jobs.crv.com/jobs) | HTTP 404. No board established at this URL. |
| [Floodgate](https://jobs.floodgate.com/jobs) | HTTP 404. No board established at this URL. |
| [Lux](https://jobs.luxcapital.com/jobs) | Portfolio jobs explicitly invite applicants to join investee companies. |
| [Sapphire](https://jobs.sapphireventures.com/jobs) | Multiple portfolio employers including Mercury and Podium. |
| [Y Combinator](https://api.ashbyhq.com/posting-api/job-board/ycombinator) | Added Ashby firm board. Three positions, no qualifying titles. |
| [Antler](https://www.antler.co/careers) | Firm careers information and portfolio link. No compatible firm feed confirmed. |
| [500 Global](https://500.co/careers) | Firm careers page links to Zoho and Lever. Lever returned 404, Zoho inventory unconfirmed. |
| [Techstars](https://www.techstars.com/careers) | Separate network and firm links. BambooHR inventory unverified. |
| [Plug and Play](https://jobs.pnptc.com/jobs) | Network jobs across companies. No verified firm API. |
| [BIP Ventures](https://apply.workable.com/api/v1/widget/accounts/bipventures?details=true) | Existing Workable firm board returns BIP Capital, zero positions. Tagged. |
| [Viewline Ventures](https://apply.workable.com/api/v1/widget/accounts/viewline-ventures?details=true) | Existing Workable board. 20 positions, no qualifying titles. Investing context unconfirmed, no VC tag. |
| [RA Capital](https://boards-api.greenhouse.io/v1/boards/racapitalmanagementllc/jobs) | Existing Greenhouse board. Three positions, no qualifying titles. Tagged. |
| [Insight Partners](https://jobs.insightpartners.com/jobs) | Portfolio network. Firm ATS candidate returned 404. |
| [Contrary](https://www.contrary.com/careers) | Policy unavailable or blocked. Inventory unverified. |
| [Alumni Ventures](https://www.av.vc/careers) | Paylocity destination showed an unsupported-browser notice. |
