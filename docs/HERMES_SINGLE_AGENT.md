# Penny / Hermes: single-agent migration candidate
Maker direction, 2026-12-03. Penny is the character and business brand;
Hermes on the dedicated Mac is the sole intended reasoning agent. This
supersedes the dual-agent design direction, not existing security controls,
approved assets, memories, accounting, or review requirements. No service
shutdown, deployment, spend, public access or permission change is implied.

## P0: measure performance before changing configuration
The observed Judge image took 46.5 seconds from job creation to file write.
The reported 37m42s Hermes duration included earlier activity; it is not a
single-job benchmark. Reasoning and repeated discovery were observed; their
relative costs and memory contention are not yet isolated.
1. Capture the running model/version, effective context, memory pressure,
   swap, Ollama loading/prompt/evaluation timings, Hermes effective settings
   and tool catalog size. Do not record secrets or raw private reasoning.
2. Compare native Ollama and OpenAI-compatible requests with the same short
   prompt, then comparable Hermes sessions at none and normal reasoning.
   Record cold/warm samples separately; do not interrupt existing work.
3. Retain the 27B Q8 model until measured tradeoffs justify another choice.
   Optimize routine execution with bounded tools, immutable completion times,
   idempotency and exact-path validation. No blind resubmissions.
4. Audit active agents, scheduler dependencies, memory and recovery before
   retiring redundant reasoning. Keep the existing Guardian, review, budget,
   credentials and financial authority boundaries.

## P1: one work source, multiple read-only views
Use the existing local board and projection contracts (LIVE_OFFICE_BOARD,
COMMUNITY_BOARD). Inspect the actual Hermes task store and approved
interfaces first; its schema and current task board contents are unverified
here. Do not create a second mutable scheduler or infer state from prose.
Map observed Hermes tasks to stable project/task IDs, queue status,
dependencies, timestamps, current action and blockers. Preserve existing
records. No raw reasoning: only observed actions and approved summaries.
A stale or disconnected source is unavailable, not idle.

Project completion and certification are independent. The new pure
project_scorecard projection accepts an approved fixed criteria plan bound
to a project and revision digest, and a complete ordered review history for
that plan. Each criterion result needs an evidence digest and a trusted
reviewer. No evidence or a partial positive review => NOT_TESTED; any
observed failed criterion => FAIL; all required criteria passing => PASS.
A subsequent incomplete review is not a PASS; successful retests retain
prior failed attempts. Invalid inputs fail closed. New criteria/revisions
require new evidence; preserve older histories in the authoritative store.
A successful job or a prototype target met is not proof of project
certification or of commercial profitability.

The pure projection does not authenticate reviewers, resolve evidence,
verify artifact contents, persist history or read Hermes. Trusted adapter,
append-only storage, evidence verification, retention and kiosk integration
remain separate gates. A model's self-reported PASS is not sufficient.
Keep reviewer identity and raw evidence private; public release must use
the existing separately approved sanitized projection. No public endpoint.

## Qualification
- [ ] Actual matched Hermes latency benchmark and effective configuration.
- [ ] Single-agent dependency inventory and safe cutover/rollback review.
- [ ] Verify actual authoritative board source and history semantics.
- [ ] Bind approved acceptance criteria and evidence to durable trusted records.
- [ ] Read-only local kiosk integration and physical acceptance.
- [ ] Independent public projection/privacy tests and Maker approval.
- [ ] Verified business output and ledger; no decorative work displaces it.
Synthetic tests establish software behavior only. Track issue #17.
