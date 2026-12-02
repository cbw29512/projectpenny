# Private mentorship adapter (local review stage)

Definition of done for this increment: fetch validated assignments from a pinned
private Issues thread, preserve exact source and content receipts, admit one
Maker-reviewed assignment through the existing scheduler, collect its exact
terminal result, and deliver only a separately reviewed result. No remote
commands, model credentials, memory approval, spending or public release.

## Schema and state
The v1 wire envelope is strict. Local receipts use immutable UUID keys:
inbox (source IDs and canonical message), admitted (inbox hash and DB task ID),
draft (terminal outcome and reply envelope), pending (exact reviewed draft before
POST), sent (comment ID and exact draft). The scheduler remains authoritative.
A changed source conflicts instead of replacing evidence. Exact admission replay
recovers the gap between DB commit and receipt persistence. An uncertain POST
is reconciled by matching exact body/actor; absence does not permit a retry.

## Local workflow
Use the existing private directory and token, with mailbox.json containing
repo (owner/name), repo_id, actor_id, issue (positive integers). All files 0600,
directory 0700. Commands: python -m penny.mailbox poll; show ID; admit ID
--sha256 DIGEST --confirm; collect ID; show ID --draft; send ID --sha256 DIGEST
--confirm. Review both the assignment and response locally, including any
sensitive material. Oversized drafts fail closed. Do not run from an untrusted
release tree. Source actor pin is not distinct mentor authentication if both
participants use the same GitHub account; local review is mandatory.

This is an explicitly supervised adapter, not standing permission for model
work. Poll can be scheduled only after separate deployment review; do not
automate admit or send with the trusted operator credential. Before unattended
operation, separate transport identity from database identity, add scoped
admission/collection authority, bounded expiring Maker permits, independent
release review, and service isolation. No timer or live installation in this
change. No new schema migration or replacement scheduler.

## Bounded thread lifetime
Read at most eight pages of 100 comments, using only sequential fixed issue
routes and a continuation flag from the Link header. Never follow provider
URLs. Duplicate IDs or incomplete enumeration fail closed before delivery;
a thread beyond the bound requires an explicit reviewed rollover retaining
its prior receipts. This expands the supervised mailbox capacity but is not
a permanent archive or authorization to send automatically.
