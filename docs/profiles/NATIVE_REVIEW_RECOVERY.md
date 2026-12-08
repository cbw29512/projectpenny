# Native review receipt recovery

Candidate only; no production service installation or P01 task mutation.

The existing native finalizer persists a verified intent before native
mutation. Recovery resolves that intent from the trusted board, task and
reviewer run ID. It reads the immutable submission and original gate
configuration, checks the historical producer/reviewer provenance, reuses
the final evidence gate, and matches one exact terminal native event and
run outcome. Pass recovery also verifies exact Good artifact bytes.
An exact receipt is restored with the existing private storage routine.
No Hermes mutation is issued by recovery, including on repeated calls.

If the run is still active, return pending. Missing/conflicting history,
changed contract/budget or bytes, malformed records and unsupported terminal
outcomes fail closed. No automatic retry of an unresolved intent, no forced
transition, no claim of current task acceptance from a historical receipt.
The caller must reconcile current Hermes state independently for display.

The runtime must invoke this after interruption from a trusted context,
with preprovisioned protected roots, original approved configuration,
and the authenticated native board connection. No model-controlled tools
receive access. Native lifecycle wiring, lost-claim recovery into a fresh
authorized run, actual deterministic execution/log collection, isolation
and commissioning remain open. Tests use synthetic native rows and actual
archive, gate and receipt files; they do not certify live execution.

Pass reconciliation now reuses the full protected Good inventory validator,
not only a read of allowlisted files. Extra entries, unsafe permissions,
missing files or changed bytes refuse receipt recovery. Recovery never
recreates missing promotion data or deletes unapproved files. Native
finalization rechecks the same inventory before completion. This closes
the difference between first promotion and interrupted receipt recovery.
