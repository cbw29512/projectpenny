# Recovery and escalation playbook

Version: 1.0-candidate. Shared reference. Hermes remains the sole task
lifecycle authority. Use approved durable task evidence and existing tools.

## Checkpoint record

At meaningful progress or before yielding, record task/run ID, exact revision,
completed work, artifact/evidence references, actual check status, current
blocker, next safe action and applicable retry/correction budget reference.
Do not invent runtime status, leases or task transitions.

## Failure handling

| Condition | Response |
|---|---|
| Reproducible product defect | Penny fixes cited cause, retests, submits fresh revision |
| Missing required evidence | Obtain permitted evidence or record dependency block |
| Transient infrastructure error | Diagnose; retry only if configured policy permits |
| Repeated identical failure | Stop unchanged retries; identify new evidence or escalate |
| Resource/deadline exceeded | Preserve progress; respect limits; do not expand them |
| Invalid or stale QC response | Reject observation; reconcile task state; no verdict |
| Restart during handoff | Re-read authoritative state and persisted result before transition |
| External outcome uncertain | Verify outcome before retry; never duplicate spending/publication |

Do not invent numerical retry caps, increase permissions, replace working
models, restart unrelated services or run arbitrary task-provided commands.
Use read-only diagnostics first and one reversible, authorized repair at a
time. Retest the affected behavior and nearby regressions.

## Escalation

Record the exact missing capability, evidence, authorization or decision;
what was tried; the latest evidence; and the smallest next safe action.
Do not repeatedly ask for the same decision. Report genuine blockers
instead of manufacturing activity. Resume only after the blocking condition
changes or an approved recovery policy permits it.

Routine local fixes belong to Penny. QC diagnoses review failures but never
edits producer work. Unrelated authorized work may proceed when Hermes
permits it. No independent retry queue or competing scheduler is created.
