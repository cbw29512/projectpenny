# Trusted P01 review execution candidate

The native review entry point now composes the actual existing P01 checker,
read-back of its persisted execution log, approved semantic inspection,
verdict assembly and the native finalizer. It uses the existing native
review run and requires an authenticated independent runtime caller.

Data: P01ReviewPolicy supplies the explicit approved required check IDs,
criterion partition, configured reviewer model and authenticated principal.
The native submission lane supplies the versioned contract and exact
artifacts. Independently approved source/reference bytes stay private.

State: active review -> actual deterministic execution -> read and verify
log -> collect approved semantic observations -> assemble result -> final
gate -> native correction/block or exact-byte Good preparation/completion.

Only p01-scripture-exact has an implemented independent executor here.
Unknown additional required checks fail closed. This is deliberately not
the complete live P01 acceptance contract: crossword-edition reconciliation,
all original deliverables/checks, approved reference and correction limit,
negative isolation, actual runner authentication and worker lifecycle hook
must be resolved. Never reduce the approved check set to get a pass.
The synthetic tests demonstrate the narrow executor composition, not
acceptance of the historical P01 artifact or publication.

No task state, live services, profiles, or private reference material
changed by this commit. No new scheduler, model, dependency or board.

Malformed archived producer JSON (including duplicate keys or non-finite
constants) now yields a digest-bound failed deterministic check instead of a
runner exception. Invalid Unicode verse text similarly yields an exact verse
finding. Corrupt independent reference evidence still stops inspection.
This lets the existing verdict and correction path handle confirmed product
defects without retrying an unchanged infrastructure failure.

## Independent crossword edition reconciliation

The additional explicit p01-edition-reconciliation check uses a separately
approved owner key and the existing independent publisher comparison. The
new normalized input contract penny.p01-owner-key/v1 requires the exact
edition, Genesis chapter 1, original-source SHA-256, and 31 ordered verse
SHA-256 values (whitespace-only normalization). This is a proposed private
interchange format, not a claim that the original crossword uses it. The
owner/trusted importer must supply and independently approve the key digest
and its provenance; never derive the owner key from the publisher comparison
or producer output. A disagreement blocks reference readiness, naming affected
verse numbers without revealing private answer hashes. It is not a producer
defect to repair. The policy preflight and native checker both independently
validate the reference. Every approved check has its own actual log, which
is read back before the existing multi-check verdict gate. The real existing
P01 task ID now refuses the narrow synthetic policy and requires all four
original deliverable paths and the edition check; this does not authorize a
reduced criterion set or replace independent review of the other deliverables.
Owner key, complete approved criteria, correction cap, live containment and
owner spot check are still required. New runtime source needs target native
qualification before installation; do not silently overwrite the previously
qualified held bundle. No real key or policy is committed.
