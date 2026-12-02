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
