# Restricted QC proxy v1 (development candidate)

## Definition of done

One loopback service, one active inspection, authenticated calls, bounded request
and response, actual dependency probes, honest heartbeat, no new scheduler.
This candidate is not authorized for deployment until target qualification.

## Wire schema

POST /v1/inspect, Content-Type application/json, Authorization: Bearer <secret>.
Exactly these JSON fields:
schema: penny-qc-inspect/v1, review_id: UUID, criterion: approved text,
artifact: UTF-8 text, artifact_sha256: lowercase SHA-256 of UTF-8 bytes.
The trusted MacBook reviewer must resolve the contract and immutable artifact
before calling. The proxy independently checks the supplied artifact digest.
It does not accept model names, paths, shell commands or raw Ollama requests.
Response contains review_id, artifact_sha256, criterion_sha256 and the adapter
observation and model metadata; it is not a complete review or verdict.

GET /v1/health, same authentication, returns penny-qc-worker/v1 heartbeat.
Health is sampled: ready only after a successful resident-model probe; running
only during admitted inspection, failed after dependency/inference failure.
Idle samples expire; no fabricated queue depth (zero; requests are not queued).
Last success is the last completed inspection, not a product approval.

## State

startup failed/unprobed -> probe -> ready -> admitted inspection -> running ->
ready or failed. Idle probe can recover a failed state. Busy requests return
409. Bad inputs and failed authentication do not mutate worker state.
A stale idle sample blocks inspection until refreshed. One bounded probe or
inspection at a time; no lock held during inference. Health reads do not call
Ollama. Use monotonic time for sample age and UTC Unix seconds on the wire.

## Boundaries

Bearer token must be randomly generated, minimum 32 ASCII characters, stored
outside Git in a restricted systemd credential. This is a single-principal
transport credential, not proof of artifact provenance, and not replay
protection. Hermes owns review idempotency. No public listener or TLS
termination; intended for a separately restricted SSH tunnel. A leaked token
permits bounded inspection, so protect it and rotate it. The development HTTP
server uses the Python standard library, no new dependencies; it is not a
general-purpose public web server. Socket inactivity limits are not strict
wall-clock deadlines. Host-level supervision, strict total inference deadlines,
cross-client Ollama contention, request replay policy and target load tests
remain required before commissioning.
