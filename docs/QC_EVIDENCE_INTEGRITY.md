# QC evidence integrity gate

This is an implementation addendum to QC_WORKER_CONTRACT.md and QC_SCHEMA_IMPLEMENTATION.md. It adds pure preflight validators without deploying a worker, creating a scheduler, or changing production services.

## State and schema

1. Validate the existing review request and manifest.
2. Accept a bounded mapping of relative artifact names to immutable bytes from the trusted transport adapter. Validate exact set, size, SHA-256 and total bytes. Return a read-only mapping.
3. Independently execute the owner-approved checks in a qualified restricted adapter (future integration).
4. Load trusted execution records from that adapter, not from producer or model data.
5. Validate the result schema and reconcile every reported deterministic check against its execution record. A pass requires every owner-required check to be present and successful.

Execution record fields: review_id, task_id, revision, manifest_sha256, check_id, status (passed/failed/not_run), log_sha256 (null only for not_run), finished_at (UTC Unix seconds). The check evidence reference is sha256: followed by the canonical JSON SHA-256 of the whole record. Records are bound to the exact review and submission interval. Missing, duplicate, contradictory and cross-revision records fail closed.

The owner-required check IDs, exact criterion text, contract ID/version, and criterion-to-artifact allowlist must be resolved from a trusted, versioned contract independently of the producer. The inspection and final evidence gates reject producer-supplied criterion text or a mismatched contract version. Every semantic finding must cite a matching observation; source locations use one-based line numbers, and artifact/criterion references must match the observed record. Deterministic findings must cite an independently verified failed check. An empty required-check set cannot authorize a pass in this gate. Model claims never establish execution evidence.

## Boundaries and remaining work

These functions consume bytes and trusted records in memory. The caller must enforce raw transport size limits before decoding, owner root allowlists, no symlinks/special files, exact artifact provenance, independently verified log bytes, runner identity and sandbox provenance. A checksum alone is not authentication. The semantic evidence gate binds each criterion result to an owner-approved artifact allowlist, the exact request/revision/contract, approved model digest and context, and byte-for-byte source-line evidence. Every finding must cite a matching violated semantic observation or failed deterministic execution record; artifact, criterion and line references must agree. The final review gate requires semantic evidence, trusted deterministic execution records and finding-level evidence reconciliation. These validators still depend on an authenticated gateway and a restricted execution adapter to establish filesystem provenance, verify actual log bytes, runner identity and sandbox provenance; they do not start an execution sandbox. No automatic task completion/rework is enabled. Hermes remains the sole scheduler.

## Acceptance

Regression coverage includes altered same-size bytes, missing and extra files, mutable bytes, invented references, contradictory execution status, missing owner-required checks, wrong revision, out-of-interval records, duplicates and omitted failed checks. Run Python unittest discovery on the exact development head before merging.

## Execution-only acceptance criteria

The owner contract partitions all criteria into two disjoint maps: semantic
criteria -> required artifact paths, and execution criteria -> required check
IDs. An objective claim such as tests passing must be configured in the
execution map. A trusted failed check produces violated, a trusted not_run
check produces blocked, and all mapped checks passed produces satisfied.
Missing records are rejected. The reference is the canonical digest of the
sorted complete set of execution record references. The remote inspection
entry point refuses an execution-only criterion; no source quote or model
opinion may substitute for its check records.

The final gate supports a semantic-only contract when the execution map is
omitted for compatibility with existing tests. A trusted owner contract
resolver is still required before commissioning; production must explicitly
classify every criterion. Compound requirements that need both evidence types
must be split into separate criteria. This change does not execute tests or
establish the provenance of check records.
