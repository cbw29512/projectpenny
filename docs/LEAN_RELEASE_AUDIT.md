# Lean release audit — 2026-12-02

Scope: pinned green candidate 86b12963c9538b183e0e43555d7ae1be1af8eae0.
No MacBook integration, new business features, production changes, spending,
or removal of history/security boundaries. Baseline CI 46952465792:
828 Python/PostgreSQL plus 162 website tests passed.

## Inventory and findings

PR2 lists 922 changed paths, including 102 migrations, 234 tests, 95 docs,
133 website files, 92 business modules and 49 runtime modules. Subsequent
PR11 consolidates PRs 5–8; PR12 is the current candidate with the credential
boundary correction. This is changed-path inventory, not a full repository
line-by-line review or deployed file count. The compare API truncates at
300 paths and direct clone is unavailable (DNS); exhaustive static scan and
physical host profiling remain outstanding.

| Finding | Decision |
|---|---|
| Legacy deployment/systemd and newer deployment/isolated timers both define inference, bridge and activity | Select one isolated deployment profile after verifying live unit inventory; never enable both. Keep legacy artifacts for controlled rollback until qualified. |
| One scheduler/DB and fenced inference worker already exist | Preserve; no second agent, queue or memory store. Separate authorization/worker scopes are deliberate security boundaries, not redundant agents. |
| Business and member recall have distinct access contracts | Preserve consent and provenance; do not merge stores solely to reduce file count. |
| Older PRs 5–8 already incorporated in PR11 | Do not merge separately. Preserve references until exact-tree reconciliation and owner release approval. |
| Full kiosk projection queried every 2s idle, 1s even when queue blocked | Corrected existing poll policy; idle/blocked 5s, running or eligible queued work 1s. Existing freshness validation and read-only projection retained. |
| Kiosk replaces repeated identical text and constructs currency formatter repeatedly | Avoid identical DOM writes; reuse one formatter. No financial calculation change. |
| Legacy preflight only checks user-scope inference/bridge units | Next targeted correction: inspect fixed current system and legacy user units, flag overlapping enabled/active timers, unknown evidence fails qualification. Reuse existing preflight. |
| Live NucBox process RSS/CPU, DB query plans and service activation state not accessible here | Measure on actual host before changing indexes, connection lifetime, worker frequency, or removing services. Do not invent benchmark results. |

Theoretical kiosk request count (excluding request latency): idle 43,200/day
to 17,280/day (60% fewer); blocked queued 86,400/day to 17,280/day
(80% fewer). Active polling unchanged. This is a request-rate estimate,
not measured CPU, memory, disk or database savings. New idle work may take
up to five seconds plus response latency to appear. Do not change the
existing ten-second snapshot validity contract. No deployed kiosk edit.

## Exit conditions

Qualify exact revised commit, reconcile stacked PRs without double-merging,
run existing read-only preflight and measure system-wide resource use on the
NucBox, rehearse actual upgrade and rollback with all durable records,
verify isolated OS roles and credential isolation, then certify a single
installed release and soak it. The current 990-test baseline is not evidence
for this new commit. Do not enable the candidate or connect a new model yet.

## Readiness preflight correction
Reuse the existing preflight command. The service inventory now reads both
user and system managers, including active and enabled units, even when a
legacy timer is disabled but its service is still running. Count each
service/timer pair as one deployment instance; flag duplicate lane instances
across managers and profiles. Unknown active/enabled Penny units, failed
units and ambiguous installation states require operator review; inaccessible
manager evidence is unavailable, never clean. The legacy unit fields remain
available without duplicate systemctl calls. This is a diagnostic of known
unit names in the invoking user's manager and system manager, not proof of
other users' managers, manual processes, actual resource use or production
certification. Six synthetic inventory tests plus updated preflight regression
require exact-head CI. No service is modified or stopped.

## Archive recovery qualification
Extend the existing isolated upgrade/provisioning rehearsal rather than
create a parallel database setup. Seed an approved business-memory lesson,
a synthetic vault receipt, existing task outcomes and revoked mailbox permit.
CI uses pg_dump/pg_restore from its own PostgreSQL 16 service container to
restore a custom archive into a fresh disposable database. Compare exact
public table rows and sequence positions, mailbox routine privileges and
ownership; exercise restored denial and specific memory/vault/permit facts.
The test refuses non-rehearsal database names and drops only its own clone.
No production backup, real financial transactions, external files, cluster
role recovery, credential restore or model replacement is certified by this
synthetic exercise. Host backup/restore and protected local receipt/artifact
recovery remain required. CI must pass the new exact commit.
