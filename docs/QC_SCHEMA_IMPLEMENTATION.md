# Independent QC schema implementation addendum

**Owner scope decision (2026-12-05):** Penny and QC use the shared MacBook `penny:latest` brain. NucBox AI is outside Project Penny. NucBox may host read-only monitoring and storage; neither local inference nor a NucBox AI reviewer is a prerequisite. Preserve its unrelated services. Historical distributed-inference work is retained but not commissioned. Independent deterministic evidence and reviewer isolation remain required; the execution host is not yet selected or qualified.


This is a normative addendum to [QC_WORKER_CONTRACT.md](QC_WORKER_CONTRACT.md). It clarifies canonical hashing and the evidence required for a verdict. It does not commission a worker or authorize a deployment.

## Implementation status

The repository now contains pure, side-effect-free contract validators under \`penny/qc/\`:

- Strict review-request validation, including bounded payloads, artifact paths, duplicate detection, and manifest integrity.
- Strict result validation bound to the exact request revision and manifest.
- Reviewer identity comparison against the authenticated transport principal.
- Explicit per-criterion results and verdict consistency checks.
- Strict QC heartbeat validation.

The validators do not connect to PostgreSQL, Hermes, Ollama, SSH, the kiosk API, or the filesystem. They are intended to be called by the restricted MacBook-to-NucBox review tool. Hermes Kanban remains the sole task lifecycle and dispatch authority; no second queue, scheduler, review lease store, or competing state machine is introduced.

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

- **Pass:** every criterion is satisfied; at least one deterministic check exists, every submitted deterministic check ID is covered by the reviewer, and every reviewer check passed; no critical or high finding exists.
- **Fail:** at least one criterion is violated or a deterministic check failed, and at least one non-informational, evidence-backed finding exists.
- **Blocked:** a concrete limitation is recorded and no known criterion is marked violated and no deterministic check has failed. Blocked is neither pass nor fail and does not trigger an endless retry.

Finding IDs must be unique. Check-ID coverage is necessary but not sufficient for a pass: the gateway and restricted execution adapter must still resolve evidence references to actual independent check records; a syntactically valid string is not proof of execution.

The authenticated gateway supplies the reviewer principal. A model-generated identity string is never authentication evidence.

## Deployment-measured limits

The validators require an explicit \`ValidationLimits\` configuration. There are deliberately no guessed defaults. Before service deployment, measure representative bundles and NucBox memory/throughput, then set:

- Maximum request/result bytes.
- Maximum artifact count, per-file bytes, and total package bytes.
- Maximum criteria, deterministic checks, findings, limitations, queue depth, text length, and path length.

These values must be versioned with the worker configuration and recorded with each qualification run. Exceeding a limit fails closed; inputs are never silently truncated.

## Hermes owns review lifecycle

Hermes Agent 0.23.6 already provides the review lifecycle:

- \`kanban_request_review\` moves the same task into review and can attach durable artifacts.
- The review dispatcher assigns the review to the named reviewer profile.
- \`kanban_request_changes\` returns failed work to its original implementer.
- \`kanban_complete\` records the reviewer's terminal completion.

Use those built-in transitions and the same task/run identity. Do not create another queue, scheduler, task table, or custom lease state machine. The reviewer must verify that the attached artifacts correspond to the exact producer run and source revision before evaluating them.

## Why NucBox is a model endpoint, not a Hermes agent

Hermes 0.23.6 enforces a 64,000-token minimum context for agent sessions. Its source defines \`MINIMUM_CONTEXT_LENGTH = 64_000\` and rejects a lower local-server window during agent initialization: [Hermes v0.23.6 agent/model_metadata.py](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/agent/model_metadata.py) and [agent/agent_init.py](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/agent/agent_init.py).

The inspected NucBox \`qwen3:14b\` model advertises a 40,960-token maximum, while the active \`/api/ps\` entry showed an 8,192-token runtime window. It therefore must not be configured as a full Hermes reviewer profile or misrepresented as a 64K model.

Instead:

1. The MacBook runs a dedicated \`nucbox-qc\` Hermes reviewer profile with its normal high-context orchestration model.
2. The profile reads only the durable review attachments and approved workspace material, under its own read-only Glassbox policy.
3. A narrowly scoped MCP tool sends the exact bounded review package to a NucBox loopback-only QC model proxy.
4. The proxy forwards only an allowlisted native Ollama \`/api/chat\` request to the existing \`qwen3:14b\` model, with a measured per-request \`options.num_ctx\` that does not exceed the model's supported window. Ollama's native API documents \`options.num_ctx\` and structured JSON output: [Ollama API](https://github.com/ollama/ollama/blob/main/docs/api.md).
5. The proxy returns sampled model identifier/digest and a structured semantic observation, not a final verdict. The MCP wrapper—not the model—binds the authenticated QC identity, review ID, task ID, revision and manifest digest, then validates the result.
6. The reviewer profile reconciles semantic observations with independently verified deterministic checks and applies the final evidence gate before using Hermes' built-in \`kanban_complete\` or \`kanban_request_changes\` transition.

The MCP tool must not read files, execute shell commands, browse the network, or access credentials. It accepts only the bounded review package supplied by the reviewer profile and connects only to the forwarded loopback proxy endpoint.

## NucBox deployment reconciliation

The read-only NucBox inspection supplied on 2026-12-05 established:

1. \`penny-isolated-inference.service\` is \`Type=oneshot\`, with a corresponding timer template in the source repository. That is the intended shape for Penny's ordinary one-cycle inference invocation. It is not an independent QC worker and must not be relabelled or reused as one.
2. The installed inference service uses a Python environment under \`runtime-07c2a7f\` and an application working directory under \`runtime-ac4e7c6\`. Different release identifiers alone do not prove a defect: the source deployment contract deliberately separates the application release from its Python environment. The application-side \`inference.py\` hash matches the \`ops/ceo-production-upgrade\` source branch. Verify the interpreter version, pinned dependencies and exact release manifest before changing this pairing.
3. The deployed \`quality.py\` explicitly records trusted administrator reviews. It is not an autonomous model-review API and must not be called by the QC model.
4. Existing brain health reports model availability, not QC request activity. The NucBox dashboard light must remain red until the real QC proxy reports a fresh, valid heartbeat. It must be grey when ready and idle, green only during an actual QC request, and red on unavailable, mismatched or stale health.

Do not change Ollama, Frigate, Hermes, the Mac tunnel, the kiosk, the existing database, or current model selection during this reconciliation. Do not broaden Glassbox or systemd permissions to make the first implementation easier.

## Next integration gates

1. Verify the existing NucBox Ollama API accepts a bounded native \`/api/chat\` request with \`options.num_ctx=16384\` and structured JSON output. Measure VRAM, latency and output validity before selecting a larger context. Do not change the persistent Ollama service or model.
2. Implement a loopback-only NucBox QC proxy: allow only the exact model and \`/api/chat\` route, cap request/response sizes, limit concurrency to one, count active requests, record the current review ID, and expose a read-only health endpoint. It must not expose Ollama's model-pull, delete, or arbitrary API routes.
3. Add a separate reverse SSH tunnel from NucBox to a MacBook loopback port, using a dedicated key restricted to that one remote-forward listen address. Do not modify the existing Penny brain tunnel.
4. Add the MacBook MCP tool and \`nucbox-qc\` reviewer profile. Keep the MCP server filesystem-free; keep reviewer workspace access read-only and Glassbox-confined.
5. Extend the existing NucBox \`/api/brains\` response to include the proxy heartbeat. The dashboard should use fresh worker activity, not merely a loaded-model signal.
6. Qualify known-good, intentionally defective, ambiguous, malformed, stale, duplicate, interrupted, oversized and malicious fixtures before automatic rework is enabled.
7. Run the unattended qualification required by the main contract, including automatic rework, worker interruption/recovery, stale transport, and no duplicate review execution.

## Local validation

The initial pure-contract suite was executed locally with Python's standard \`unittest\` runner: 16 tests passed. \`compileall\` also passed. This is not full repository CI, target-NucBox qualification, model benchmarking, or a deployment approval.

## Role instruction reconciliation

[Versioned profile instruction candidates](profiles/README.md) define the producer and independent reviewer responsibilities without granting new authority. The later QC deployment architecture, proxy contract and evidence integrity addendum clarify the original worker contract's transport, scheduler ownership and evidence-type partition. A model observation is never sufficient to authorize a task transition. The repository instruction candidates must be reconciled against the effective live profile configuration before installation.

## Shared-model candidate (2026-12-05)

The [shared MacBook model candidate](QC_SHARED_MODEL_CANDIDATE.md) documents the live `qc` profile and initial feasibility evidence. The distributed inference transport described above is historical and out of the current project scope; no active NucBox AI fallback. The same exact evidence schema, independent execution and final gate remain mandatory. Neither profile identity nor shared model output establishes trusted evidence provenance. No production review is commissioned.
