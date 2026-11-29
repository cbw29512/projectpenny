# Maker-only learning planner provisioning

Definition of done: migration 089 and candidate code pass CI; protected clone
rehearsal, effective ACLs, actual login and permit/revoke checks pass; Maker
approves the live install. No changes to inference credentials or public site.

1. On a fresh protected upgrade clone, apply 089 if absent. Review existing
   DB roles and PUBLIC grants. Run deployment/learning/provision.sql using
   postgres and psql -X -v ON_ERROR_STOP=1. It creates two NOLOGIN roles (or
   accepts only matching safe NOLOGIN roles), grants the owner narrow access,
   and verifies effective caller privileges. Failure rolls back the script.
2. The script removes PUBLIC TEMP on the target database and preserves TEMP
   for the existing three Penny roles if they previously had it. This may
   affect other clients of that database; review first. It does not change
   other databases. Rehearsal grants are database-local; roles are cluster
   global. Do not enable login until live provisioning and access review.
3. Run the same reviewed script on live penny only after the rehearsal
   passes and a verified backup exists. Review pg_hba and CONNECT permissions
   for other databases: do not expose this new login outside penny/loopback.
   Set the password interactively with psql's password command, then enable
   LOGIN only after network/database access restrictions are verified. Keep
   secrets out of SQL files, command arguments and logs.
4. Create penny-learn OS account and private config using protected paths
   described in LEARNING_SERVICE.md. Use actual certified release paths in
   the systemd candidate, without changing other services. Test one invocation
   with no permit, then arm an explicitly bounded permit, test one admission,
   and revoke. Verify no direct privileges with the actual login.
5. Trusted Maker operator (not the service) can use:
   python -m penny.runtime.learning_authority_cli --config PRIVATE_CONFIG status
   python -m penny.runtime.learning_authority_cli --config PRIVATE_CONFIG arm --reviewer-id REVIEWER_UUID --seconds 3600 --confirm
   python -m penny.runtime.learning_authority_cli --config PRIVATE_CONFIG revoke --confirm
   The hourly timer should be enabled only after this rehearsal. Permit
   expiry stops new learning admissions; it does not cancel accepted work.
   Do not auto-renew a permit or widen credentials to keep the queue full.

No command in this commit creates a live permit or installs a running timer.
The separate local planner login is deliberately not an operator account.
