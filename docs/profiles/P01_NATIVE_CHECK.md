# Native deterministic P01 check

Candidate only; no P01 approval, runtime installation or live receipt.

Reuse the existing scripture checker with archived candidate bytes selected
by the current native review run. Trusted runtime provisions the approved
source bytes, source digest, comparison report bytes and approved comparison
digest independently of Penny. Reference material is not sent to a model.
The new check ID p01-scripture-exact must be explicitly included in the
owner-approved contract check set. This ID denotes only the scripture/source
comparison, not all P01 acceptance criteria.

Execute during the active native review claim; persist the actual bounded
log (request/run identity, check result, input digests and findings) under
its SHA-256 in protected independent storage. Return the existing execution
record schema and actual checker report. The log digest is computed from
bytes actually written, not from a model assertion. The final evidence gate
still requires all applicable checks and semantic criteria. No fabricated
model metadata, no inferred crossword edition reconciliation, no automatic
pass based solely on this check, and no execution of producer-supplied tests
outside a qualified sandbox.

Invalid/unavailable reference or stale native claim stops the check; a
valid comparison reporting mismatched verses returns failed. Neither
outcome changes Hermes state here. The trusted executor still has to
authenticate the lane, collect the remaining evidence, assemble the verdict,
and call the native finalizer. The historical supervised P01 check is
retained, not reclassified as a current run's evidence.

Offline regression tests use synthetic data, actual checker and log storage,
and simulated native claims. Live execution requires the approved private
reference, deployed runner and qualified protected storage.
