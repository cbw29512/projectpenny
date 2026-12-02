# Scoped result collection

Objective: after a locally permitted task is admitted, automatically import
its exact admission receipt and terminal result into the existing immutable
ledger. State: no permitted task -> queued/running -> collected draft ->
manual reviewed delivery. Failure/expiry/cancellation uses fixed failure text.

The collector takes a message UUID and canonical inbox digest, not an arbitrary
task ID. The SQL routine verifies permit, task key, private ownership, exact
prompt and revocation before returning only the scoped outcome. The draft
builder is shared with the supervised adapter; no network delivery is added.

Deployment remains blocked until the separate collector login is provisioned
with EXECUTE on only penny_mailbox_collect(uuid,text), the routine owner is
granted the required outcome columns, and effective privileges are audited.
Do not schedule the operator credential. The current local ledger shares its
Unix owner with the GitHub token and operator config: isolate those credentials
from a scheduled collector before enabling it. The code itself never opens
those credentials. Rehearse the migration and worker in disposable PostgreSQL.

## Provisioning increment
`deployment/mailbox/provision-collector.sql` now prepares a separate NOLOGIN
collector after the planner provision, assigns the exact routine to the
restricted owner and grants only necessary outcome columns. Effective grant
audit aborts on unsafe ambient privileges instead of modifying other apps.
No production run or login enablement. Four migration-complete database tests
cover exact digest binding, failure redaction, prompt mismatch and denial of
direct table/planner access. The tests exercise the scoped SQL routine, not
the deployment script's full audit; rehearse that separately. Unix isolation,
credential provisioning, and a complete successful CI run remain required.

## Oversize answer isolation
The shared draft builder now has no DB or network dependencies. Exact
successful text that cannot fit the strict mailbox envelope returns
content_review_required in the collector, leaves the admission and full
database outcome intact, and does not block other authorized assignments.
It creates no outbound draft or fabricated response. Conflicting receipts,
invalid task evidence and identity errors still fail closed. Local review
must resolve oversized answers; no automatic truncation or disclosure.

## Combined release-candidate rehearsal
Integration commit 1e837d8 passed 821 Python/PostgreSQL and 162 website tests
(CI 46947592185). That run did not execute the real mailbox provisioning SQL.
The added test_mailbox_upgrade_provision.py rehearses upgrading a disposable
102-migration database, preserving a prior task/outcome, applying remaining
migrations and all six actual learning/sticker/mailbox provisioning scripts.
It checks restricted NOLOGIN roles, exact admission and outcome retrieval,
cross-role denials and stop revocation. A synthetic terminal result tests the
SQL boundary only; no live inference, external delivery, OS isolation or
physical NucBox restore has been certified. New CI is required.

## Receipt/credential boundary correction
The scheduled collector now requires an explicit existing private receipt
root and rejects known credential files, including symlinks, and a collector
configuration within that root. Manual mailbox poll/send accept a separate
--transport-root; old manual invocations retain their existing default.
This is a fail-closed deployment preflight, not proof of Unix isolation.
No credentials or existing receipts are moved automatically. Before enabling
any timer, rehearse receipt migration without loss, protect the transport
and operator credentials from the collector's OS identity or sandbox,
and verify the actual service's access denials and exact task flow.
