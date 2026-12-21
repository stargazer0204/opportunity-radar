# Engineering and product notes

## Product decision

More listings are only useful if a candidate can work from the stated location and act before the deadline. Keep three questions separate:

| Question | Signal |
| --- | --- |
| Is this relevant to my skills? | Text relevance over listing titles and tags |
| Can I work from my location? | Explicit work mode and source geography |
| Can I act now? | Stated deadline, shortlist status, and a user-defined next action |

The app does not apply or email on its own. It retains unknown work arrangements as unknown instead of excluding them from the unfiltered view.

## How the ranker works

The model estimates inverse document frequency from the current set of active work listings. Title terms get more weight than category or role-tag terms. After log term-frequency weighting, it normalizes sparse vectors to unit length and ranks by cosine similarity. The intersection of query terms and document terms is displayed, ordered by contribution. A query with no overlap falls back to the regular sort. Filtering and eligibility checks remain separate.

The simulation and regression tests check ordering, evidence, fallback, and exclusion of non-work or inactive examples. There is no labeled relevance dataset, so no precision, recall, or accuracy claim is made. A useful next step is a human-rated test set covering multiple role families, evaluated with Precision@5 and compared with a keyword baseline.

## KPI definitions

| Metric | Definition |
| --- | --- |
| Current shortlist stages | Count of saved records grouped by their current stage, not an event history |
| Applications dated | Saved records with an application date, regardless of current stage |
| Follow-ups due | Non-terminal saved records with a next-action date today or earlier |
| Deadlines soon | Non-terminal saved records with a published deadline within seven days |
| Remote from India | Active work listings classified as remote and explicitly India or worldwide |
| Missing work mode | Active work listings marked unknown divided by total active work listings; excludes competitions and funding |
| Cached work listings | Active work listings retained from currently unavailable feeds |

The SQLite tables exist only while calculating a snapshot. Persistent state is saved as local JSON. No analytics events are sent to a server. Reliable funnel conversion would require deliberately captured stage history; it cannot be recovered from current statuses.

## Tradeoffs

A local-only design keeps a personal shortlist off hosted storage and makes the project easy to run. It also means background refresh depends on the owner's PC. Terms and formats differ by source; the app favors explicitly supported feeds and visible attribution over broad marketplace scraping. A Windows binary smoke test is still required for standalone distribution.
