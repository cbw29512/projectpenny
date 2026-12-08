# Native submission adapter — staged MVP integration

Status: candidate, not installed or commissioned. No new scheduler.
Existing Hermes board/task/run state remains authoritative. No private
production data, reference hashes, or artifact contents belong in Git.

## Objective and data contract

Use the existing QC request v1, artifact manifest and approved contract.
The owner/runtime supplies NativeSubmissionLane (board, producer, reviewer,
canonical workspace, private archive root, exact allowlist, contract and
ordered criteria), actual producer run ID, request, measured limits and time.
These are trusted inputs; no model can choose its own reviewer or policy.
Archive envelope v1 holds canonical request and exact base64 artifact bytes,
keyed by request SHA-256. This is evidence, not a task store.

## State and definition of done

Active producer claim -> verify native run and approved request -> capture
exact allowlisted bytes -> durable private archive -> recheck claim ->
native request_review(expected_run_id, reviewer, digest metadata).
A changed claim, conflicting archive, failed validation or refused native
transition stops; retain any archive and reconcile before retry. Existing
review adapter consumes the digest recorded on the actual producer run.
No completion, publishing, Good promotion or QC verdict in this adapter.

## Implementation boundaries

The trusted caller must authenticate its actor, select the actual board
connection, resolve revision from the immutable submission, prevent further
producer writes during capture and bind the approved criteria and paths.
Provision an OS-isolated archive, not merely a same-user mode-0700 directory.
No arbitrary filesystem paths from model output. Verify that native metadata
retains the digest and that a real reviewer is dispatched from review.
The native run ID fence is reused; do not assume archive and database writes
are one transaction. An orphan archive may exist if dispatch fails. Reconcile
the native event/run metadata and exact bytes before any explicit retry.
No auto-retry after an ambiguous native mutation. This candidate has no
gateway trigger, authenticated runtime transport or archive consumer yet.

## Legacy P01

The earlier producer submission lacks an explicit reviewer and request digest.
Do not mutate its historical events or invent a producer receipt. Preserve
the submitted artifacts and independent supervised evidence. Once the
trusted runtime adapter is qualified, use an authorized same-card
submission-only producer run referencing the prior revision; no extraction
or rewriting of the accepted candidate. Bind a new request to that actual
run, independently review the exact bytes and retain both histories.
This does not approve the reference edition, claim crossword reconciliation,
authorize release or resolve the protected Good directory.

## Qualification

Existing offline suite discovers test_qc_hermes_submission.py. Synthetic
tests cover capture-before-dispatch, reviewer/contract/workspace validation,
stale claims, archive conflicts and native refusal. On the pinned Hermes
runtime, qualify the actual trusted trigger, archive permissions, review
dispatch, exact metadata, refusal/restart reconciliation and the existing
review gate. Do not commission merely on a simulated native kernel pass.

## Bound producer acknowledgement recovery

The existing authenticated bound producer captures one request and attempts
its native submission once. If the call raises, including after a native
commit, it closes that connection and uses a new connection to prove the
exact historical producer handoff. The proof binds the approved request and
manifest digests, exact archive bytes, original run/worker binding, review
request event and reviewer. No current-state transition or resubmission is
issued. If history is missing or conflicts, propagate the original failure.
A recovered handoff does not mean QC passed or the card is still in review.
No new queue or receipt ledger; the native producer run is the receipt.
The disposable pinned-runtime probe now exercises the native proof after a
real synthetic submission. It remains a target qualification, not live evidence.
