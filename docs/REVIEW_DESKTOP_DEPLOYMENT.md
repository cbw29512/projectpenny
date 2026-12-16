# Penny Review desktop deployment

## Production dashboard

The authenticated home page partitions production evidence into four sections:

- Needs Your Review: awaiting owner decision, with accessible review assets and any required revision receipt.
- Working Queue: recorded queued requests and fresh confirmed non-blocked worker states. Running count is separate from waiting work.
- Needs Attention: blocked or unknown worker state, stale or missing board evidence for dispatched work, invalid or incomplete review packages, and worker completion without a verified handoff.
- Finished: closed owner reviews and verified revision handoffs, not a count of published or owner-approved products.

An unlinked terminal production task cannot establish a finished product. A closed review or verified replacement submission is not publication. The owner is the only final reviewer.

The existing 60-second regeneration dispatcher also calls the read-only
Hermes CLI task-list command and atomically writes a private, minimal board
snapshot to the queue root. The UI matches regenerations by the returned task
ID, not by the title. Unlinked board tasks appear in the production queue only when explicitly named `Penny Originals production:` or `Penny Originals regeneration:`. All other historical or unrelated tasks remain visible in the separate, collapsed Other Hermes board tasks section; no task is automatically changed or cancelled. A missing or stale board snapshot is identified explicitly. A snapshot older than three minutes (or implausibly in the future) cannot establish running work; prior worker statuses are labeled unconfirmed. Recorded regeneration requests remain visible. The home page refreshes every
15 seconds. No changes to the NucBox tunnel or Windows shortcut are required.

Update the MacBook checkout with a fast-forward pull and restart only
`ai.penny.review-server` via launchctl kickstart. The periodic dispatcher uses
the updated checkout on its next run; reinstalling is unnecessary and would
rotate the owner password.

### Verify actual website counts

From the same MacBookAI checkout, refresh the read-only worker snapshot, capture confirmed run failures, and print the dashboard projection:

    /usr/bin/python3 -m penny_originals.worker_failure_capture \
      --queue-root "$HOME/Penny/Deliverables/ReviewQueue" \
      --hermes-bin "$HOME/.local/bin/hermes"
    /usr/bin/python3 -m penny_originals.dashboard_audit \
      --queue-root "$HOME/Penny/Deliverables/ReviewQueue"

Compare the printed counts and task IDs with the browser after refreshing. A null running count means the board is unavailable or stale, not zero worker activity. The audit is a read-only projection of the same validated state as the website. It does not prove a render or the creative quality of its output. Confirm the actual render/review lifecycle before releasing blocked jobs.

### Progress telemetry

A fresh reported running task without measurements shows an indeterminate progress indicator; it is not proof that rendering has started. Blocked, queued, or unconfirmed tasks show historical measured progress as text, not an active progress bar. A progress report older than three minutes (or implausibly in the future) is also displayed as historical, even when the worker reports running.
The worker can report a fixed number of completed job milestones, or the
completed frames/scenes in a single stage, using the task ID assigned by Hermes.

    cd "$HOME/Penny/Applications/projectpenny"
    /usr/bin/python3 -m penny_originals.production_progress \
      --queue-root "$HOME/Penny/Deliverables/ReviewQueue" \
      --task-id t_ACTUAL_TASK_ID --stage "Rendering scenes" \
      --completed 3 --total 7 --unit milestones --scope job

The example numbers are illustrative; workers must use measured counts.
Scope `job` means the fraction of actual job milestones, not estimated elapsed
time. Scope `stage` is the fraction of measured units in just that stage.
Each update is atomic and keyed to the actual Hermes task ID. Future regeneration
task instructions request these updates; existing running tasks may not report
them until their production workflow supports the reporting API. No percentage
implies acceptance or permission to publish.

### Verified regeneration completion

