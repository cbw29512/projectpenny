# Local business planner execution

The planner CLI is a trusted Maker-side entry point, not an inference-worker
capability or website endpoint. It invokes the existing transactional hourly
planner exactly once and prints allowlisted decision metadata. No direct model
call, new queue, automatic approval, spending or internet access.

Run from a verified candidate release after migration 073 is installed:
    python -m penny.runtime.planner_cli --config PRIVATE_OPERATOR_CONFIG --reviewer-id APPROVED_REVIEWER_UUID --confirm

Use the existing authorized reviewer identity, not a new fabricated identity.
The DB hour key prevents duplicate admissions. Paused, busy and review-required
outcomes can be valid recorded decisions; blocked, denied and admission-refused
return nonzero. An overdue outcome does not resolve the experiment.

Do not install a timer with operator credentials under the inference worker.
First certify a manual local run, then design a scoped planner principal and
unattended service with bounded admission authority and emergency stop.
No website dependency, no deployment, no automatic timer enablement.
