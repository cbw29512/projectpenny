# Private dual-brain integration (candidate)

## Schema and state contract

Reuse the existing fenced Claim: task_id, fence, payload, lease_until,
memory_enabled, personal_memory_enabled. The scoped SQL claim derives
memory_enabled only from private internal task metadata. No new queue,
identity, memory store, privileges or database migration. Neither visitor
text nor a model may select an endpoint.

## Logic

Default is unchanged local Qwen 14B. When explicitly enabled in the
trusted inference service, only business-memory-eligible claims use the
fixed Mac 27B model through the loopback SSH tunnel. Perform existing
approved memory recall first, including empty-result audit. Personal
context and ordinary tasks stay local. Reject conflicting memory scopes.
Keep 90-second parent deadline, 80-second chat socket timeout, 512 output
tokens and current fenced completion. Validate exact Mac model tag and
digest before sending the prompt; reject unexpected response model.
No automatic fallback or replay after any failure. Route logs contain
task UUID only; they are not durable database telemetry.

## Release gate

CI must pass, then run the existing 18-case/two-repeat personality
certification suite against MacBrain using synthetic prompts in an
isolated rehearsal. Capture and independently review exact model/config
evidence. Confirm the worker can reach only intended loopback endpoints,
the root-owned service and SSH tunnel are intact, and model management
cannot race the pinned tag check. Demonstrate a fenced private claim and
actual recall, plus local visitor isolation and fail-closed Mac outage
in a separate rehearsal database before changing the live service.
Do not add --private-big-brain to the live invocation before these gates.
The flag is operator-controlled, not a model permission or automated
certification mechanism. Existing local service is untouched by default.

## Maker operating objective

Penny is an autonomous CEO within her approved scope. Preserve the existing
CEO plan, journal and daily report modules. Every business cycle should
record evidence-backed success, failure, inconclusive or blocked work,
community input, resource use, next action and lessons recalled. Publish
only the privacy-safe independently reviewed journal projection. Expand
routing to CEO planning, learning, discovery and other private departments
only through trusted database task classifications; do not infer task type
from text or broaden visitor memory access. Follow-up work must prioritize
existing unfinished business and measured results over new idea volume.
Continuous work admission, broad recall, journal automation and model
telemetry are separate open integration gates. No spending or publication
authority is granted by this candidate.
