# Penny learns from every failure

Owner directive: Penny must get better after every production failure. Chris is the sole final QC and publication authority. Never invent progress, successful tests, root causes, or acceptance.

## Definition of learning

1. Preserve the original product and its observable failure evidence.
2. Preserve the owner's exact requested changes or rejection reason when provided.
3. Diagnose a root cause from actual artifacts or logs, or leave it unresolved.
4. Add a reusable preventive check to the existing production workflow/checklist/skill.
5. Test the corrective check against the observed failure and preserve evidence.
6. Before subsequent jobs, retrieve the relevant lessons and apply the checks; do not blindly repeat a failed generation.
7. Produce a distinct revised deliverable, validate it, and submit it to Chris. Only Chris decides whether creative quality is acceptable.

Persistent learning means improved workflow and checks, not an unsupported claim of automatic model weight training. A worker-reported corrective check does not confer owner approval or publication authority.

## Durable evidence

The private ReviewQueue/.learning directory stores immutable failure and lesson JSON records.
The periodic dispatcher backfills all recorded owner rejections or changes requests. Repeated scans do not duplicate one owner decision. A failed submission records its diagnostic; distinct technical/production attempts are preserved even when their error text matches.

An internal renderer failure must be reported by the production worker, since the review service cannot observe every renderer operation. A failure with no proven cause remains NEEDS_DIAGNOSIS.

From the project checkout, the worker can use:

    /usr/bin/python3 -m penny_originals.learning_cli --queue-root "$HOME/Penny/Deliverables/ReviewQueue" list
    /usr/bin/python3 -m penny_originals.learning_cli --queue-root "$HOME/Penny/Deliverables/ReviewQueue" failure --help
    /usr/bin/python3 -m penny_originals.learning_cli --queue-root "$HOME/Penny/Deliverables/ReviewQueue" lesson --help

The failure command returns an actual failure ID. Link a lesson to that ID and supply a supported root cause, reusable preventive check, and concrete verification evidence. Never include credentials or secrets in evidence.

Future regenerated jobs receive these instructions automatically. For already-dispatched or manually assigned production jobs, ensure the worker explicitly reads this contract and the prior learning store. Live worker use must be verified; storing records alone does not prove learning.