A regeneration is completed only when the replacement is submitted with a
validated revision receipt. The worker must supply the original review job ID
and the actual dispatched Hermes task ID when submitting a new validated render:

    /usr/bin/python3 -m penny_originals.submit_render \
      --render-root "$HOME/Penny/Deliverables/new-render" \
      --queue-root "$HOME/Penny/Deliverables/ReviewQueue" \
      --job-id new-unique-review-id --title "Revised story" \
      --parent-job-id ORIGINAL_REVIEW_JOB_ID --task-id ACTUAL_HERMES_TASK_ID

The original source hash and task must match the saved regeneration request.
Identical video AND captions are refused as an unchanged revision. The verified
replacement manifest is atomically published after the media and technical report
are prepared. It enters Needs Your Review; the original work item moves to
Finished with a direct replacement link, not an approval. A worker that closes
without a verified replacement remains visible in Needs Attention.
Owner decisions are disabled for linked replacements with invalid evidence or awaiting review packages with unavailable required review assets.

The currently dispatched legacy job may not contain these new submission flags.
An unlinked submission must not be guessed to be its replacement; preserve it
and verify lineage against the actual worker output before reconciling it.

## Network path

The Windows desktop shortcut opens the local browser review UI through this private path:

    Windows desktop → SSH tunnel to NucBox → SSH tunnel to MacBookAI → review server

- MacBookAI review server: 127.0.0.1:8789 only.
- NucBox reverse-side listener: 127.0.0.1:18789 only.
- Windows local browser endpoint: 127.0.0.1:8789.
- No review web port is exposed to the LAN or internet. SSH is the only network transport.
- The Windows SSH client must connect non-interactively to spare@192.168.50.50.
- The NucBox SSH key must connect non-interactively to chriswilson@192.168.50.59.

## 1. MacBookAI — install the review server

Clone this branch if it is not already installed:

    mkdir -p "$HOME/Penny/Applications"
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$HOME/Penny/Applications/projectpenny"

Install the persistent LaunchAgent and create the review queue:

    cd "$HOME/Penny/Applications/projectpenny"
    bash deploy/macos/install_review_server.sh "$HOME/Penny/Deliverables/ReviewQueue"

The installer creates a random owner password and prints it once; rerunning it rotates that password. Routine updates require only a fast-forward pull and review-server restart, not a reinstall. Save it in a password manager. The configuration file is stored with mode 0600 at ~/Penny/Config/review-server.env. Do not put the password in Git, chat logs, or the desktop shortcut.

The review server and regeneration dispatcher are both installed as persistent LaunchAgents. They start with an empty queue and remain available while Penny produces the first review package. The dispatcher checks for owner regeneration requests every 60 seconds and creates an idempotent task on the existing Penny Kanban board; Hermes remains responsible for executing the creative work.

Check the service:

    launchctl print "gui/$(id -u)/ai.penny.review-server"
    curl -fsS http://127.0.0.1:8789/health

The health endpoint requires authentication. A 401 response without credentials is expected and confirms the service is responding.

## 2. NucBox — install the SSH tunnel

Clone the same branch on the NucBox:

    mkdir -p "$HOME/Penny/Applications"
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$HOME/Penny/Applications/projectpenny"

Install the user service:

    cd "$HOME/Penny/Applications/projectpenny"
    bash deploy/nucbox/install_tunnel.sh

Check the tunnel:

    systemctl --user --no-pager --full status penny-review-tunnel.service
    ss -lnt | grep 18789

The tunnel listener must remain bound to 127.0.0.1. Do not change it to 0.0.0.0.

## 3. Windows desktop — install the icon

Clone the branch to a stable local path (Git for Windows and OpenSSH Client must be installed):

    $Root = Join-Path $env:LOCALAPPDATA "PennyReview\projectpenny"
    New-Item -ItemType Directory -Force -Path (Split-Path $Root) | Out-Null
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git $Root
    & "$Root\windows\Install-PennyReviewShortcut.ps1"

This creates Penny Review.lnk on the Windows desktop. Double-click it to establish the SSH tunnel and open the browser queue. The browser will request the owner password generated on MacBookAI.

The launcher writes connection diagnostics to %LOCALAPPDATA%\PennyReview\tunnel.log.

## 4. Render submission and regeneration handoff

