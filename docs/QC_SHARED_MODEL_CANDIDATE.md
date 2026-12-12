# Shared MacBook model — qualification candidate

Status: selected qualification architecture; sequential feasibility demonstrated on 2026-12-05. Production is not commissioned.

**Current owner-directed target (2026-12-09):** See [department specialization](profiles/SPECIALIZATION.md). Penny and independent QC run on MacBook; Research runs on NucBox. The historical shared-model measurements below inform, but do not qualify, this target. Shared versus separate MacBook model selection requires current evidence. Independent reviewer permissions, checks and exact receipts remain mandatory. No reviewer or migration is commissioned by this document.

**Historical scope decision (2026-12-05):** Penny and QC use the shared MacBook `penny:latest` brain. NucBox AI is outside Project Penny. NucBox may host read-only monitoring and storage; neither local inference nor a NucBox AI reviewer is a prerequisite. Preserve its unrelated services. Historical distributed-inference work is retained but not commissioned. Independent deterministic evidence and reviewer isolation remain required; the execution host is not yet selected or qualified.


## Observed baseline

- MacBook Ollama 0.40.19, penny:latest, Qwen3.8 27.3B Q8_0, short model
  ID f59c825126dd, active context 131072, reported loaded size 37 GB, 100% GPU.
- Separate Hermes qc profile, local chat-completions endpoint, medium
  reasoning, 0/26 CLI toolsets enabled, no scheduled jobs.
- QC gateway parked initially; chat timed out without sending a message.
  Unparking QC via the existing multiplexer restored the connection.
  Penny remained operational; no Ollama restart or model change.
- Identity smoke: 12 seconds, zero tool calls. Grouped five-case manual
  smoke: 113 seconds, zero tool calls, all expected decisions returned.
  Free-form formatting and earnings-versus-profit reasoning need improvement.
- Post-smoke: same single resident model, zero swap and swap I/O, memory_pressure
  free percentage 39% (not literal free RAM), wired pages 2420263 of 16 KiB.
  Earlier observation: 95%, wired pages 102928. No causal attribution or
  concurrency guarantee follows from these two samples.

Evidence: PR #25 comments 7434550320 and 7434560134.
The smoke used actual Hermes profile instructions, not the native adapter.
No full model qualification, independent execution or automatic review passed.

## Responsibilities and trust

Penny retains the current Q8 model/context and producer identity. The qc
profile is a distinct reviewer candidate on the same host. Shared weights
increase correlated-error risk; separate profiles do not establish OS isolation.
Never treat a profile name, model-generated identity, or a valid JSON answer
as independent authentication. A separately authenticated, restricted deterministic runner must execute approved checks; its host is not yet selected. NucBox provides display and artifact storage only in the selected scope. The distributed NucBox inference proxy is historical, not an active fallback.

Reuse review request, approved criterion partition, semantic observation,
execution records, artifact hashes and final gate. Native local inspection
and Hermes-profile inspection are separate qualification tracks. A profile
answer cannot be inserted into the final gate as if it carried authenticated
native adapter identity, token accounting and provenance. Production requires
a trusted wrapper with exact run/revision binding and an authorized narrow
transition capability. Do not enable the general terminal/file/Kanban
toolsets merely to make the handoff work.

## Qualification order

1. Preserve the installed qualification identity; stage the versioned
   QC_QUALIFICATION_SOUL.md candidate. Back up and explicitly install only
   after checking effective profile configuration. Fresh session required.
2. Test the actual QC profile's structured final answer with the public
   semantic cases and strict offline scorer; no labels in prompts.
3. Run the native semantic diagnostic separately with the exact full resident
   digest, 131072 context and explicit reasoning selection. Use the default
   setting (omit think) initially, not an unverified boolean override.
   Verify pre/post residency. This is not a Hermes profile examination.
4. Compare representative unseen deliverables and paired defects; independently
   adjudicate explanation accuracy. No promotion from five cases or public
   fixtures alone. Record exact settings, instructions and revision.
5. Measure shared-model behavior under normal Penny activity, then controlled
   concurrent requests and creative workload. Collect baseline, during-load
   and recovery samples of memory pressure, swap, model residency, latency,
   errors and workload completion. Stop the diagnostic if service health
   degrades, swap grows, or model residency/context changes. No deliberate
   model loads, restarts or cache changes during this test.
6. Qualify a trusted deterministic check runner (no NucBox AI dependency), restricted artifact access, exact
   contract resolver, authenticated review identity and Hermes transitions.
   Verify restart/rework and independent completion before commissioning.

No new scheduler. No existing production service changes. A successful shared
model trial can simplify inference networking; it cannot remove the need
for an authenticated independent check transport and evidence provenance.
Dashboard signals must report the actual reviewer and check-runner state,
not generic model residency or the existence of a Hermes profile.

## Native shared MacBook resource admission candidate

The existing Hermes business-board dispatcher reserves one shared slot for
`penny` and `qc`, including active claims not yet started. Eligible local
review work reserves the slot ahead of new local production. Native global
capacity and memory-pressure checks still apply. Research on NucBox is not
charged to this local slot. A deferred card remains unclaimed, with no
failure or retry charge. Both roles share one persistent, private flock
under the existing service-account policy root; the native gateway holds it
through the complete local worker turn, including retries and review.
The dispatcher also observes the lock after a card transitions but its worker
is still executing. The OS releases a lock when its process exits. Do not
delete or replace the lock inode. Unsafe/missing policy storage fails closed.
An unexpected after-claim collision refuses the turn; native recovery retains
authority. This is cooperative native-worker admission, not a general Ollama
server lease. Unmanaged/manual sessions, independent creative processes and
server inference surviving client termination are outside this guarantee.
Do not enable concurrent local inference from these offline checks. The exact
native patch and target disposable contention probe must pass before held
installation; measure real memory pressure and recovery before commissioning.
