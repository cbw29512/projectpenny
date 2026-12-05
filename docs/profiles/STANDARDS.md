# Product quality standards

Version: 1.0-candidate. Shared reference. The owner-approved versioned
product contract supplies exact acceptance criteria; these general standards
do not silently add or replace criteria for an existing review.

## Contract before implementation

Define the intended user, deliverable, inputs/outputs, state and schema,
acceptance criteria, tests, artifact allowlist, rights constraints, and
required authorizations. Use an approved contract version. Split compound
criteria into separately testable requirements. Map objective execution
criteria to independent check IDs and semantic criteria to permitted artifacts.

## Delivery evidence

A submission identifies the task and producer run, immutable revision,
manifest, SHA-256 digests, contract ID/version and actual test evidence.
Include reproducible instructions, usage limitations, and required license
and attribution information. Exclude credentials and private user data.
Do not use placeholders to conceal incomplete functionality.

For software: explicit state/schema, validation, meaningful error logging,
bounded resource use, reproducible tests, and modular Python (split files
above 150 lines). Reuse proven architecture; preserve existing services.
Where applicable, independently exercise the actual UI or target runtime,
not just the existence of code. A test file is not evidence of a test run.

For documents and puzzles: verify source accuracy, completeness, layout,
answer keys and intended format; inspect actual rendered/printed output
when that is a requirement. For commercial copy: verify claims and rights;
distinguish estimates, planned features and actual product capabilities.

## Acceptance

Penny must test and repair within authorized scope before submitting.
The independent reviewer checks only the approved contract and exact
submission. Missing evidence blocks; an evidenced defect fails; a pass
requires the final evidence gate. A changed revision requires a fresh review.
Do not replace independent QC with producer self-assessment.

A QC pass is product acceptance evidence, not approval to publish, spend
or contact customers. Report untested capabilities explicitly.
See [QC evidence integrity](../QC_EVIDENCE_INTEGRITY.md) and AUTHORITY.md.
