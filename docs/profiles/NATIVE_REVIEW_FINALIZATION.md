# Native review finalization — staged MVP integration

Status: offline candidate, not commissioned. No P01 state mutation.

## State and schema

Use existing immutable request, independent evidence gate, review plan and
native run fence. Trusted runtime resolves four disjoint private roots:
producer workspace, submission archive, review receipts and Good.
The verified intent is keyed by board/task/reviewer run; it contains the
request digest, native state token, action, exact result and verified
evidence records/configuration. Actual execution logs remain in trusted
runner storage, bound by their digests. An applied receipt binds the intent
digest to the actual native mutation. Neither receipt is public release.

Active native review -> load archived bytes -> validate complete gate ->
persist exclusive intent -> on pass prepare exact Good bytes -> recheck
native run -> apply existing gate/transition -> persist applied receipt.
Failure/rework and blocked reviews never prepare Good. The native scheduler
alone determines completion and next eligible task dispatch.

## Recovery and permissions

Good uses a private per-request directory, staged and fsynced before rename.
All trusted writers must honor the root lock; neither producer nor reviewer
agent may write any protected root or its ancestors. Existing directory
content must match the complete manifest; conflicts are not overwritten.
A prepared directory is NOT proof of acceptance. Consumers must reconcile
native completion and the receipt, not count directory names. A crash can
leave a pending stage or intent, or a committed native transition without
an applied receipt. Existing intent refuses a second mutation. Explicit
reconciliation is still required; no automatic retry or cleanup of evidence.

No authentication, log collector, protected root provisioning or worker
trigger is installed here. Runtime must verify actual execution logs and
reviewer principal, restrict native mutation tools, and qualify isolation
and restart reconciliation before commission. This adapter is not directly
exposed to either model. Existing low-level functions remain internal
building blocks, not independent authority.

## Definition of done

Actual worker invokes trusted finalizer, all accepted bytes match the
archived request, native run/receipt reconcile after interruption, failed
review routes same card to producer, next eligible card dispatches without
owner commands. Existing offline test suite covers synthetic pass/rework,
invalid evidence, conflict, pending intent and duplicate refusal; native
runtime and filesystem durability on target remain separate live gates.
