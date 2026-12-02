# Big Brother integration — engineering change log

Append dated entries with exact commit, verified CI result, deployment state,
decisions and next blocker. Do not rewrite failed trials as successes. This
is private engineering evidence, not a public activity feed or a revenue record.

## 2026-11-30 — foundations

- f282916865923dcab27442f27dc7ecb35f80f7db: structured sticker recovery and
  evidence-derived lesson reporting; CI 46490293577 passed.
- a7172be2842fa4733adb5631b6df9e0a8d287d66: deterministic mentor proposal and
  offline response quarantine; CI 46495413376 passed.
- 379cc6c4d19be464a7366fdf7fc7819a310f04cd: Amazon-only equipment inventory.
- c13437bda818fe8f3d2371343e24746dc021e7c4: Maker-attributed first sticker idea,
  fresh launch epoch without destroying engineering or accounting history.
- bffe0d2171612c63df4dd5f1f620eeda6752b409: master launch record linked to MVP;
  CI 46499461294 passed.
- f112087f29343e530c54fe02d5593a4a852b7694: launch audit and shared diagnostic
  vocabulary; CI 46501363316 passed.

## 2026-11-30 — durable assignments

- da5ddd9367d0b16331d85cf3c848e7d13e3a8f7a: immutable assignment/event tables,
  one-shot nonce reservation, receipt quarantine and uncertain-work closure.
  CI 46503839416 ran 729 backend tests; both mentor lifecycle tests passed,
  but the migration numbering test failed. Website job passed.