The existing Penny motion-story deliverable contract is supported directly. A completed deliverable directory contains result.json, preview.mp4 and captions.srt. The submission adapter checks the result schema, awaiting-owner state, approval/publication flags, technical-inspection status, and both SHA-256 digests before creating the review package.

After a render completes, Penny submits it with:

    cd "$HOME/Penny/Applications/projectpenny"
    /usr/bin/python3 -m penny_originals.submit_render \
      --render-root "$HOME/Penny/Deliverables/garden-motion-story-01" \
      --queue-root "$HOME/Penny/Deliverables/ReviewQueue" \
      --job-id "garden-motion-story-01-r1" \
      --title "Garden Motion Story"

Use a new unique job ID for each render. The example directory is the already-confirmed 1080×1920 motion-story deliverable; do not submit LTX candidate-only files as finished videos.

When you select Regenerate with reason in the browser:
1. The review server records the reason and immutable source-video digest.
2. The MacBook LaunchAgent scans the queue every 60 seconds.
3. The dispatcher verifies the source digest and creates one idempotent task on the existing penny-business Hermes Kanban board, assigned to Penny.
4. Penny receives the exact reason and the original source/review package locations, then uses the existing creative-production workflow.
5. Penny creates a new deliverable and submits it through penny_originals.submit_render for another owner review.

The dispatcher does not call a renderer itself. Hermes is the existing production worker. A failed task-creation attempt is recorded with learning evidence and remains QUEUED until three dispatch attempts have failed. Then it becomes DISPATCH_FAILED and is shown as needing attention. After diagnosing the failure, the owner can explicitly retry the package with `python3 -m penny_originals.dispatch_regeneration --package /absolute/path/to/package --retry-failed` on MacBookAI. This limit concerns task creation, not video rendering. Idempotency prevents duplicate tasks if the process fails after Hermes creates the task but before the request state is saved.

## 5. Remaining end-to-end qualification

The review UI, decision records, verified submission adapter and automatic regeneration-task handoff are implemented in the repository. The complete loop still requires deployment on the actual MacBookAI, NucBox and Windows desktop, followed by a real render → browser review → regenerate → new review test.

The actual worker task must use the existing Penny creative-production workflow and installed skills. Do not replace the existing renderer. Do not upload, publish, overwrite source assets, or allow Penny to approve her own work. Approval means owner acceptance only; publication remains a separate manual owner action.



The review UI, owner decision records and regeneration request file are not by themselves a complete production loop. The actual MacBookAI production worker must:

1. Call penny_originals.prepare_review.prepare after a completed render, passing the final MP4, real captions, queue root, unique job ID and title.
2. Monitor regeneration-request.json for QUEUED requests.
3. Verify the source video SHA-256 before using it.
4. Feed the recorded owner reason into the existing creative workflow; do not replace the existing renderer.
5. Produce a new unique review package. Never overwrite the previous review package or source assets.
6. Mark a request completed or failed with attempt count and error evidence. Never loop indefinitely.
7. Treat APPROVED as owner acceptance only. Publication remains a separate, manual owner action.

The production worker's actual command, input schema and source/output directories must be confirmed from the deployed MacBookAI pipeline before wiring this adapter. Do not invent a renderer command or mark this integration complete until an end-to-end render → review → regenerate → review test passes.

## Troubleshooting

- Browser cannot connect: verify the MacBook LaunchAgent, then the NucBox systemd tunnel, then the Windows SSH connection.
- SSH host-key errors: verify the host fingerprint out of band; do not disable strict host-key checking.
- Browser asks for credentials: use the owner password printed by the MacBook installer.
- Empty queue: expected until the first completed render is submitted through the production integration.

### Audit safeguards

Owner actions are serialized across processes. Disapproval records the decision before removing the isolated generated-review assets; pending or partial cleanup is reported honestly and retried on the periodic scan. Source assets are retained. The browser cannot stream disapproved output even while deletion is pending. The worker subprocess does not receive the separate review password. Range requests, HEAD, and authenticated HTTP access are supported. See the [control-plane audit](PENNY_ORIGINALS_AUDIT.md) for verification and limitations.
