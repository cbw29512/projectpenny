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
permit is never renewed or replayed. Emergency stop blocks new admission and atomically revokes unconsumed permits
via the scheduler pause trigger, including older operator binaries. Resume cannot
restore them. Revocation does not cancel an already admitted task. Model text remains quarantined; delivery still needs exact
review. No authority to spend, contact customers, publish, approve memory or
change policy.

Deployment is deliberately not authorized by this PR. Provisioning SQL creates separate NOLOGIN roles, grants only the required
function owner/operator privileges, and audits effective planner privileges.
It refuses unsafe ambient grants rather than revoking unrelated privileges.
Before live use execute the disposable tests, rehearse provisioning, enable a
restricted login through local Maker provisioning, and certify service isolation. Do not schedule the operator
credential. Existing learning and discovery planners remain independent.
This increment does not provide arbitrary automatic admission of mentor text
or continuous mentor availability.

## Local controls (after rehearsal and provisioning only)

From a trusted release tree, use `python -m penny.mailbox.permit_cli arm ID
--sha256 DIGEST --reviewer UUID --seconds 3600 --confirm`. The reviewer UUID
is a local Maker review identifier. This records the exact approved prompt,
not an immediate inference call. `revoke ID --confirm` remains available
without the mailbox files. The scoped worker uses
`python -m penny.mailbox.permit_worker --config PATH`, where PATH contains
the dedicated planner credentials, never the operator credentials. After
admission, `permit_cli reconcile ID` imports its receipt for the existing
collect/review/send commands. No new daemon enabled by this document.

## Integration order
CI run 46935247344 passed 162 website tests and all Python/PostgreSQL
checks except the contiguous migration sequence check (812 tests total).
The two undeployed mailbox migrations now occupy 103 and 104, immediately
after core migration 102, with identical SQL blob content. Do not renumber
an already-applied migration on a live database. The separate unmerged
sticker PR #5 currently also uses 103–105; it must be reconciled against the
chosen integration order before merging, not combined with duplicate
migration numbers. Neither branch's new migrations are authorized for live
installation by this change. Full CI must pass again before integration.

## Combined integration candidate
For the existing-capabilities integration branch, sticker migrations 103–105
precede the byte-identical mailbox SQL now at 106–107. This supersedes
the standalone PR numbering above. Never rename a deployed migration.
This candidate incorporates pinned PRs 5, 6, 7 and 8 over core 4744763.
No new feature or live deployment. Combined CI and rehearsal must pass.
