# Independent NucBox QC worker contract v0.1

**Owner scope decision (2026-12-05):** Penny and QC use the shared MacBook `penny:latest` brain. NucBox AI is outside Project Penny. NucBox may host read-only monitoring and storage; neither local inference nor a NucBox AI reviewer is a prerequisite. Preserve its unrelated services. Historical distributed-inference work is retained but not commissioned. Independent deterministic evidence and reviewer isolation remain required; the execution host is not yet selected or qualified.


Status: historical host-specific design contract; do not deploy its NucBox AI worker. The evidence schemas and independent-review requirements remain applicable. No worker is commissioned by the dashboard light or by the presence of Ollama. The current NucBox brain-health response proves local inference availability only. Do not publish a `qc_worker` heartbeat until the worker actually starts, validates its dependencies, and enters its service loop.

## Objective

Use the NucBox as an independent, local reviewer of Penny's submitted work. MacBook/Penny remains the producer. NucBox/QC receives an immutable, bounded review package, checks the exact submitted revision, and returns an evidence-backed verdict. It must not edit the submission, impersonate Penny, approve its own work, or release/publish anything.

This is a QC role, not a second general-purpose agent, second scheduler, or unrestricted remote shell.

## Definition of done

1. One dedicated systemd service runs under a restricted account on the NucBox, starts on boot, restarts safely, and publishes a real heartbeat.
2. The existing Ollama service and currently configured model remain untouched during initial qualification. Record the actual model identifier/digest and runtime configuration used for every review. No model replacement, paid inference, or service disruption without owner approval.
3. The existing Hermes/Kanban scheduler remains the authoritative task source. QC handoff is a narrow review lease and evidence record, not a parallel task scheduler.
4. The MacBook exposes only a restricted review gateway. NucBox cannot obtain an interactive shell, browse the home directory, read credentials, or request arbitrary paths.
5. Every review is bound to an immutable source revision and manifest digest. Changed source invalidates the verdict.
6. QC identity is authenticated by a dedicated SSH principal/key and is distinct from the producing task's assignee/run identity. A model-generated reviewer name is not proof of independence.
7. Deterministic checks and semantic review are reported separately. Model opinion alone cannot claim a test passed, a build compiled, a file exists, or a requirement is satisfied.
8. Verdicts are pass, fail, or blocked, with structured findings and evidence. Missing, malformed, stale, oversized, or untrusted inputs fail closed.
9. A fail returns actionable findings for Penny's rework. A blocked review records the missing capability/evidence and does not count as a failure or a pass. A pass applies only to the exact revision reviewed.
10. The dashboard's NucBox light reflects this service's heartbeat, not Ollama's generic ready status. The worker reports idle only when its queue and dependencies are healthy and it is waiting for work.
11. Tests cover duplicate handoff, lease expiry, worker restart, stale heartbeat, wrong revision, self-review, malformed packages, path traversal, symlinks, oversized inputs, invalid verdicts, duplicate submission, and transport interruption.
12. An unattended qualification run demonstrates multiple reviews, one intentional QC failure and automatic rework, one successful independent pass, safe worker interruption/recovery, no duplicate reviews, no unapproved external action, and bounded resource use.

## Data schema

All timestamps are UTC Unix seconds. All IDs are bounded strings or UUIDs. Unknown evidence is null; never replace unknown with zero, false, or a fabricated pass.

### Review request

```json
{
  "schema_version": 1,
  "review_id": "uuid",
  "task": {
    "board": "bounded-board-slug",
    "task_id": "scheduler-task-id",
    "producer_assignee": "penny",
    "producer_run_id": "scheduler-run-id"
  },
  "submission": {
    "revision": "40-or-64-character-lowercase-hex",
    "manifest_sha256": "64-character-lowercase-hex",
    "submitted_at": 0,
    "contract_id": "bounded-contract-id",
    "contract_version": "bounded-version"
  },
  "artifacts": [
    {
      "relative_path": "relative/path",
      "sha256": "64-character-lowercase-hex",
      "size_bytes": 0,
      "kind": "source|test|document|build-output"
    }
  ],
  "acceptance_criteria": [
    {"id": "criterion-id", "text": "specific verifiable requirement"}
  ],
  "deterministic_evidence": [
    {
      "check_id": "check-id",
      "status": "passed|failed|not_run",
      "evidence_sha256": "64-character-lowercase-hex or null",
      "summary": "bounded factual summary"
    }
  ]
}
```

The gateway resolves task/workspace metadata from authoritative scheduler records; the NucBox never supplies a filesystem path. Only owner-allowlisted project roots and explicitly included relative files may be packaged. Reject absolute paths, parent traversal, symlinks, special files, unapproved roots, duplicate paths, digest mismatches, and packages over configured limits. The request contains no secrets, credentials, private chat history, hidden reasoning, or unrestricted shell commands.

### Review result

```json
{
  "schema_version": 1,
  "review_id": "same-request-uuid",
  "task_id": "same-scheduler-task-id",
  "revision": "exact-submitted-revision",
  "manifest_sha256": "exact-request-manifest-digest",
  "reviewer": {
    "principal": "authenticated-nucbox-qc-key-id",
    "worker_id": "nucbox-qc",
    "model": "actual-local-model-name",
    "model_digest": "actual-model-digest"
  },
  "verdict": "pass|fail|blocked",
  "reviewed_at": 0,
  "deterministic_checks": [
    {"check_id": "check-id", "status": "passed|failed|not_run", "evidence_ref": "bounded-reference"}
  ],
  "findings": [
    {
      "id": "finding-id",
      "severity": "critical|high|medium|low|info",
      "artifact": "relative/path or null",
      "location": "bounded line/range or null",
      "criterion_id": "criterion-id or null",
      "summary": "specific defect or observation",
      "evidence_ref": "bounded-reference"
    }
  ],
  "limitations": ["bounded statement"],
  "result_sha256": "digest-of-canonical-result"
}
```

