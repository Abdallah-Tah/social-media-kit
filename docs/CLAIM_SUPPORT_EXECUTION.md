# Claim support and execution milestone — incomplete

Structural completeness remains READY_FOR_REVIEW, never fact-checked.
Run `python3 scripts/review_claims.py DRAFT --title TITLE --evidence RECORD`.
The separate model-assisted reviewer checks semantic support against freshly
retrieved allowlisted sources, returns exact quotations, checks mapped factual
coverage, and stores source snapshots, evidence, draft and revision hash.
Unsupported claims, unmapped facts and quotes absent from sources are HELD.
CLAIM_REVIEW_PASSED is fallible review evidence, not proof or publish permission.
Draft intake now calls the draft-only pipeline when evidence is structurally
ready. Incomplete records stay held without calling the model. Explicit command:
`python3 scripts/verify_draft_pipeline.py DRAFT --title TITLE --evidence RECORD`.
Every invocation reviews sources anew and executes code anew; saved approvals
are never consumed. It stops at READY_FOR_EDITORIAL_REVIEW. Legacy intake maps
that to HELD / EDITORIAL_REVIEW_REQUIRED so publishers do not proceed.

For each fenced Python block, supply an ordered `code_examples` entry containing
`code_sha256` (SHA256 of exact code including its trailing newline) and
`expected_stdout`. All blocks must be covered; up to five independent stdlib-only
Python examples are supported. Other fence languages and malformed fences hold.
Non-tutorials without fenced code receive an explicit NOT_APPLICABLE decision.
Tutorials without runnable code hold. Indented/inline code coverage is not a
supported tutorial format; editorial review must reject it pending a full parser.

The experimental Python executor pins the existing sandbox image and requests
no networking, non-root execution, read-only filesystem, resource limits and
bounded logs/time. It refuses execution if Docker reports missing memory/PID/CPU
limit support. On 2026-09-13 memory cgroups were enabled and the Pi rebooted.
Docker now reports memory/PID/CPU limits; seven execution checks passed: success,
output mismatch, exception, timeout, actual cgroup settings, blocked network,
and a 400 MiB allocation killed under the 256 MiB limit (exit 137).
This is initial isolation validation, not a complete security audit. Do not
enable it or interpret a sample run as verification of benchmark claims.
Runtime version, output, command, exit status and artifact hashes are recorded
against the full title/body revision. Edits fail REVISION_MISMATCH. This is
example-to-revision binding, NOT semantic validation of performance claims.
executed_test and personal benchmark claims remain HELD until a dedicated
claim-to-measurement verifier exists. No artifact unlocks publication.

Live semantic fixtures on 2026-09-13: correct React 18 release date accepted;
false date, React 19 version substitution and invented 90% improvement held.
Model review remains fallible; these fixtures are not proof of universal accuracy.
