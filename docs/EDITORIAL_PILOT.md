# Draft-only editorial pilot — 2026-09-13

The initial deterministic editorial gate is wired into draft_pipeline before
expensive source review and execution. Checks include duplicate body H1/title,
placeholders, unsupported fences/indented code, unsafe markup, superlatives,
non-news recency language, summary/action headings, descriptive source links,
prose word limits and paragraph length. Source support remains a separate model
review; version/numeric correctness is not established by lint.

Passing remains READY_FOR_EDITORIAL_REVIEW, not publication permission. Human
review, comprehensive Markdown rendering validation, final-render reading time,
live verification and distribution are still outstanding. The draft estimate
excludes fenced code and uses 220 prose words/minute; it is not live metadata.

Pilot: state/draft-pilot/dacd1a6e0467407d9b9d98f67dea4d29.
Two short historical prototypes passed automated checks: a 103-word release-date
checklist and a 113-word release-ledger example (excluding code). The Python
example executed on Python 3.11.2. A third negative control was HELD for
STALE_NEWS_EVENT. These are workflow fixtures, not a daily-news quality launch
or full-length tutorial pilot. No content was published.

59 regression checks passed. The first pilot run exposed omission of analysis
rows from reviewer output; explicit required IDs fixed the response contract
without relaxing exact coverage validation. Review models remain fallible.
