# Local continuous improvement rehearsal

Use only a CI-certified staged release and the existing trusted private operator
config. Do not run with the restricted inference worker credentials. Verify the
actual migration set, split routine/view ownership and permissions before
cutover. Stop only the Penny inference timer during authorized database changes;
verify no active cycle and preserve a restorable backup. Do not activate public
transport or alter unrelated services. This is a runbook, not an installer.

## Learning commands
```
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG list
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG learn EVENT_UUID --reviewer-id REVIEWER_UUID --confirm
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG approve-lesson TASK_UUID --reviewer-id REVIEWER_UUID --review-ref private:review --evidence-file PRIVATE_EVIDENCE --content-file EXACT_REVIEWED_TEXT --retention-seconds 86400 --confirm
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG followup ROOT_UUID --reviewer-id REVIEWER_UUID --confirm
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG compare BEFORE_UUID AFTER_UUID
```
The learning worklist shows up to twenty recent terminal events, including
unrequested, queued/running, candidate awaiting review, approved, expired,
revoked and no-candidate states. No lesson text or member data in the list.
Read the exact quarantined candidate through the trusted local database
operator, independently review against original evidence, and use private
0600 evidence/content files (content bytes must match exactly, no extra
newline). Approval requires actual review, not fabricated evidence. Existing
memory retention, inference and scheduler restrictions remain active.

Finish the current approved business cycle before launching a new one. Review
real market evidence, promote and start the proposal, generate and inspect
the sticker prototype using the existing stickers CLI, record independent
quality and real experiment outcome, request and review its lesson. Then
admit a follow-up, verify claim-time memory recall, independently review
promotion, and compare measurements where conditions match. No public launch,
additional spending or invented results. Record actual service state and
backup/restore evidence for local certification. CI and live rehearsal pending.

## Split-owner deployment dependency repair (088)
Migration 088 repairs only the newly required table privileges for the actual
existing SECURITY DEFINER owners. It does not grant any new worker permissions,
change routine owners, install services or grant operator table privileges.
Verify owners are trusted and distinct from the inference login before applying.
Inspect the existing operator's effective grants separately. The regression test
models split ownership and checks the new dependency ACLs, not full live role
certification. CI pending. Do not deploy until the exact release is certified.
