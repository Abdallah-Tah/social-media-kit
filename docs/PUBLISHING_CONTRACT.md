# SMKit publishing contract

Accepted direction, 2026-09-12:

> SMKit finds important developer changes, verifies them, explains them quickly,
> and gives the reader something useful they can actually build or apply.

## Stage 0: active quarantine

Automatic publication must remain disabled. Collection and local drafting are
allowed. Legacy publisher entry points raise `PublicationHeld` and record
`HELD / PUBLISHING_QUARANTINE` before external publication. No environment
override is provided. This application guard is not a security boundary against
an agent that writes its own HTTP client using the same credentials.

Cron publishing jobs are commented out with backups. Do not restore the old
schedule during development. Corrections/retractions are explicit audited
maintenance operations, not exceptions available to the content generator.

## Required pipeline for relaunch (not implemented by the Stage 0 guard)

COLLECTED → VERIFIED → DRAFTED → CODE_VERIFIED → EDITORIAL_PASSED → PUBLISHED
→ LIVE_VERIFIED → DISTRIBUTED. Every failed gate is HELD with reason codes.
Non-code items require a recorded not-applicable code decision.

- Store event_at, source_published_at, collected_at, article_published_at separately.
  Unknown dates cannot pass a news-freshness gate; never infer an event date from collection.
- Classify claims as primary_source, independent_source, editorial_analysis,
  executed_test; retain claim-to-source mappings and relevant evidence excerpts.
- Personal test/measurement claims require actual execution artifacts.
- Runnable examples require versions, commands, exit status, expected output,
  logs and artifact hashes; prefer real repositories/example archives.
- Reject placeholders, duplicate H1/title, unverifiable numbers, unsupported
  superlatives, incorrect versions, fake recency, broken Markdown/fences and
  generic source labels without URLs. Source availability alone is not fact verification.
- Calculate reading time from final rendered prose; separately weight/exclude code.
- Generate social content only after production URL verification. Bind publication,
  live verification and every distribution attempt to the same content/revision hash.
  Edits invalidate downstream verification. Retries must not duplicate posts.
- Facebook distribution uses concise French copy and targets the configured
  Build With Abdallah Page. Personal-profile timeline automation is out of scope
  because Meta does not expose an official publishing API for it.
- Material corrections require a visible timestamped record and reason; preserve prior revisions.

## Stage 1: repair credibility

Audit 45 days of recent posts; distinguish heuristic review flags from confirmed
errors. Retract materially unreliable content with backups and audit records.
Replace legacy publish-then-check behavior and stale-news fallbacks. Test negative
cases against every publisher, not only the dashboard's preferred route.

## Stage 2: concise relaunch

| Format | Length | Reader gets |
| --- | --- | --- |
| Daily brief | 250–400 words total | Three verified updates and actions |
| Release note | 200–350 words | Change, impact, limitations, source |
| Practical tip | 150–300 words | One problem and working example |
| Focused tutorial | 500–800 words excluding code | One tested outcome |

Start with one daily brief and two tested tutorials weekly, conditional on
passing gates. Add top summary, accurate reading time, source links, real code
artifacts and platform-specific copy. Public relaunch is a separate deliberate
operation after gates and integrations pass acceptance checks.

## Stage 3: two-week pilot

Capture summary_engaged (with explicit engagement definition), scroll 25/50/75/100,
code_copy, source_click, repository_click, download_click, attributable social→article
CTR, and 7/14/30-day returning readers. Do not report 30-day retention from a
two-week observation window. Assess reader behavior before changing length targets.

## Remaining website work

Visible correction records, final-render reading time, layout changes and browser
events need changes to the live site's application, not just SMKit. They are
requirements, not completed features of quarantine.