- c28c6c85bc6dd75c551686bd269bf2c507c2c7cc: rename unpublished migration 100
  to contiguous 097; add concurrent reservation and unsent expiration tests.
  [CI 46507494173](https://github.com/cbw29512/projectpenny/actions/runs/46507494173)
  passed. Separate scoped sticker branch 097–099 still needs renumbering.
- Provisional limits: one active remote assignment, three admissions per
  rolling day, 60–3600 seconds capped at experiment deadline. Local Maker
  confirmation only; no unattended remote dispatcher.

## 2026-11-30 — authenticated communication candidate

- c11fd2f9281b4df73611a3ee9ad78f814c2bbadd: versioned HMAC-SHA256 wire envelopes
  with dedicated 32-byte key, direction separation, exact request digest,
  assignment ID, nonce and deadline. Strict duplicate-key rejection, bounded
  JSON, no arbitrary instructions or permissions. Signing does not establish
  truth or remote execution uniqueness.
- 489a4c1ea1b31342836410e90754e9d0e2e02493: restricted LAN HTTPS client.
  Literal RFC1918 IPv4, fixed POST /v1/mentor/assignment, explicit private CA,
  certificate IP SAN verification, TLS 1.2 minimum, bounded 8192-byte
  response and no redirects, proxy or automatic retries.
- 145f9238e4f98c01054590da164045f8053dd986: offline tests for authentication,
  tampering, cross-request correlation, deadlines, invalid payloads, LAN
  restrictions and mocked HTTP response limits.
- f4e6a88a7d60937db6f633bc6feab9da0c451a15: bounded error logging on connection
  cleanup. Fresh CI required; no real certificate handshake has been tested.

Security decisions: HMAC key shared only by trusted adapters, never given to
a model; separate dedicated TLS trust material. The client is not yet wired
to the durable queue and no server, credential, timer or network listener is
installed. Socket timeouts are not absolute wall-clock deadlines; require
an isolated process supervisor before live execution. A valid signed request
can still be replayed until expiry; the remote receiver MUST atomically
persist assignment identity/nonce and refuse repeat execution before
invoking an agent. Require separately scoped agent credentials, bounded
execution, persistent result retrieval, exact reply correlation, protected
configuration and negative TLS tests. Big Brother must never receive
Penny database credentials, operator access, spending or publication rights.

Next: MacBook-side durable receiver and synthetic end-to-end rehearsal;
then restricted Hermes/OpenClaw adapter after actual version verification,
scoped dispatch integration, independent lesson review and measured competency.
Current transport is a synchronous short-task candidate, not the eventual
long-running research job API. No production changes made.


## 2026-11-30 — durable Big Brother receiver

- Communication baseline 1421993d4e839ed160d2fc496d7dfaee39c7a003:
  CI 46508840601 website passed, backend run superseded/cancelled by new commits;
  combined transport/receiver certification still required.
- c532394e24fbed3c970e621be4b3ac4ad26c8469: separate standard-library SQLite
  receiver storage. Explicit initialization only, absolute owner-only 0700
  directory and 0600 database, no recreation of missing state, FULL synchronous
  transaction, one active reservation enforced by unique partial index,
  immutable request identity, retained history, 4096-record capacity.
- 5c33a24768848bda0fce80d58650cec6c1c50060: authenticate before reservation,
  bind assignment ID, nonce and canonical request digest; only the first
  committed reservation emits executable work to the trusted adapter.
  Identical completed requests return the stored signed reply while valid;
  conflicting nonces/digests fail closed. No agent invocation included.
- a91f335f0753f7154c6181de91712cc0a7c0510c: regression tests for persistent
  response, concurrent claims, duplicate refusal, missing/unsafe storage
  and expiration uncertainty.
- b7b8bc97e5d3a3d6bf56752f382640aedd21d378 and
  4104ba41637fc89a364e0fef52beaeded6771c1c: retain a terminal closure with
  evidence digest after independently confirmed end of uncertain execution.
  Exact closure replay is idempotent, conflicts denied, old work cannot
  reopen. e7583bc35a23e18fb871f1110e7ba476a6bf7345 adds closure tests.

The SQLite store is a candidate for the MacBook, not a deployed service.
Reopening connections in tests is a persistence rehearsal, not a demonstrated
Mac reboot. Its capacity limit is provisional; no silent eviction. Dedicated
OS account, protected ancestor directories, safe backup/restore without
rolling back replay history, clock synchronization, authenticated HTTPS
listener and externally supervised execution remain required. An expired
reservation retains its active slot until explicit local reconciliation;
the NucBox must separately reconcile its own uncertain assignment. No
distributed exactly-once guarantee, automatic resend, remote shell or
commercial permissions. No real Hermes/OpenClaw invocation yet. CI pending.

Next: certify the combined changes, build a bounded HTTPS receiver handler,
then a restricted synthetic executor and actual TLS rehearsal. Verify agent
API/version on delivered hardware before connecting a real agent.


## 2026-11-30 — bounded HTTPS receiver rehearsal

- Receiver baseline 18aa0306edf1208cd9a0be50b6bdc40001e49495: CI
  46509490213 was superseded/cancelled; no full certification claimed.
- 4371cb24e453d6763b24f010316d7425595c8a92: receiver orchestration commits
  reservation before invoking a trusted executor, then persists signed advice
  before replying. Replays return the stored reply without executing again.
  Exceptions and late completion hold the uncertain slot. Executor receives
  only assignment and deadline, not signing key or operator configuration.
- 8984f1f58c06b3b7a4a7a0727179f947fd4c2235: fixed HTTPS POST handler, exact
  configured IPv4 peer, TLS socket required, bounded Content-Length, no
  transfer/content encoding, redirects, arbitrary routes or request logging.
  No listener startup or live executor provided.
- 1c1bf44afeb3f4b4aa5e8e624dc3deafe4f84ec5: authenticate before expiration
  maintenance, so invalid traffic cannot mutate receiver state.
- 4e24180ad277dd11d6e649621483481717cb9e79: synthetic executor regression
  tests cover committed reservation, cached receipt, failed execution,
  deadline crossings and unauthenticated request refusal.
- 721c2fe863ad52110ecefb7b317e07dd39c3e4e3: ephemeral loopback TLS test suite,
  using OpenSSL-generated test certificates and the actual HTTPS client and
  handler. Tests cover roundtrip, exact replay, certificate IP SAN mismatch,
  wrong HMAC key, invalid route and oversized body. The loopback fixture alone
  patches the client's LAN restriction. OpenSSL availability is checked;
  actual hardware and CI results are pending.

Decisions: a synthetic executor is strictly a test fixture, never a substitute
for Penny's actual work or a business milestone. The handler is not a
production web server. The socket timeout is not a wall-clock execution bound;
require dedicated OS identity, firewall, restricted TLS listener with handshake
limits, external process supervision, validated local agent profile, durable
remote execution reconciliation and scoped NucBox dispatch before installation.
The eventual long-running research path must be separately designed and must
not turn a synchronous HTTPS timeout into automatic redispatch.

Next: certify the combined receiver/transport changes before adding further
features. Then connect the NucBox reservation/receipt path to a separately
scoped supervised dispatcher, and verify the exact Hermes/OpenClaw interface
on the delivered MacBook. No deployment or actual model invocation performed.


## 2026-11-30 — queue-to-transport integration

- Combined receiver/transport baseline 2491e87467b18adb1563af7e920b195c6a7dc05c
  passed [CI 46510486478](https://github.com/cbw29512/projectpenny/actions/runs/46510486478):
  750 backend tests and website job succeeded. Actual ephemeral loopback TLS
  roundtrip and duplicate replay ran successfully; certificate mismatch,
  authentication refusal, wrong route and oversized body tests also passed.
  This is a synthetic local rehearsal, not actual Mac hardware evidence.
- f2865e8ef073bde2050809c50062e78555f172fd: trusted explicit dispatch joins
  committed reservation to one transport exchange and quarantined receipt.
  Rechecks evidence, scheduler gates, nonce and deadline just before I/O;
  does not hold database transaction during remote execution. Failed or
  ambiguous exchange remains uncertain. No replay dispatch.
- 4e7347ea6f32ff7cf8eeded8d74f5635f4002c42 and
  647d193cd16776ba1a03a1e0a25535e6faa4e2da: supervised transport child with
  fixed module entry, bounded stdin/reply, minimized environment, no DSN
  or credentials in command arguments. Default 45-second budget, bounded
  by assignment deadline and 120-second maximum. Child authenticates reply;
  parent validates its shape. Timeout does not establish remote cancellation.
- 62c9b7e2c8dd9ea7d366cf02176f9fac4c845705: explicit HTTPS dispatch validates
  endpoint profile before reservation. No operator CLI or unattended runtime.
- d363aeeb718369332f051a8fd1100d41dffb91e9: integration fixture drives genuine
  PostgreSQL assignment history through signed envelopes, SQLite receiver,
  synthetic executor and quarantined receipt without network; tests replay,
  transport failure and pre-I/O gate refusal.
- 04bc3d7f4eda42fe6d5829873d62ce287d21a700: supervised child regression tests
  verify timeout, private input, invalid endpoint and reply refusal. Fresh
  combined CI pending.

Limits/decisions: subprocess environment minimization is not OS sandboxing;
the trusted child still runs under the caller's OS identity. No production
operator DSN is passed to the child, but a separately provisioned least
privilege dispatch role, protected configuration and isolated OS identities
remain required. Gate recheck narrows but cannot eliminate the gap before
external I/O; pause cannot revoke work already sent. The receiver/executor
requires its own bounded process supervision and independent stop evidence.
No live network deployment, actual agent use, production DB change or
commercial action was performed.

Next: certify this slice; establish separate scoped runtime authority and
safe protected configuration before live dispatch. In parallel, build the
evidence-bound independent mentor lesson review and competency fixture,
without claiming approved memory or learning before verification.


## 2026-11-30 — independent mentor lesson trial

- Dispatcher baseline 3518a1a3f78a78f2c6719e4623b4ad59f36d6e38:
  [CI 46512706134](https://github.com/cbw29512/projectpenny/actions/runs/46512706134)
  passed all 755 backend tests and the website job. The integrated fixture
  used actual database and signed receiver contracts with synthetic advice.
- 8d46b1ab4579d812e45726d8f6399a80fd9e709b: contiguous migration 098 adds
  append-only trial registration and observation, exact advice/review hashes
  and recovery task identity. No automatic recall or runtime grants.
- b78d794b7ae8e212aeacc8d4616b5b8f5e646b9c: trusted local preview and
  independent Maker review of exact quarantined advice, mapping it only to
  the existing fixed single-phrase schema procedure. Register before local
  recovery is requested; collect actual existing validator outcome and its
  result digest after recovery. Preserve failure as well as success. No
  generated code execution or arbitrary prompt modification.
- d9f9aad670d3dcc886c3d81a8867dd409f765cb5: database integration tests for
  exact review, conflicting evidence, denial, successful and failed recovery,
  immutability, no retrospective registration and no memory approval.
  New CI pending. All fixture outputs are synthetic.

This is a prospective observation, not proof that the mentor caused a
performance gain. The schema_passed field represents the existing composite
recovery validator (structure and minimum quality), not trademark clearance,
commercial review, or standalone schema conformance. The procedure already
exists in the code; no new learning is claimed merely because the mentor
suggests it. The reviewer's evidence hash establishes byte integrity, not
truth or independent reviewer identity. No approved business memory is
created. Next: preregistered held-out comparative benchmark and independent
review of measured results before integrating the existing revocable memory
approval/recall boundary. Preserve production quotas; test fixture aging is
not a live workaround. Separate scoped sticker branch must be renumbered
after 098 (currently 099–101 if no further migrations intervene) before
integration. No production database, service, agent, or commercial changes.


## 2026-11-30 — comparative competency evidence foundation

- Independent lesson trial baseline 20df7cb10d5192f5f81f39b1272a87e65f2872fb:
  [CI 46514985499](https://github.com/cbw29512/projectpenny/actions/runs/46514985499)
  passed all 758 backend tests and website CI, including successful and failed
  recovery observations and refusal of retrospective registration.
- 5f1e774e6d9d1b1fc903eeb8c9ce2b90b01772a4 and
  2fc064090143071d33533fda2efdad86d32a5570: versioned sticker competency
  fixture, three practice topics and three separate retention topics. Baseline
  covers all six, assisted covers practice, retention covers the separate
  block. Identical per-topic instructions with a fixed self-check reminder
  added for treatment; existing composite validator scores exact outputs.
  Record returned output hashes, elapsed milliseconds and execution failure
  categories. No free-form generated procedure is executed.
- 3c79a6563d85b431b91c79e4f58ebe959a020aef: contiguous migration 099 adds
  immutable benchmark registration and phase evidence, tied to reviewed trial.
- 689e5feb41f54af1991ced5bb3e8e50c9777ace6: trusted local benchmark intake
  requires reviewed configuration and manifest hashes, ordered complete
  phases, exact replay and matching suite/configuration; compares practice
  and retention separately. Outputs scored by existing validator, not model
  self-reported pass counts. No model call or automatic approval.
- 252a8e96ce9ddc70001936fbf7ae5bdfc4427a7f: tests for comparable prompt
  requirements, separate topic blocks, failure counts, incomplete evidence,
  configuration mismatch, ordered intake and immutable history. CI pending.

Interpretation: this is a small, public-in-repository synthetic fixture,
not a secret held-out dataset, a live mentor intervention or a general
intelligence benchmark. Retention topics are distinct from practice topics
but were also presented in baseline; use fresh isolated model contexts.
The treatment is a fixed existing procedure reminder, not dynamically
generated mentor text or proof of memory recall. Fixture does not score
topic relevance or comprehensive commercial originality. Evidence intake
does not prove that external execution occurred as stated; configuration and
manifest hashes must be independently checked against retained raw logs.
Registration fixes the intended conditions before recording phases, not
proof that the model has not seen prior outputs. No hardware performance or
learning gain has been measured.

Next: certify this slice; implement a controlled local runner with exact
model digest/configuration, monotonic timing, fresh sessions, output capture,
matched seeds and independent evidence review; expand private randomized
holdout cases and topic-level rubric; then integrate revocable memory recall
and measure actual post-lesson performance. Do not bypass scheduler gates
or quotas. Separate scoped sticker migrations must be renumbered after 099.
No production services, model invocations or memory approvals performed.


## 2026-11-30 — scheduler-backed competency runner

- Benchmark evidence baseline c23bc30d4272f3b88a1d94e5649ebcc0a9ca9e4d:
  [CI 46519078982](https://github.com/cbw29512/projectpenny/actions/runs/46519078982)
  passed 762 backend tests and website CI, including ordered phase evidence.
- 87ef88fee012efeb481db6e7f6db77fa3a56130e: contiguous migration 100 adds
  immutable links from preregistered benchmark cases to normal work tasks.
- 95e59a1f328692e62ac409f12eaa41dda0795899: score unexecuted expired/canceled
  tasks as not_run with zero compute time; accept existing scheduler lease
  duration bound instead of inventing subsecond timing.
- 454d54ef1de7aca9405f43bf0b593656ef6e9235: share atomic phase persistence;
  forbid manual evidence import once a scheduled case exists.
- 231299b05c32f1a6fbf485a837c34e962f1204f3: explicit one-case admission through
  existing scheduler, exact prompt/hash and task identity, normal pause/rest/
  capacity gates, one active benchmark case globally, 12 admissions per rolling
  day, one-hour task deadline. No direct invocation, second queue, timer or
  automatic retry. Collect complete phase from terminal task outcomes under
  scheduler lock; no model self-scoring, no raw external substitution.
- 2ad1d1cab4a1a5936eee6a817572b7ea6322d62b: all 12 cases exercised through
  real disposable PostgreSQL scheduler/inference path using mock outputs;
  phase order, duplicate replay, active case, manual substitution, pause,
  reviewer/configuration mismatch and no memory recall tested.
- fef6538aa88827153a780c6a0aed7863147af5cc: report distinguishes scheduler
  evidence from reviewed import and labels one-second timing resolution.

Engineering decisions: 12/day cap permits one complete initial suite, but
normal scheduler limits still apply. Explicit operator admissions only.
A queued case can expire or be canceled; it remains part of the measured
failure record and cannot be silently replaced. Compute seconds are the
existing scheduler wall-time proxy, not monotonic inference latency, tokens
per second, GPU utilization or electricity usage. No fabricated precision.
The configuration hash is still a reviewed declaration, not a verified
model digest; the runner uses whichever certified local worker is installed.
Before drawing a performance conclusion, freeze model/revision and generation
settings, independently capture the actual model digest/version, verify
fresh sessions and keep the underlying logs. The fixed procedure reminder
is not yet permanent memory recall or evidence of real mentor learning.
New CI pending. Production migration, local model execution and MacBook
integration have not occurred. Separate scoped sticker migrations need
renumbering after 100. Next: independently verified configuration capture,
repeatable private holdout suite and reviewed memory integration.


## 2026-11-30 — expiration recovery and independent competency review

- Scheduler runner baseline 260756caa18d49403e36ed5bfc946cf8af598e84:
  [CI 46522022538](https://github.com/cbw29512/projectpenny/actions/runs/46522022538)
  passed all 764 backend tests and website CI. The twelve-case scheduler
  fixture passed using synthetic model outputs.
- ddc0d12193f0c24f89c2d4074d0f15b973832240: fix expired queued benchmark
  work blocking admission of another case. Reuse normal scheduler expiration
  under its transaction lock before capacity checks and collection; do not
  recover or steal a running lease.
- 0aec909ade6b0d12f03a2db7c679b00f8509f2fc: regression test for expired queued
  case, zero compute time, next-case admission and exact replay.
- 1cad47d9b2440f7a27b9c3ac02ac3bfb5a37a840: contiguous migration 101 adds an
  immutable independent competency review with report/evidence hashes,
  reviewer identity, size, verdict and timestamp.
- d6fd77e310c24e744800ad174e5d5a18e2160a17: share report projection within
  scheduler transaction; no separate report-to-review race.
- e8061bc43ca32832ce86be0b4896b758d5f24056: review exact benchmark and recovery
  evidence; require explicit confirmation and independently inspected evidence.
  Provisional candidate threshold: observed successful recovery, complete
  scheduler-derived suite, all three retention cases correct and better than
  matched baseline, no practice regression and no treatment execution errors.
  Imported results cannot qualify. Preserve rejected verdicts, exact replay
  and conflicting-evidence refusal. No memory approved or created.
- c1dd1a251e417b29e92970c83f0b93411b6efee3: integration regressions for
  eligible scheduler results, stale digest, reviewer denial, immutable
  history and imported evidence refusal. Fresh CI pending.

The review is an operator attestation, not automatic verification of
actual model identity or causality. Thresholds are conservative initial
engineering defaults for Maker review, not proof of general intelligence.
Synthetic test evidence cannot serve as a live review. Next: verify actual
model digest/configuration on the installed runtime; add evidence-bound
candidate staging through existing revocable memory review, with a separate
recall benchmark. Reconcile separate sticker branch migrations after 101.
No production services, live inference or approved memory changed.


## 2026-11-30 — learning from mistakes

- Competency review baseline 61f2525d8e9ca32f5398980bb240595704b38f02:
  [CI 46523380669](https://github.com/cbw29512/projectpenny/actions/runs/46523380669)
  passed 767 backend tests and website CI, including expiration recovery and
  exact independent review.
- e43f2afe8369a443f476b475995912ec7d25dae0 and 4c0b3b2dbbfbeee127e5d6d4b35ff09696931949:
  contiguous migration 102 links immutable learning requests to source trial,
  evidence hash, expected memory kind, exact scheduled task and reviewer.
- 8df721b163b1bdc74978cd5ce57195a569f8356e: generate bounded learning briefs
  from observed failed recovery or independently reviewed scheduler
  competency evidence. Failed recovery does not require a successful
  benchmark. Preserve observed failure, limited scope and a testable next
  step; do not invent causes or claim that an unsuccessful trial proves an
  approach impossible. Imported scores cannot qualify.
- debd18c280d675b3d557cee1c27812368bd068dd and e87bb16b5acbc796f8af79175323a0b2d6cf099e:
  route these briefs into existing memory-review tasks, normal scheduler
  limits and quarantine. One request per assignment/basis, one active
  mentor learning task globally and three admissions per rolling day.
- 0d7d195fcddc6c4c7dd88cd73ff78d92c547d4be: existing approval boundary now
  checks mentor linkage, expected kind and matching reviewer. A model cannot
  relabel a failure as an approved lesson. Explicit review of exact content,
  evidence and retention is still required; no automatic approval.
- ac15577357c9c8cd697cdf17a1ec0e01c1ef5042: regression fixtures for negative
  lesson admission, quarantine, wrong reviewer/kind refusal, existing scoped
  memory recall and revocation. bf6972760cf93fae64c567ac2443aae84ee00edf adds
  reviewed positive candidate and imported evidence refusal coverage.

Policy: learn from failures as well as successes. Retain exact historical
observations and distinguish failure evidence from a hypothesis about its
cause. Do not blindly retry the same approach; propose changed conditions
or a test justified by new evidence. This is a bounded recall mechanism,
not a general automatic ban on previously failed strategies. Relevance-
ranked recall is available only to explicitly authorized internal tasks;
expired or revoked knowledge is excluded. Permanent historical evidence
does not mean permanent authority: existing memory retention limit is
365 days. No new permissions, business action, live model run, or automatic
approval. New CI pending; fixtures are not real model learning. Separate
sticker branch migrations must be renumbered after 102. Next: capture exact
live model identity/configuration and measure actual recall effectiveness
with fresh independent cases; reconcile branch/deployment blockers.


## 2026-11-30 — Maker reaffirmation: learning is the central premise

- Failure-learning baseline 095fe56bf359c61027fc8fc3aeae7416322fe7aa:
  [CI 46525961081](https://github.com/cbw29512/projectpenny/actions/runs/46525961081)
  passed 769 backend tests and website CI, including failure candidate
  approval, relevant scoped recall, revocation and wrong-kind refusal.
- 71f26c9f0130c4243e279e7c6a1f6479454b6629: Maker-reaffirmed central
  continuous-improvement premise in CONTINUOUS_IMPROVEMENT.md.
- 9507e0a56e0629144077383d608d9cf06ba942ba: explicit actual learning,
  failure retention, justified retest, independent recall and upgrade
  continuity acceptance gates in MVP.md.
- 9c91bfd8f3fb2b7f07f8458f9938e67c45b5be0f: master launch record reflects
  central premise and certified learning baseline.

These documentation changes do not change the pinned identity, runtime
authority, production state or permissions. No actual model improvement
has yet been established. Next implementation priority is evidence-bound
changed-approach/retest admission and actual recall measurement, followed
by the scoped deployment and hardware certification gates.


## 2026-11-30 — prevent unchanged business retries

- Documentation baseline 6c5f6d8030c9e82cc116831e4901ec26d93fc109 passed
  [CI 46527405383](https://github.com/cbw29512/projectpenny/actions/runs/46527405383).
- c7eb7994a610753cc42248f572c0ccf93a33fd9b: deterministic same-family
  comparison of measured missed hypotheses and a trusted read-only
  diagnostic of the matching opportunity and actual count/target.
- 48cc63b56c39fbe823ad5cd635e7ce169b15cc58: enforce the check before new
  follow-up promotion under the existing scheduler transaction. Preserve
  exact historical replay, source evidence and quarantined candidate.
- b6f2310f593e24afd77486bbb165fcd03a3e23a4: avoid coupling business promotion
  to mentor/sticker modules.
- 4a41ca436de40917c206f948e01f2e05438f1815: disposable database regressions
  for unchanged hypothesis with cosmetic title, target and duration changes,
  wrong reviewer, changed hypothesis and unrelated successful/unmeasured
  family. Existing changed-hypothesis follow-up regression remains required.
- 9a1b0698a5ee63251913e9fdd5bb3c8987ecc44a: update central improvement
  contract with enforced scope and explicit limitations.

Decision: conservative exact normalized hypothesis guard within category,
metric and registered business family only. No claim of semantic novelty,
global duplicate detection or causality. Same hypothesis retest on new
evidence requires a future explicit, independently reviewed exception
route; different evidence bytes alone are not proof. Refused promotion
does not automatically discard a candidate. No schema migration, policy
authority change or production deployment in this slice. New CI pending.
Next: certify repeat guard; implement explicit evidence-bound retest and
recall evaluation, then reconcile scoped branch and actual deployment gates.


## 2026-12-02 — scoped sticker integration candidate

- Port the 15 added scoped sticker files from 237394a5075450c52922081b6a8f15f0f596d4d9 onto the certified core 2faeac25eeae6bf5248b6bc9be4df144054bd5a8.
- Renumber only the unreleased sticker migrations 097–099 to 103–105; preserve mentor migrations 097–102. Preserve existing ticket payload validation, Guardian, quotas, permit revocation and separate NOLOGIN roles.
- Retain core CI push configuration and include stacked PRs targeting the core branch. Permit only DSN configuration for the two sticker executors.
- Existing disposable PostgreSQL role/provisioning regressions must run against the integrated schema. No production database migration, live role provisioning, unattended operation, publishing or spending authorized. The scope does not implement schema-recovery executor support or measured learning. Integrated CI and review remain required before merge.
