# Candidate unattended learning service

The live NucBox remains on its certified release until this candidate passes
CI and a separate local rehearsal. Use a new OS account (penny-learn), a new
database login (penny_learning_planner) and a distinct non-login routine owner
(penny_learning_owner). The owner needs SELECT on scheduler_control,
inference_runtime, learning_planner_permit, work_task, experiment_learning,
business_experiment_event, business_opportunity; UPDATE on the first three
only for row locking; INSERT on work_task and experiment_learning; EXECUTE on
penny_bridge_rest_closed(boolean,bigint). The caller must have only public
schema usage and EXECUTE on penny_learning_plan(). No database CREATE or TEMP,
role memberships, direct table/sequence grants, other application namespace
access or extra executable public routines. Verify effective PUBLIC grants.
Changing PUBLIC TEMP affects other roles in the Penny database; rehearse
compatibility before revocation. Do not reuse operator or inference secrets.

The tick validates the pinned identity, local DSN and actual login ACL, then
invokes only the no-argument routine. Hourly systemd candidate is intentionally
not installed or enabled. No missed-hour catch-up; an expired or revoked permit
admits no work. Both the SQL entrypoint and the service must be tested with the
actual restricted login, including negative privilege checks. Existing
inference handles accepted jobs independently. Service logs status and task
UUID only; no prompts or credentials. The release and virtualenv must be
root-owned and the config parent and file owned by the new OS account.

Next: transactional provisioning and separate permission rehearsal on the
NucBox, then explicit Maker arm and bounded live test. This is learning only,
not automatic discovery or prototype review. No spend or website activation.
