# Big Brother / Little Brother — local mentoring contract

Maker direction: Penny remains one CEO and one durable business identity.
Little Brother runs on the existing NucBox; Big Brother is a separately running
Hermes or OpenClaw agent on the planned 64 GB M1 Max MacBook. Big Brother handles
research, difficult engineering, visual analysis and mentoring. Little Brother
handles routine work and applies verified reusable procedures. Neither model
receives authority to approve memory, spend, publish or change policy.

## First slice: evidence-bound mentor assignment

Use the existing private sticker failure report as a concrete competency case.
The typed request contains only a version, deterministic assignment ID, parent,
experiment and failed task IDs, exact result and parent hashes, known diagnostic
codes and fixed objective. Never include raw model output, member records,
credentials, local paths, URLs or arbitrary instructions. The input must be
reconstructed by trusted local code from durable history, not accepted directly
from a model or community request. No new general-purpose agent tools.

Routing: routine tasks stay local. The specific observed terminal schema failure
is eligible for a mentor assignment when Big Brother is available; otherwise
defer without losing evidence. Do not escalate a recovered or queued/running
assignment. Deterministic ID is SHA-256 of canonical versioned input; repeated
reads are the same proposal, not a new dispatch.

Response: matching assignment ID, bounded proposed procedure and bounded test
proposal. The result is untrusted quarantined advice, never executable code,
approved memory or a verified lesson. Independent tests and Maker evidence
review remain required before existing memory approval. No autonomous training,
weight changes or claims of actual improvement without comparative measurements.

## Definition of done

- [ ] Pure contract: exact keys, fixed objective, UUID/hash validation, bounded
  diagnostic vocabulary, deterministic identity, fail closed on invalid input.
- [ ] Simulated request/response, no networking, credentials or database changes.
- [ ] Durable assignment state and exact replay; one bounded remote job at a time,
  existing pause/rest/permit gates; lost receipt enters uncertain state.
- [ ] Authenticated encrypted LAN adapter, scoped remote profile, no public listener,
  no payment or unrestricted shell credentials, explicit research source evidence.
- [ ] Measured local vs mentor-assisted competency and held-out validation of
  reviewed lessons; no automatic promotion into permanent memory.
- [ ] Actual MacBook model/agent compatibility, restart and offline rehearsal.
- [ ] Existing NucBox business-cycle and launch gates remain mandatory.

This contract does not authorize a new production service or remote tool access.
Research/publishing/coloring-book pipelines are later capabilities, not verified
revenue opportunities. Start with the real schema failure, not a second scheduler.


## Durable assignment candidate (migration 097)

The first persisted route is still the exact sticker schema failure. Trusted
local Maker-confirmed admission reconstructs the private report under the
existing scheduler lock, checks active experiment, pause/rest/inference gates,
and stores one immutable assignment per failed task. Provisional limits: one
globally active remote assignment, three admissions per rolling day, requested
deadline 60–3600 seconds capped at the experiment deadline. These are engineering
defaults for review, not standing permission or evidence of throughput.

State transitions: queued -> reserved -> completed (quarantined advice), or
queued -> canceled, or reserved -> uncertain -> canceled. A reservation
commits a fresh nonce before returning the dispatch envelope exactly once.
Repeated reserve never emits the nonce/payload. On later operator operations
an expired queued job is canceled and an expired reservation becomes uncertain;
uncertain work blocks new remote admissions until the Maker confirms inspected
evidence that execution ended. Late receipts are not automatically accepted.
The retained SHA-256 binds evidence bytes, not their truth. No retry of the
same failed task, automatic permit renewal, or self-approved memory.

Current functions are trusted local operator candidates only, not a remote
endpoint or authenticated receipt mechanism. Existing local inference may
continue independently; pause/rest prevents new reservations but cannot stop
a remote job already executing. A future restricted transport must recheck
dispatch authority, implement authenticated remote correlation and enforce
remote tool/deadline limits. Separate scoped database privileges, actual
restart and concurrency tests, durable receipt recovery, and independent
lesson review are required before deployment. No autonomous worker is installed.
The contiguous migration requirement is enforced by the existing test suite.
The unpublished mentor migration is now 097; renumber the separate scoped
sticker cycle branch's 097–099 migrations to 098–100 before integration and
revalidate all deployment scripts and grants. Neither schema is deployed.
CI run 46503839416 passed both mentor lifecycle tests but failed the migration
numbering regression. The numbering correction requires fresh certification.

Regression cases: exact replay, foreign reviewer, paused dispatch, wrong nonce,
conflicting response, immutable event history, timeout/uncertainty and reviewed
closure. Synthetic receipts do not establish actual MacBook communication.
CI pending on this new slice.
