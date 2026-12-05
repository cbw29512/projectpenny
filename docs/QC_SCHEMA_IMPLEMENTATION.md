# Independent QC schema implementation addendum

This is a normative addendum to [QC_WORKER_CONTRACT.md](QC_WORKER_CONTRACT.md). It clarifies canonical hashing and the evidence required for a verdict. It does not commission a worker or authorize a deployment.

## Implementation status

The repository now contains pure, side-effect-free contract primitives under \`penny/qc/\`:

- Strict review-request validation, including bounded payloads, artifact paths, duplicate detection, and manifest integrity.
- Strict result validation bound to the exact request revision and manifest.
- Reviewer identity comparison against the authenticated transport principal.
- Explicit per-criterion results and verdict consistency checks.
- Strict worker-heartbeat validation.
- Pure lease/fencing state transitions with bounded attempts and stale-worker rejection.

The primitives do not connect to PostgreSQL, Hermes, Ollama, SSH, the kiosk API, or the filesystem. Persistence and transport must be integrated through the existing scheduler and restricted gateway. No second scheduler is introduced.

## Canonical hashing

All canonical JSON uses UTF-8, sorted object keys, compact separators \`(",", ":")\`, and rejects NaN or Infinity.

- \`manifest_sha256\` is SHA-256 over the canonical JSON representation of the complete \`artifacts\` array, sorted by \`relative_path\`. Each artifact has exactly \`relative_path\`, \`sha256\`, \`size_bytes\`, and \`kind\`.
- \`result_sha256\` is SHA-256 over the canonical JSON representation of the complete result object with \`result_sha256\` omitted. This avoids a self-referential digest.

## Required criterion results

The review-result schema includes this additional required field:

\`\`\`json
{
  "criteria_results": [
    {
      "criterion_id": "criterion-id",
      "status": "satisfied|violated|blocked",
      "evidence_ref": "bounded-evidence-reference"
    }
  ]
}
\`\`\`

Every acceptance criterion in the request must appear exactly once. Unknown or duplicate criterion IDs are rejected.

- **Pass:** every criterion is satisfied; at least one deterministic check exists and every check passed; no critical or high finding exists.
- **Fail:** at least one criterion is violated or a deterministic check failed, and at least one non-informational, evidence-backed finding exists.
- **Blocked:** a concrete limitation is recorded and no known criterion is marked violated. Blocked is neither pass nor fail and does not trigger an endless retry.

The authenticated gateway supplies the reviewer principal. A model-generated identity string is never authentication evidence.

## Deployment-measured limits

The validators require an explicit \`ValidationLimits\` configuration. There are deliberately no guessed defaults. Before service deployment, measure representative bundles and NucBox memory/throughput, then set:

- Maximum request/result bytes.
- Maximum artifact count, per-file bytes, and total package bytes.
- Maximum criteria, deterministic checks, findings, limitations, queue depth, text length, and path length.

These values must be versioned with the worker configuration and recorded with each qualification run. Exceeding a limit fails closed; inputs are never silently truncated.

## Lease and recovery semantics

The pure state machine follows:

\`eligible -> leased -> fetching -> validating -> reviewing -> pass|fail\`

A blocked result may terminate any active phase. Claiming increments both the attempt count and fencing epoch. An expired lease returns to eligible and increments the epoch again, making every late result from the old worker stale. The existing scheduler must persist these transitions atomically and enforce the same epoch at result commit.

The state machine is not a durable queue or lease store. It must not be used as a substitute for the existing Hermes scheduler.

## NucBox deployment reconciliation required

The read-only NucBox inspection supplied on 2026-12-05 established these blockers:

1. \`penny-isolated-inference.service\` is \`Type=oneshot\`, not a persistent QC worker loop. It must not be treated as a commissioned daemon or simply enabled on a timer to simulate a worker.
2. Its systemd drop-in selects the Python environment from \`runtime-07c2a7f\` while changing the working directory to \`runtime-ac4e7c6\`. The inspected \`inference.py\`, \`config.py\`, \`workshop.py\`, and \`private_evidence.py\` files differ by hash between those releases. Reconcile and pin a matching application/venv pair before execution.
3. The deployed \`quality.py\` explicitly records trusted administrator reviews. It is not an autonomous model-review API and must not be called by the QC model.
4. Existing brain health reports model availability, not a QC worker heartbeat. The NucBox dashboard light must remain red until a real worker has validated its dependencies and entered its service loop.

Do not change Ollama, Frigate, Hermes, the Mac tunnel, the kiosk, the existing database, or current model selection during this reconciliation. Do not broaden Glassbox or systemd permissions to make the first implementation easier.

## Next integration gates

1. Identify the authoritative source repository and exact release for the deployed inference and scheduler modules. The production dashboard repository does not contain those deployed modules.
2. Reconcile the mismatched Python environment and working directory without modifying the live unit until the intended release is verified.
3. Add the restricted, read-only review-bundle gateway and append-only review ledger to the authoritative application source.
4. Build a new dedicated long-running QC service under the existing restricted QC principal. Do not repurpose the one-shot inference command.
5. Connect the worker to the already-running local Ollama endpoint and record the actual model identifier/digest. Do not change the model or Ollama service.
6. Publish \`qc_worker\` health only from the real service loop, then expose it through the existing loopback \`/api/brains\` endpoint. No public listener.
7. Qualify known-good, intentionally defective, ambiguous, malformed, stale, duplicate, interrupted, and malicious fixtures before automatic rework is enabled.
8. Run the unattended qualification required by the main contract, including automatic rework, worker interruption/recovery, stale transport, and no duplicate execution.

## Local validation

The initial pure-contract suite was executed locally with Python's standard \`unittest\` runner: 22 tests passed. \`compileall\` also passed. This is not full repository CI, target-NucBox qualification, model benchmarking, or a deployment approval.
