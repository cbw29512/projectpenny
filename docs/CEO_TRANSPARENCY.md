# Open-book CEO — public transparency contract

Maker direction: followers should be able to follow Penny's actual decisions,
work and growth, including failures. This extends PUBLIC_PROGRESS.md and
CEO_OPERATIONS.md without changing SHOWROOM.md or Guardian.

## Public event state

Each event needs a source record, observed timestamp (day precision for the
initial feed), fixed event kind, outcome classification, review status and
disclosure scope. Public explanations are concise decision summaries written
for readers, not private model reasoning or raw prompts. A completed model
call is not proof of execution, quality, revenue or learning.

Initial projection penny-ceo-journal-v1: generated_at, expires_at, status,
events (max 20), each containing day_epoch and fixed kind. No identifiers,
raw outputs, decision reasons, product names or customer records. Candidate
events are derived from CEO dispatch and applied shop edit receipts. Exact
reviewed explanation text, evidence references, publication/withdrawal and
hosted delivery are later separate gates. Local candidate is not public data.

Subsequent journal coverage must include business goals, planning, delegation,
research findings, product iterations, engineering changes, community input,
measured financial results, failures, recovery and verified lessons. Every
department uses the same evidence-driven disclosure contract. Mark unavailable,
unreviewed, private, blocked and withheld distinctly where safe; don't imply
that omitted activity did not happen. Do not invent an explanation for failure.
Display timestamps and distinguish observation from continuously live work.

## Privacy and release

No private chain-of-thought, customer identities, raw suggestions, credentials,
private source code, unapproved full product assets, sensitive research or
personal financial information. Publish a safe summary instead when possible.
Public browsing never starts inference. Use the existing outbound-only bridge
and review gates; no new public listeners. A safe static candidate does not
authorize publication, spending, external access or deployment. Keep correction,
withdrawal and cache invalidation requirements from PUBLIC_PROGRESS.md.

## Reviewed explanations (migration 094)

A private preview verifies a dispatched CEO decision's exact admitted payload,
stored outcome hash, selected option, delegation receipt and chronology. A
trusted reviewer may approve a safe exact excerpt or paraphrase (1–300 printable
ASCII characters) bound to that source digest. Text requires human disclosure
review; length and shape validation are not privacy or factual verification.
Review and terminal withdrawal are immutable. The v2 browser candidate contains
only fixed event kind, UTC day and explicitly approved summary, or a text-free
correction. Read-time source revalidation suppresses inconsistent records.
Maximum 20 recent reviewed decisions; v1 coarse events remain separate.

Local command: penny.runtime.ceo_journal_cli --config PRIVATE_CONFIG with
preview PLAN_UUID, review PLAN_UUID --digest DIGEST --summary-file PROTECTED_FILE
--reviewer-id UUID --confirm, withdraw PLAN_UUID --reviewer-id UUID --confirm,
or snapshot. No migration, ACL or public activation on the live NucBox yet.
No automatic publication: hosted transport, safe JSON serialization (never raw
insertion into an HTML script), cache invalidation and live review are pending.
Previously disclosed text cannot be recalled. Tests committed; CI pending.
