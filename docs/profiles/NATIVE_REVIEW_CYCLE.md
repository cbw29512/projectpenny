# Native review cycle

Candidate only. Reuses the existing QC result contract, observation/check
references, final evidence gate, private archive, intent/receipt and native
Hermes completion/correction/block transitions. No new scheduler.

## State and definition of done

Active review -> authenticated independent execution and inspection records
-> assemble existing result -> full evidence gate -> native finalizer.
Result is derived in code: evidenced defect wins, otherwise unavailable
evidence blocks, otherwise complete clean evidence passes. Every known
defect receives a finding. Every required independent check must be
present exactly once; a failed check requires a real runner diagnostic.
No model-selected verdict, no supplied artifact mapping at cycle entry.
The assigned reviewer model configuration is not a claim that inference
was used on execution-only criteria; actual semantic observations are
required only for the approved semantic partition.

The trusted runtime still has to authenticate the reviewer and actual
execution logs, resolve the approved configuration, collect evidence, call
this cycle on its native claim and reconcile interruption. This candidate
does not install a worker hook, choose a contract, manufacture missing
observations, commission P01 or grant publication authority. Missing or
invalid evidence stops the cycle without mutation. The live definition of
done remains a complete unattended native review/rework/acceptance and next
eligible task dispatch with protected evidence and real telemetry.

Offline cases exercise pass/fail/blocked derivation, missing evidence,
execution-only criteria, diagnostic requirements, and complete synthetic
native review finalization through actual filesystem/gate code.
