# Evidence and freshness milestone

Local draft intake is integrated into OpenClaw's save_article tool and the
legacy news/tutorial scripts. Each saved revision gets an evidence JSON and a
result JSON. Missing metadata is explicitly unknown, not inferred from today.
Legacy writers stop before image generation/publication when intake is HELD.
The unconditional publication quarantine remains in place.

Run `python3 scripts/verify_draft.py content/drafts/ARTICLE.md --title TITLE --type news`
to create/recheck a revision sidecar. Exit 2 means HELD. Populate the evidence
sidecar with real metadata and use `--evidence PATH` for a review check.

The record includes event_at, source_published_at, collected_at,
article_published_at, and a title/body hash. Sources have IDs, actual HTTPS URLs,
publication dates and excerpts. Claims include their exact text from the draft,
classification and source IDs. Timestamps must include a timezone.

News older than 72 hours, unknown event dates, future/invalid timestamps,
placeholder URLs, absent excerpts, broken claim mappings, revision mismatches,
and unsupported personal execution claims are HELD with machine-readable codes.
Tutorials can cover older events; recency claims still require review.

READY_FOR_REVIEW means the record is structurally traceable. It does not mean
VERIFIED, does not authorize publication, and does not prove source independence,
claim entailment, exhaustive factual-claim coverage or code execution. Those are
the next reviewer/executor gates. Executed-test claims remain HELD until a trusted
execution-artifact verifier exists. No model can self-attest successful execution
by placing a file path in the record.

Tests: `python3 tests/test_evidence_freshness_standalone.py`.
