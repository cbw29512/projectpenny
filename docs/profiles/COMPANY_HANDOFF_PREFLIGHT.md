# Company handoff preflight

Status: offline candidate, not commissioned. No Hermes runtime mutation, new
scheduler, role permissions, public action or P01 change is authorized here.

The pure planner in penny/runtime/proposal_handoff.py uses existing digest
validators and a trusted snapshot. Its output is an intention, not proof of
delivery, independent verification, or a task transition. It must never be
exposed as an agent-controlled authority. The future adapter supplies a
verified principal/role, current Hermes task/run, private proposal and
revision records, exact QC message receipt, applicable authority and bounded
correction budget. Commit state and receipt together using the current
scheduler fence; reconcile ambiguous outcomes before retry. An exact replay
must not create another assignment. The private archive stores evidence,
decision reasons and recovery lessons; Git contains synthetic fixtures only.

Run from a clean checkout with the existing Python environment:
`PYTHONPATH=. python -m unittest discover -s tests -p test_proposal_handoff.py -v`.
Also run the existing offline suite (`bash scripts/qualify_qc.sh`) before any
integration. The existing workflow branch filters do not cover this draft.

## Target acceptance (not satisfied by synthetic tests)

1. Preserve the active P01 board, services and settings. Confirm the current
   owner-approved department rollout scope before enabling any new worker.
   The earlier command-center scope excluded NucBox AI; specialization stages
   Research separately and does not itself install that change.
2. Identify the exact installed Hermes revision, authorized private archive,
   task/run identities, role transport and trusted reviewer execution path.
   Record an approved correction budget. No invented task IDs or permissions.
3. Execute the existing R001 research-only assignment in an authorized
   isolated scope. Retain actual tool evidence and report digest privately.
   Verify independent retrieval/checks without giving the QC model network
   or shell access.
4. Demonstrate an actual Research -> QC -> Research correction -> QC ->
   Penny decision. Use a deliberate synthetic unsupported claim in a separate
   test case to exercise rejection; do not pass it off as market research.
   Record message IDs, task/run identities, revision hashes, QC findings,
   receipts, decision reasons, and timestamps. Acknowledgments do not pass.
5. Replay an accepted message; show no second assignment. Submit an old
   revision, wrong role, wrong authority, invalid receipt, exhausted budget
   and stale fence; show rejection without an unauthorized state transition.
6. Demonstrate an authorized reversible recovery and one genuinely unresolved
   dependency. Escalate only authenticated blocked Hermes work to Needs Chris,
   retain attempted repairs and the specific owner action, and verify resume.
7. Verify the dashboard read-only projection: Research proposals, QC status,
   Penny decision, all three agents' actual activity, and red Needs Chris.
   Keep private evidence, prompts, paths, credentials and raw logs off the feed.
   Missing/stale data is unknown, never invented. Preserve existing routes.

No automatic handoff or new scheduling until target evidence satisfies these
gates and the owner-controlled scope is reconciled. The P01 acceptance gate
remains separate. This preflight does not qualify the live transport.