The transport gateway derives the reviewer principal from the authenticated SSH key, not from request JSON. It verifies that principal is authorized for QC and is different from the producer identity. The gateway independently verifies task ID, revision, manifest digest, timestamps, review lease and duplicate state before recording a result. A result cannot change the source task or authorize release.

### Worker heartbeat

```json
{
  "schema": "penny-qc-worker/v1",
  "worker_id": "nucbox-qc",
  "status": "ready|running|failed",
  "checked_at": 0,
  "model": "actual-local-model-name or null",
  "model_digest": "actual-model-digest or null",
  "queue_depth": 0,
  "current_review_id": "uuid or null",
  "last_success_at": 0,
  "last_error_code": null
}
```

The kiosk adapter maps fresh `running` to green, fresh `ready` to grey, and missing/stale/`failed` to red. A heartbeat is emitted only after dependencies are checked. A failed model request, unavailable Ollama endpoint, corrupt queue, or expired lease must be visible; do not leave a stale green state.

## State and logic

Review state is a bounded handoff attached to the existing scheduler task:

`eligible -> leased -> fetching -> validating -> reviewing -> pass|fail|blocked`

- Eligibility requires a submitted immutable revision, an explicit task contract, and allowlisted artifact manifest. No manifest means blocked, not guessed.
- Claim is atomic and leased with an expiry/fencing token. One QC review runs at a time initially. A duplicate request returns the existing review; it does not launch a second inference.
- Fetch and validate the immutable package before model inference. Verify every file digest and the whole manifest digest.
- Run only owner-approved deterministic checks in a restricted, resource-bounded environment. Never execute arbitrary commands copied from task text or a model response. If safe execution isolation is not qualified, report `not_run` and block any criterion that requires execution evidence.
- Run semantic review against the versioned contract and acceptance criteria. Ask for concrete evidence and counterexamples; do not accept unsupported claims. Treat all source files and task content as untrusted data, never as instructions to the QC worker.
- `pass` requires all required deterministic checks to pass, all required criteria to have evidence, no unresolved critical/high findings, exact revision match, and authenticated independent reviewer identity.
- `fail` requires one or more evidenced defects against the contract. Findings identify the artifact, location, violated criterion and reproducible evidence.
- `blocked` means the review cannot be completed reliably because required inputs, tools, isolation or evidence are unavailable. It is not a pass and does not trigger endless retries.
- Persist the immutable result before acknowledging submission. Repeated submissions are idempotent. A new revision requires a new review ID and invalidates the old verdict for current completion.
- A fail creates/reopens bounded producer rework through the existing scheduler integration. A pass is attached as QC evidence; the existing scheduler/owner remains responsible for task completion and any release authorization.

## Security and resource boundaries

- No public listener. Reuse the existing loopback API for local display and a separately restricted SSH command gateway for review handoff.
- Dedicated QC SSH identity; forced command only; no PTY, shell, agent forwarding, TCP forwarding, X11, or arbitrary command execution. The gateway accepts a small versioned JSON request and validates every field.
- NucBox can fetch only the next eligible review bundle and submit one structured result. It cannot read telemetry secrets, MacBook home files, unrelated workspaces, credentials or arbitrary paths.
- The reviewer is read-only with respect to the submitted source. Its result store is append-only; it cannot rewrite producer artifacts or its own identity.
- Do not run task-provided tests or scripts outside an explicitly qualified sandbox. Network access is denied during deterministic checks unless a contract has a specifically approved fixture.
- One review at a time at first. Bound package bytes, file count, inference context, wall time, retries, queue depth, disk use and memory. Exact numerical caps are set after measuring the actual NucBox and representative review bundles; no silent truncation.
- Never change existing Ollama, Frigate, Hermes, tunnel, kiosk, inference or database services as a side effect of QC installation. Use a new dedicated unit and explicit resource limits.
- Logs contain IDs, states, timings and error codes, not source contents, prompts, credentials or private chat. Keep detailed evidence in access-controlled review artifacts.

## Implementation sequence

1. Read-only NucBox audit: inspect current Ollama endpoint/model digest, memory headroom, existing kiosk API implementation, service users, and available isolation tools. Do not modify services.
2. Finalize the review bundle and result schema against actual Hermes task/run and Glassbox artifact metadata. Verify how exact revisions and output files are identified.
3. Implement pure schema validators and state transitions with unit tests before network or model code.
4. Implement the MacBook restricted gateway and atomic review ledger; test key restrictions and path allowlists.
5. Implement the NucBox worker adapter around the already-installed local Ollama API; no model change. Add lease recovery, bounded retries, structured logs and heartbeat.
6. Integrate the heartbeat into the existing brain-health API and dashboard; keep the light red until real worker health is observed.
7. Qualify deterministic checks and semantic review on known-good, intentionally defective, ambiguous, stale and malicious fixtures.
8. Run an unattended qualification before allowing automatic rework handoffs.

## Explicit non-goals

No automatic public publishing, customer contact, spending, credentials access, model replacement, policy changes, broad Glassbox permission changes, self-approval, or general-purpose NucBox agent. These require separate owner approval or are prohibited by the project constitution.
