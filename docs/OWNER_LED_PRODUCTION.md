# Penny — owner-led MacBook production contract

Effective 2026-12-14. This is the current implementation target. The earlier autonomous company, independent AI QC, and cross-host handoff documents are historical; keep their code and evidence, but do not deploy them as active requirements.

## Objective and boundaries

Chris and ChatGPT define the assignment and acceptance criteria. Penny performs the work, uses authorized tools, tests, delivers the actual artifact, and addresses owner feedback until Chris approves. Chris alone makes the final quality/release decision. Penny cannot self-approve, publish externally, incur new costs, or promote old held cards without authorization. No independent reviewer, Research agent, NucBox, NAS, remote model, or ChatGPT session is required for production. Existing network services may be used only when optional and authorized. No new scheduler or agent platform. Use the installed local Hermes profile, native checkpoints, local project directories and existing tools.

## State and data contract

One assignment record contains assignment ID, objective, owner-approved acceptance criteria, allowed inputs and output directory, explicit exclusions, revision number, status, artifact paths and SHA-256 hashes, test commands/results, unresolved limitations, and owner feedback/decision. Keep source and test evidence locally; no secrets in Git or delivery reports. Preserve prior revisions. States: assigned -> building -> testing -> awaiting_owner; owner feedback -> building on the next revision; owner approval -> approved; an unresolved blocker -> blocked with evidence and a concrete request. No model-generated approval and no fixed one-retry cap. A new assignment is distinct from a revision of an existing assignment. External release is a separate owner decision.

## First production acceptance — existing profit calculator

Use the existing calculator, not a new application or a rewrite. This is a proposed first assignment for owner authorization, not an instruction to release the held legacy card.

1. Locate the actual MacBook-local calculator workspace. Report the exact path and existing files; if missing or ambiguous, stop and ask Chris. Keep the original candidate and historical evidence unchanged; use a separate local revision directory for changes.
2. Inspect its existing contract, index.html, test.js and VERIFICATION.md (if present). Reuse existing product logic and tests. Run the existing Node test command and retain actual stdout, exit code and version. Prior physical evidence was 18/18 Node checks plus functional/layout checks; it is historical, not fresh evidence.
3. Check normal input, zero sales, invalid inputs, fee/expense handling, and visible output against the existing specification. Correct evidenced defects only; rerun the suite after changes. If browser tooling is not available locally, state the limitation and provide manual steps for Chris rather than depending on NucBox or inventing a browser result.
4. Deliver the runnable artifact and verification report on the MacBook. Include exact file paths, hashes, commands, outputs, changes, limitations and instructions to open the product. Mark awaiting_owner, not approved.
5. Apply Chris's feedback as a new revision, retest and resubmit until Chris approves. Never automatically publish, charge money or mutate historical QC records.

Definition of done for the workflow: an actual local assignment is executed, its artifact is opened by Chris, its test evidence is reviewed, any requested correction is delivered, and Chris approves. Demonstrate operation without NucBox as a dependency. A repository commit, Hermes installation, or a successful email test alone is not this result.

## Commissioning

Previously reported Hermes v1.0.3 local installation and gateway startup must be distinguished from verified production. Begin with the existing Penny profile in the existing local projects directory; use a fresh checkpointed session. Do not reinstall or modify an already-working runtime just to run the first assignment. Record the actual outcome and any missing capability before implementing repairs. Existing protected legacy queues and archived QC patches remain untouched. Optional owner notifications are useful, but no external mailbox, NAS or delivery service is a prerequisite to local artifact delivery.
