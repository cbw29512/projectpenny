# Launch readiness audit — 2026-11-30

Scope: reviewed the current integration branch, mentor/recovery/lesson
implementations, local configuration boundary, launch and affiliate documents,
and exact CI history. This is not a full security penetration test, live server
inspection, MacBook benchmark, external market research or revenue audit.

## Verified baseline

Commit bffe0d2171612c63df4dd5f1f620eeda6752b409 passed both backend and
website jobs in [CI 46499461294](https://github.com/cbw29512/projectpenny/actions/runs/46499461294).
Existing production deployment is not established by that CI result.

## Findings and improvements

| Priority | Finding | Required closure evidence |
|---|---|---|
| P0 | Mentor proposal has deterministic identity but no durable remote assignment state, admission permit, receipt or restart reconciliation. Availability is a caller-supplied boolean, not a health check. | One scoped remote assignment in flight; atomic admission; exact replay; crash/reconnect tests; uncertain remote execution never blindly retried. |
| P0 | Protocol fixture accepts bounded advice text; it is not a transport authentication or semantic validation mechanism. | Authenticated encrypted LAN adapter, pinned profile and restricted tools, exact request/response correlation, bounded parsing, revoked permission checks and negative tests. No shared broad operator or gateway credential. |
| P0 | Mentor assistance is not yet approved reusable knowledge. | Provenance-bound lesson candidates, independent validation, existing review/recall rules, comparable held-out local-only versus assisted versus post-lesson performance. |
| P0 | Existing NucBox operational certification is incomplete; MacBook delivery is unconfirmed. | Actual pinned-release rehearsal, model benchmarks, restart recovery, reviewed business experiment, separately authorized soak and Maker acceptance. |
| P1 | Historical lesson projection depends on currently valid source lineage and is not an independently archived immutable lesson. Revocation can intentionally remove the projection. | Preserve sanitized historical facts separately from current eligibility; never let archival evidence restore revoked authority. |
| P1 | Current routing only proposes mentoring before a local schema recovery exists; other failures, research, coding and art are not routed. | Explicit per-capability policies; independent admission, bounded scope and evidence; do not add general-purpose execution before P0 closure. |
| P1 | Day One reset is narrative only; no archive/restore or epoch implementation. | Protected verified backup and restore, explicit launch epoch and scoped metrics, reconciled financial opening, no destructive reset. |
| P1 | Product and affiliate revenue readiness is unproven. | Real research with traceable sources, one original independently reviewed sticker product, approved Amazon tracking links/site registration and disclosures, actual settled commissions and refunds reconciled. No invented sales. |
| P2 | Documentary evidence checklist is manual. | Append-only private milestone records, sanitized approved publication projections and no raw secrets/member data. |
| P2 | Coloring book production is still a candidate business line. | Research and license review; limited private prototype; page-level visual/technical QA; cost and demand evidence before promotion. |

## Small audit corrections committed

- Structured recovery envelope rejects duplicate JSON keys, repeated or
  noncanonical error codes, unknown codes, identical parent/failed IDs and
  quality-only complaints.
- Recovery admission and mentor proposals share one diagnostic vocabulary.
  Invalid title and response size are now recognized as structural failure
  categories; existing exact lineage, authority and quota checks remain.
- New tests cover malformed envelopes and connect the real database fixture's
  failed result digest to the mentor proposal, offline deferral, reviewer denial,
  quarantined synthetic advice and duplicate-local-recovery suppression.

Code/test tip e514b69e2b31be5682dce0b9c01a916c04199b32; fresh CI required.
No deployment, network change, commercial release, data deletion or actual
external research performed.

## Priority order

Finish the durable bounded mentor assignment foundation before adding generic
agent connectivity. Treat MacBook arrival as a hardware rehearsal opportunity,
not authorization for production activation. Keep NucBox private business-cycle
certification in parallel; avoid a second scheduler or an unbounded retry loop.
Measure improvement with identical held-out tasks and retain model/version,
success and failure counts, latency, escalation frequency and resource use.
A model's own confidence is not a success metric.

Amazon-only build guides and the documentary remain useful launch assets,
but do not delay the first measured local business cycle to build content
pages. See [master launch record](MASTER_LAUNCH_RECORD.md).
