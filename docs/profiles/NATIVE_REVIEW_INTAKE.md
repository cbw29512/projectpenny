# Native review intake — staged MVP integration

Status: candidate, not commissioned. No live task changes, second scheduler,
new model or authority expansion.

## Objective and state

The active Hermes review run selects the latest native producer handoff.
Its producer run metadata identifies the canonical request digest and
manifest digest. The owner-provisioned NativeSubmissionLane and
NativeReviewLane define allowed profiles, workspace, archive, paths and
contract. The existing QC request and result schemas remain unchanged.

Active review claim -> resolve original producer run -> read bounded private
archive -> verify canonical request, exact bytes and approved criteria ->
revalidate native review fence -> independent execution/inspection ->
apply_archived_review -> existing final evidence gate/native transition.

Missing legacy digest, stale claim, wrong reviewer, wrong contract,
tampered bytes, unexpected path, malformed base64 or unsafe archive
blocks intake. No task mutation is attempted by intake. Application
reloads the native-selected archive, refuses caller-supplied artifact
bytes, and uses the existing review gate and run-fenced native transition.

## Definition of done

The runtime supplies an authenticated reviewer, pinned board connection,
owner-approved lanes, qualified independent execution and semantic
evidence, and protected Good destination for verified passes. Reviewer
tools must not access the archive directory or native mutation functions.
No model-supplied receipt, archive key or task authority is accepted.

Current candidate adds the archive reader and native intake/application
composition. It does not install a gateway trigger, execution runner,
result archive, promotion writer or OS isolation. Existing evidence
gate still requires actual observations and execution records; no
synthetic fixtures or supervised historical checks authorize live review.

## Qualification

Existing offline test discovery covers synthetic native claims and
archive round trip, tampering, missing provenance, stale review, wrong
contract, unsafe archive and gate delegation. Live acceptance requires
authenticated execution, actual run binding, receipt persistence,
restart/reconciliation, protected Good bytes and next-task dispatch.
P01 historical submission is not modified or promoted.
