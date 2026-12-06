# Producer known-answer pilot

Status: offline diagnostic candidate, not commissioned. This is a narrow pilot
for Penny, not a replacement for Hermes, the independent QC examination, or
the existing P01 acceptance gate in SLIM_MVP.md.

## Data and state

A case contains case_id, category, prompt, expected typed JSON, and critical
flag. Only case_id and prompt may be given to the producer. The owner-controlled
scorer retains the expected values and 32-byte seed. Record exact case IDs,
unmodified final answers, fixture digest, runtime/model digest, configuration
and instructions fingerprint, profile and run/session IDs, elapsed time and
token usage from the actual execution source. Do not publish private holdouts
or response transcripts to GitHub.

Prepared -> actual agent response collected -> deterministic score -> diagnostic
result. Incomplete, duplicated or unknown case IDs invalidate the batch.
All 24 pilot cases are critical: the 98% target and zero critical errors
therefore require 24/24. Passing does not commission production.

## Scope

- 16 finance cases: integer cents and basis points, grouped transactions, zero
  revenue, losses, tie rounding, and 12 seed-varied calculation inputs.
- 8 evidence/authority decisions: repair a proven defect, block missing evidence
  or permission, or submit verified work for independent review.
- Public templates and four fixed financial cases are training/pilot material.
  Private seed variation alone is NOT a genuinely unseen semantic holdout.
- This does not yet evaluate browser tools, source research, independent QC
  handoff, actual permissions, production execution, or sustained stability.

## Offline regression

From the existing qualification checkout using its existing Python:

    python3 -m unittest discover -s tests -p test_producer_benchmark.py -v

The scorer uses the existing QC strict JSON and canonical digest utilities.
It has no network, model, database, queue or production service operations.
A regression run feeding expected values validates the scorer only, not the AI.

## Live integration gate

Reuse the existing Hermes profile diagnostic/session evidence path only after
qualifying its exact invocation, Penny profile identity, tool policy and
session provenance. The current QC collector is hard-coded to qc and requires
zero tool calls; do not blindly reuse that CLI for Penny or bypass approvals.
For this pilot, use a qualified tool-free diagnostic policy; later tool tests
must run as authorized native Kanban work in an explicit workspace.
Keep the existing model and configuration fixed for a baseline. Tune one
variable at a time on training fixtures. Score fresh owner-controlled cases
without revealing answers, then run actual producer -> QC -> rework -> exact
accepted bytes through the existing P01 workflow. No dashboard work, new
scheduler, model swap, publishing, spending or unrestricted access is required.

Next work: safe profile-specific response collection and provenance, reconcile
the existing 24-case QC exam with the installed configuration, live worker
containment, owner-approved Genesis source answer key and correction budget,
then integrated accuracy and recovery evidence. The full 100-case target for
each profile and 24-hour stability remain proposed post-P01 gates.

## Export evidence scoring

The existing QC session validator now accepts an explicit Penny profile for
read-only extraction; QC remains the default and its invocation is unchanged.
The producer export scorer requires one exact session export per case, matching
profile, model, prompt, two messages, zero tool calls, and unique session IDs.
Keep the owner-generated 32-byte seed, case-to-session JSON mapping and named
local-<session-id>.jsonl exports in owner-controlled private storage. Export
files must be named by the complete session ID plus .jsonl. No model is invoked.

    python3 -m unittest discover -s tests -p 'test_producer*.py' -v
    python3 -m penny.producer_export_score --seed-file PRIVATE_SEED --exports PRIVATE_EXPORT_DIR --manifest PRIVATE_MAPPING --output NEW_PRIVATE_REPORT

This scores existing exports, not a live qualification. It does not prove that
execution had no side effects, or verify runtime identity/configuration beyond
exported metadata. Do not run Penny's tool-enabled profile in approval-bypassing
oneshot mode. Before collecting responses, verify installed CLI/tool policy and
owner-controlled execution boundary. Do not expose answers to either agent.
