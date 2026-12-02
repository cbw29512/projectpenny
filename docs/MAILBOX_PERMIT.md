# Exact-message unattended admission increment

Definition of done: an approved exact inbox digest can be staged once, with a
Maker reviewer and finite lifetime. A restricted no-argument worker admits one
eligible private draft only when the existing scheduler is idle, enabled,
certain and outside configured rest. One admission per rolling hour, three per
rolling day; count prior manual mailbox admissions. No new queue or model call.
The local operator can revoke an unconsumed permit, and reconcile an admission
into the existing immutable mailbox ledger. Normal inference handles execution.

Schema: mailbox_work_permit records message UUID, inbox digest, exact prompt,
reviewer, issue/expiry times, revoked flag, task UUID and admission time.
The DB scheduler lock serializes staging, revocation and dispatch. A consumed
permit is never renewed or replayed. Emergency stop blocks new admission;
revocation does not cancel an already admitted task. Stop/start does not by
itself revoke these new permits; integrate revocation into deployment before
unattended operation. Model text remains quarantined; delivery still needs exact
review. No authority to spend, contact customers, publish, approve memory or
change policy.

Deployment is deliberately not authorized by this PR. Before live use create
a separate NOLOGIN function owner with only required table privileges and an
EXECUTE-only login (penny_mailbox_planner), audit effective permissions,
provision the trusted operator's permit privileges, run disposable PostgreSQL
tests including concurrency and privilege denial, integrate emergency stop,
and certify the service account/role separation. Do not schedule the operator
credential. Existing learning and discovery planners remain independent.
This increment does not provide arbitrary automatic admission of mentor text
or continuous mentor availability.
