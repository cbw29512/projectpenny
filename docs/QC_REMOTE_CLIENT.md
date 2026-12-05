# MacBook QC client contract

## Objective

Connect the trusted reviewer to the NucBox proxy through a separately
provisioned SSH reverse tunnel. No task queue, file access, model selection
from untrusted inputs or automatic task completion.

## State and schema

The caller owns a verified submission and resolves the approved contract and
criterion-to-artifact mapping. The client receives a fixed loopback port,
credential, AdapterConfig, explicit request/reply byte limits and timeout.
The credential is supplied at startup by trusted configuration, never in
tool arguments or a repository file.

Flow: validate authenticated health and freshness -> verify owner criteria
and immutable artifact -> send one inspection -> check exact response schema,
review ID, artifact hash, criterion hash, model/digest/settings, token budgets
and exact source line -> bind observation to the full request identity.
Errors raise; no fallback model, silent truncation, retry or task mutation.

The client does not accept arbitrary destination URLs. HTTP errors, redirects,
unavailable/busy proxy, stale heartbeat, mismatched responses and missing
evidence cannot authorize a verdict. Health is a sample, not a guarantee that
a subsequent call will succeed. In-flight requests still require host-level
deadlines; transport authentication is a shared single-principal credential,
not proof of source provenance or a replay-resistant signature.

## Qualification

Exercise real loopback HTTP with a mocked NucBox model, then test the dedicated
SSH tunnel on both hosts before enabling Hermes dispatch. A live inspection
requires a qualified model. This module does not install the tunnel, access
Hermes, or authorize publishing/spending. The MacBook MCP wrapper must call
this narrow client from a trusted contract resolver and restricted profile;
it must not expose credential or filesystem access to the model.
