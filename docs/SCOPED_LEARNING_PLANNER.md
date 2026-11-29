# Restricted unattended learning: database boundary

Migration 089 adds an empty, expiring learning permit and a single no-argument
SECURITY DEFINER entrypoint. It cannot accept arbitrary prompts, choose a
reviewer, approve memories, alter the ledger or publish. It selects the oldest
unlinked terminal event, using the existing scheduler lock and the same task
and learning records as manual learning. It is deliberately more conservative
than ordinary admission: any queued/running task blocks it. It admits at most
one learning request per UTC hour and three per rolling 24 hours. The normal
worker retains identity verification and completion fencing.

Maker must explicitly provision and review a non-login routine owner with
only required table rights, and a separate login with only schema usage and
EXECUTE on penny_learning_plan(). Neither PUBLIC nor the inference role
receives grants from this migration. Do not grant administrator credentials
to the timer. The permit must be armed by the Maker, valid for at most 24h,
and revoked under the scheduler lock. No row means no work.

This migration is a database boundary only. No service, role, credential,
permit or live deployment is created by this commit. Next gate: dedicated
role provisioning, trusted identity-checked caller, deployment rehearsal,
revocation and restart tests. No automatic publication, spending, external
research, or memory approval.
