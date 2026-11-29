# Continuous productive work, not artificial activity

Maker direction: Penny should be capable of working continuously when eligible
work exists. Hourly review is a business planning cadence, not a requirement
to remain idle until the next hour. The existing inference timer continues
to consume the durable queue. A future bounded selector should check again
after completion, with an idle backoff and per-route quotas. Never start a
second inference or override an uncertain, paused, resting or revoked gate.

Priority lanes:
1. Evidence-backed research: verified external sources through a separately
   approved read-only adapter, not model claims of having searched.
2. Review actual outcomes and propose lessons.
3. Propose differentiated zero-cost opportunities and improvements.
4. Build private prototypes within approved experiment scope.
5. Prepare sales material, distribution options and realistic unit economics.
6. Execute only separately authorized release/sales operations, and record
   actual receipts, refunds, costs and net profit in the existing ledger.

A pending review in one lane should not unnecessarily block other eligible
lanes. No manufacturing tasks, metrics, sales or customer interest to fill
time. Use the existing queue, locks, immutable lineage and independent review
gates. Do not grant a model payment credentials or arbitrary internet tools.

Definition of done for continuous work: tested durable selection across lanes,
bounded backoff, no duplicate admission, verified rest/stop behavior,
measured resource use and recovery, clear blocked/idle reasons and evidence
of useful work. Maker decides whether to enable the optional rest schedule.
Current learning-only permit and hourly/daily caps remain unchanged until
a separately tested, approved runtime change. This document does not
authorize a live deployment or change the pinned identity.

## First multi-lane rehearsal (Maker-only)

`python -m penny.runtime.business_next_cli --config PRIVATE_OPERATOR_CONFIG
--reviewer-id REVIEWER_UUID --confirm` selects one learning request or falls
back to a private discovery draft only on known learning-lane exhaustion.
Existing adapters retain their own transactions and quotas. This is one
explicitly approved invocation, not a globally atomic multi-lane transaction,
standing permit or timer entrypoint. A discovery replay is not new work.
A draft is a hypothesis, not external research or an approved opportunity.
Never give the unattended service operator credentials or install this CLI as
a timer. The next gate is a scoped database admission boundary for discovery,
with separate explicit authorization, race tests and effective ACL auditing.

## Scoped discovery database candidate (migration 090)

A separate expiring `discovery_planner_permit` authorizes only fixed-prompt
private discovery; a learning permit cannot authorize discovery. The no-argument
routine `penny_discovery_plan()` shares the existing scheduler lock, daily
manual discovery key, draft lineage, rolling draft quota and review gates.
It refuses any queued/running work and returns a non-admission status rather
than replaying a daily draft. No external research is implied. The migration
revokes PUBLIC access and grants no runtime role access. Do not install it
on the NucBox yet: separate non-login ownership, explicit operator permit
administration, scoped runtime ACLs, negative privilege tests and protected
clone rehearsal remain required. Maximum permit duration remains 24 hours;
standing authorization is a separate change, not an automatic renewal.

## Discovery authorization and provisioning candidate

After migration 090, the separate `deployment/discovery/provision.sql` must
be rehearsed against a protected clone that already has learning provisioning.
It leaves existing learning grants unchanged, creates separate NOLOGIN roles,
and grants the discovery caller only the no-argument discovery routine.
Only the trusted Maker operator can use the new discovery permit controls:

- `python -m penny.runtime.discovery_authority_cli --config PRIVATE_OPERATOR_CONFIG status`
- `python -m penny.runtime.discovery_authority_cli --config PRIVATE_OPERATOR_CONFIG arm --reviewer-id REVIEWER_UUID --seconds 3600 --confirm`
- `python -m penny.runtime.discovery_authority_cli --config PRIVATE_OPERATOR_CONFIG revoke --confirm`

The maximum permit remains 24 hours. No automatic renewal, external research,
publication or spending is authorized. Do not enable the discovery login or
install a timer yet: actual-login auditing, host authentication isolation,
identity-checked runtime and completion-triggered coordination remain gates.
CI must exercise actual provisioned ownership and cross-lane denial before
any protected-clone rehearsal on the NucBox.

## Discovery runtime candidate

The dedicated `penny.runtime.discovery_tick` verifies Guardian identity and the
actual discovery login's effective ACLs, invokes only `penny_discovery_plan()`,
and rejects invalid receipts before commit. The separate `penny-discover` OS
account must own its private config directory/file; the release and venv must
be root-owned. The service is a oneshot with a 30-second wall-clock limit and
loopback-only network access. The candidate timer retries 60 seconds after the
previous invocation becomes inactive; this is bounded polling, not a completion
hook. It does not change the existing learning or inference services.

Deployment still requires protected backup/clone, migration 090, discovery
provisioning, restrictive database HBA and SCRAM setup, actual-login ACL and
cross-database denial tests, exact root-owned runtime installation and explicit
Maker authorization for one bounded admission/revoke rehearsal. No timer is
installed by this commit. No automatic renewal, research adapter, publication
or spending authority is added. The existing learning planner remains on its
certified release until a separately approved upgrade.
