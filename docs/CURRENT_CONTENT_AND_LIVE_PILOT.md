# Current-content and live-verification milestone — 2026-09-13

Four unpublished drafts passed one complete automated pilot run:

- Node.js 26.8.2 release brief
- React 19.3 release brief
- GitHub Copilot Jira/agent-automation brief
- Python event-freshness tutorial; executed with Python 3.11.2

Primary source retrieval, structural evidence, semantic claim review, editorial
lint and applicable code execution ran against each exact revision. Earlier
attempts were retained: the gates held overly broad claims, ambiguous recency
wording, non-verbatim quotations and an inaccessible HTTP 403 source. Because
model review varied across repeated runs, a pass remains evidence for human
review, not objective proof or reusable approval.

The production-page verifier requires HTTPS on the expected public host, HTTP
200 HTML, exact canonical URL, exactly one matching H1, no `noindex`, no known
placeholders/unsafe links, and an exact `smkit-content-hash` meta marker matching
the reviewed title/body revision. It stores an HTML hash and allows distribution
only when every check passes. Its eight offline tests passed. A live negative
test against the withdrawn AOT/JIT URL returned HELD: HTTP 404, missing revision
marker, canonical mismatch and title mismatch.

The website must emit the revision marker before any real article can pass.
Broken-link status checking, browser-render validation, final rendered reading
time and social idempotency are not yet implemented. Publishing cron and every
publisher remain quarantined.
