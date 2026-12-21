# Opportunity Radar

**Find opportunities you can actually pursue.** A local-first job discovery and application tracker for internships, graduate roles, competitions, and freelance projects. It separates “remote” from “can work from India,” and explains the terms that drive its skill ranking.

| 38 public feeds | 216 internships | No account required |
| --- | --- | --- |
| Reachable in the v5 release test | Listings observed in that test, not a coverage guarantee | Live data needs internet, but personal records and ranking stay local |

![Architecture: public feeds, Python pipeline, local storage and dashboard](docs/architecture.svg)

## Try the demo

Run with Python 3.11 or newer. No dependencies to install.

~~~sh
python demo.py
~~~

The demo starts with **fictional listings** and does not refresh live feeds on launch. Try this sequence:

1. Type **Python, SQL, analytics** in **Skill match**. Compare the order and the matched terms.
2. Choose **Remote from India** and see the US-only example excluded.
3. Open **Analytics** and select **Interview** to jump to those applications in your shortlist. Use **Review follow-ups** to open the Today queue, or choose another stage in **Your shortlist**.

For live discovery, run **python v3app.py**. On Windows, **py -3 v3app.py** is also an option.

## What it demonstrates

- **Data engineering:** Public ATS APIs and RSS, concurrent fetches, tolerant parsing, deduplication, and visible cache health. A failed source does not erase its last successful snapshot.
- **Applied ML:** An unsupervised TF-IDF ranker fits the current listing corpus and uses cosine similarity to compare a skills query against titles and role tags. Matches expose shared terms. It is not a hiring prediction or eligibility score.
- **Analytics:** SQLite queries report the current application pipeline, due work, work-mode completeness, and coverage with explicit denominators. No inferred conversions or success rates.
- **Product workflow:** From discovery to saved search, shortlist, deadlines, and follow-up in Today. Control stays with the user; drafts never send automatically.

## Tech stack and validation

| Area | Stack |
| --- | --- |
| Backend and ingestion | Python standard library, HTTP/JSON, XML/RSS |
| UI and ranker | HTML, CSS, vanilla JavaScript, TF-IDF, cosine similarity |
| Storage and metrics | Local JSON state, in-memory SQLite aggregations |
| Windows delivery | Go launcher source and optional Windows Task Scheduler |
| Tests | Python unittest and Node.js |

~~~sh
python -m unittest -q
npm test
~~~

See the [engineering and product notes](docs/engineering.md), [source notices](SOURCES.md), and [Windows launcher notes](launcher/BUILD.md).

## Limits and attribution

The dashboard does not cover the whole market. A short title can omit relevant skills; lexical ranking can miss synonyms. Hiring eligibility, pay, and work authorization must be checked on the original posting. Freelance marketplace links are browse-only. The Windows launcher is unsigned; the published source does not include binaries or anyone's local app data.

Built with AI assistance. Third-party feeds and marks remain subject to their own terms. An open-source license has not been selected for the app code.
