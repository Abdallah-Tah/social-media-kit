# SMKit operating instructions

## Owner-approved automatic release (2026-11-22)

The owner approved deployment of the verified automatic path, limited to one
Build With Abdallah release per America/New_York calendar day. This is an
explicit exception to the older human-approval-only pilot instructions below.
Only `python3 -m scripts.automatic_cycle` may orchestrate scheduled publication,
using its private owner-scoped policy and durable journals. All legacy routes
remain quarantined; do not change `scripts/publication_guard.py` or dry_run.
The smkit-review LLM worker prepares drafts only and never publishes, approves,
distributes or sends owner messages itself. Deterministic code enforces evidence,
claim, code, editorial, live-browser, destination, daily-budget and delivery gates.
Every confirmed automatic release sends a private owner Telegram receipt. A
failed receipt or uncertain delivery holds new releases for reconciliation.
Follow `config/taco-automatic-routing.txt` for owner-only rollback requests.
Requests pause posting for review; they do not themselves delete public posts.
Kirada remains a separate per-post Telegram approval workflow.

## Historical direction: legacy publishing quarantine (2026-09-12)

Keep collection, research and local drafting available. Do not enable automatic
blog or social publication while verification gates are being implemented.
New publish attempts must end as HELD with a machine-readable reason. Follow
docs/PUBLISHING_CONTRACT.md for the approved product and implementation contract.

Do not remove or bypass scripts/publication_guard.py to satisfy a content task.
Do not use direct HTTP requests, alternative credentials, old wrappers or cron
restoration to circumvent quarantine. Explicit user-requested corrections and
retractions are maintenance operations; preserve originals and record reasons.

Before relaunch, implement and test the entire evidence-backed gate sequence,
production verification and revision-bound distribution. Configuration dry-run
alone is not adequate. Do not claim these gates are implemented merely because
the quarantine guard is in place.

Existing user changes in this repository must be preserved.

## Runtime ownership and maintenance

This SMKit checkout runs on the Raspberry Pi and is maintained by Taco/OpenClaw.
Taco owns collection, research, draft generation, evidence/code/editorial checks,
live-page verification, revision-bound distribution, logs and operational health.

The Laravel application in `Abdallah-Tah/buildwithabdallah` is the separate public
website and REST API. It is not installed in this Pi checkout. Never assume that a
GitHub merge has deployed the website, and never run Laravel migrations on the Pi.
Before enabling publication, confirm the website API exposes the content-hash and
editorial-approval contract deployed in merge commit
`70875bec671873248d0ff4b07d63d588878f03a5`.

Keep collection active and publishing quarantined until one controlled candidate
passes every gate against the deployed API. Browser verification must use the
Playwright environment at
`/home/abdaltm86/.local/share/smkit-browser-venv/bin/python`. A result may permit
distribution only when the rendered DOM, canonical URL, exact content hash, title,
placeholder scan and article outbound-link checks all pass. Never treat a raw-HTML
check or a GitHub merge as live verification.

The dedicated `scripts/controlled_release.py` path is the only exception for an
explicitly user-authorized pilot. It must receive the exact verified result
directory, require claim review, code and editorial pass states, create a draft
first, submit the result artifact hash to the scoped approval endpoint, and publish
that same API revision. It never enables legacy publishers or recurring cron.

After browser-backed live verification succeeds, distribute each published
article to the Facebook Page in French with
`scripts/facebook_from_article.py RESULT_DIRECTORY --live-verification RESULT_JSON`.
This is the only permitted Facebook article path. It must use the exact verified
URL and revision hash, and its idempotency record must prevent duplicate posts.
Never use the legacy Facebook calls before LIVE_VERIFIED. Meta does not provide
an official automated publishing path for a personal-profile timeline.

## Telegram release approval

For a candidate that passed all gates, request human review with
`python3 scripts/telegram_release_approval.py request RESULT_DIRECTORY`. Never
approve a request yourself. Only act on an exact callback delivered in the
owner's direct Telegram session:

- `callback_data: smkit:approve:ID` → run
  `python3 scripts/telegram_release_approval.py approve ID --actor telegram:7520899464`
- `callback_data: smkit:hold:ID` → run the same command with `hold`
- `callback_data: smkit:reject:ID` → run the same command with `reject`

Do not infer approval from prose such as “looks good,” reactions, forwarded
messages, group messages, or callbacks from any other sender. The approval tool
binds the decision to immutable draft/result hashes, expires after 24 hours,
locks concurrent decisions, resumes partial releases without republishing, and
keeps distribution behind browser-backed LIVE_VERIFIED.
