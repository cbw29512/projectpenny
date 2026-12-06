# Project Penny company rollout tracker

Status: staged, not installed. This tracks engineering qualification, not
business task state. Hermes remains the only task authority.

| Gate | Current evidence | Remaining acceptance |
|---|---|---|
| C01 roles | Specialization contract | Reconcile prior command-center scope before commissioning |
| C02 proposal handoff | Pure planner, eight synthetic test cases | Exact-head CI and live authenticated fenced application |
| C03 research | R001 supervised assignment contract | Verified live retrieval and evidence |
| C04 independent review | Existing QC evidence gate; proposal receipt binding | Actual correction and verified proposal round trip |
| C05 Penny decision | Planner selection/rejection/deferral | Real decision with archived rationale |
| C06 knowledge | Existing learning policy | Private evidence archive and retrieval from later tasks |
| C07 recovery | Existing recovery policy | Actual bounded repair, owner escalation and resume |
| C08 dashboard | Three-agent candidate and queue projection | Qualified proposal, comms, learning, recovery and results feeds; physical screen |
| C09 deployment | No changes to installed services | Staged deployment, rollback and live verification |

Dashboard labels are not proof of execution. A Research assignment is not
model activity; a blocked task is not automatically an owner dependency.
Proposal counts, learning, communications and business results remain unknown
until their authoritative private record exporters are qualified.

Track exact commit, CI run, actual observed outcome, failure reason and next
action at every gate. Do not put private business evidence, prompts, secrets
or financial records in Git. Preserve P01 as a separate qualification gate.

CI runs are enabled for the draft branch. No green claim until exact-head
results are observed. No new worker or scheduler is commissioned by this PR.
