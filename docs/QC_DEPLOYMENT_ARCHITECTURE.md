# QC deployment architecture

**Current owner-directed target (2026-12-09):** See [department specialization](profiles/SPECIALIZATION.md). Penny and independent QC run on MacBook; Research runs on NucBox. The remote QC architecture below is historical, retained for evidence and the existing held P01 policy. It is not the company deployment target. Use the existing local adapter with explicit independently qualified MacBook model configuration and protected reviewer authority. Do not silently migrate the active policy, start remote QC, or release a held task. The P01 deterministic evidence requirements remain unchanged.

**Historical scope decision (2026-12-05):** Penny and QC use the shared MacBook `penny:latest` brain. NucBox AI is outside Project Penny. NucBox may host read-only monitoring and storage; neither local inference nor a NucBox AI reviewer is a prerequisite. Preserve its unrelated services. Historical distributed-inference work is retained but not commissioned. Independent deterministic evidence and reviewer isolation remain required; the execution host is not yet selected or qualified.


Status: historical distributed inference design, out of current scope, not commissioned. See [shared MacBook model candidate](QC_SHARED_MODEL_CANDIDATE.md) for the selected architecture under qualification. The contracts and independent evidence requirements apply to both. This document reconciles the worker contract with the existing Hermes and NucBox model constraints. It does not authorize service installation.

## Component responsibilities

| Component | Host | Responsibility | Must not do |
|---|---|---|---|
| Penny producer profile | MacBook | Research, implement and submit immutable deliverables | Review or approve its own work |
| `nucbox-qc` reviewer profile | MacBook | Independent review orchestration, standards selection, deterministic-check coordination and Hermes review transitions | Modify Penny's source, access unrestricted shell or act as a second scheduler |
| `nucbox-qc-proxy` | NucBox | Persistent, restricted, loopback-only model proxy and real health heartbeat | Select tasks, own a queue, edit artifacts, access arbitrary files or manage Ollama models |
| Ollama | NucBox | Serve the already-installed, explicitly qualified local model | Pull/delete models or change persistent configuration during QC |

The reviewer profile is independent from Penny by identity, run, workspace policy and permissions. The model inference runs locally on the NucBox. The NucBox systemd service required by QC_WORKER_CONTRACT is the restricted inference proxy, not a second Hermes agent or task scheduler.

## Data flow

1. Penny submits an immutable revision, artifact manifest and owner-approved contract through the existing Hermes review lifecycle.
2. Hermes assigns the same task to the dedicated `nucbox-qc` reviewer profile. Hermes remains the sole scheduler and durable task-state authority.
3. The reviewer resolves the exact approved criteria and artifact allowlist from the versioned contract. Producer-supplied criterion text is not authoritative.
4. The reviewer sends one bounded semantic inspection request at a time through a dedicated SSH reverse tunnel to the NucBox proxy.
5. The proxy accepts only the versioned inspection operation, validates size and identity, and forwards a fixed native Ollama `/api/chat` request to the approved resident model. It exposes no arbitrary Ollama route, shell, file read, tool call, model-management operation or public listener.
6. The reviewer validates the returned model identity, source-line evidence and token accounting. Deterministic checks run separately in a restricted, network-disabled sandbox. Model claims never establish that a test, build or deployment actually ran.
7. The final evidence gate binds every criterion and finding to the exact request, contract, revision, artifact bytes and independent execution records.
8. The reviewer records a validated pass/fail through the authorized existing `kanban_complete` or `kanban_request_changes` transition; blocked records a limitation without treating it as acceptance or a confirmed defect. Rework returns to Penny on the same task. No parallel queue is created.

## Tunnel and network boundary

**Target correction (2026-12-08):** MacBook's installed connection-specific SSH policy forbids reverse forwarding. Preserve it. The candidate now uses a MacBook-initiated local forward to a dedicated NucBox forwarding-only account with one allowed loopback destination (18883). The reverse design below is historical, not a deployment instruction. See COMPANY_HANDOFF_PREFLIGHT.md for target evidence.

The NucBox initiates a dedicated reverse SSH tunnel to a MacBook loopback port. The tunnel uses a separate key and account restricted to the single approved remote-forward listen address. It has no PTY, shell, agent forwarding, X11 forwarding, arbitrary command or general port-forwarding permissions. The reviewer connects only to the MacBook loopback endpoint. The proxy itself binds only to NucBox loopback and calls only the local Ollama endpoint.

A dedicated application-level authenticator should additionally bind each request to the review ID and authenticated reviewer principal. The shared secret must be stored outside Git with restrictive file permissions. Do not reuse Penny's existing brain tunnel or SSH key.

## Heartbeat semantics

The NucBox proxy publishes a versioned heartbeat only after validating its configuration and Ollama dependency:
- `ready`: service healthy, no active inference request.
- `running`: an actual bounded QC inference request is in progress.
- `failed`: dependency, configuration or request failure.

The dashboard maps fresh ready to grey, fresh running to green, and missing, failed or stale heartbeat to red. A loaded Ollama model alone is not QC health. Heartbeat state is not a task queue or proof that a review passed.

## Deployment constraints

- Do not change the existing Ollama model, context, service, Frigate, kiosk, Hermes gateway, database or Penny inference services.
- Install a new dedicated systemd unit with a restricted service account, explicit memory/CPU/file/network limits, restart policy and bounded logs.
- No external listener. No arbitrary model or route selection from the request.
- Preserve the exact NucBox model digest and context for every review. The `qwen3:14b` qualification remains failed: the original 2/3 smoke, later 13/14 smoke and full 92/100 diagnostic did not qualify the model. Do not enable automatic pass/fail handoffs based on these runs.
- The repository currently has no Python dependency manifest. Before choosing FastAPI/uvicorn or another HTTP implementation, verify the deployed Python environment, dependency policy and pinned versions. Do not install packages into the existing Penny or Ollama environments.
- The proxy must not be installed until the 100-case model examination, target NucBox transport test, authenticated tunnel, sandbox and unattended recovery tests are qualified.

## Definition of done

The proxy is production-ready only when it survives reboot and process failure, reports a real fresh heartbeat, rejects unauthorized and malformed requests, preserves Ollama and kiosk services, handles one request at a time within measured resource limits, and participates in an unattended review/rework/pass cycle using Hermes' existing task transitions. No automatic external publishing or spending is enabled.
