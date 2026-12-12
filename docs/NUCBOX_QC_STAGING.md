# NucBox QC guarded staging

This is an installation candidate, not a commission. Reuse the existing
dedicated MacBook local SSH forwarding path; do not provision it again.
The proxy is a single inference endpoint, not a scheduler or verdict authority.

Run only from an exact owner-reviewed checkout after inspecting the target's
existing QC objects. Provide two absolute, separate mode-0600 files outside
Git: the explicit proxy JSON described in QC_PROXY_CONTRACT.md and a random
ASCII token (at least 32 characters). The configured port must be 18883.
Do not infer or automatically choose a model or digest. The model must pass
the existing independent examination before activation; the reported
Research-model invalid-field-set and GPT-OSS 13/14 smoke are not passes.

Run: sudo bash scripts/stage_nucbox_qc_proxy.sh /absolute/proxy.json /absolute/token

The installer copies only the existing proxy modules into /opt/penny/qc,
creates a standard-library-only venv, installs root-owned configuration
and a mode-0600 systemd credential, validates the parser without a network
call, and verifies the existing unit. It refuses existing objects and port
collisions and removes only its own newly created objects on failure.
It does not reload systemd, start or enable the service, change Ollama,
Research, Frigate, Hermes, SSH policy, or install dependencies. Resource
caps remain provisional. Run the integrated offline tests on the exact head
before target staging.

Remaining gates: protected MacBook reviewer policy and negative producer
credential access; model examination and actual load/contention tests;
explicitly authorized start with fresh authenticated heartbeat, wrong-token
and malformed input rejection; process restart and reboot persistence;
same-card independent fail/rework/pass and byte-exact Good promotion.
Do not activate automatic acceptance or replace the existing MacBook QC
until these are proven. Never log or commit the token or private evidence.

## Held service lifecycle qualification

The staged unit now starts with --qualification-only: it samples the configured
resident model via /api/ps, but refuses every valid inspection with HTTP 503.
The public health schema intentionally remains failed with qualification-only
after a successful dependency probe. It must never display production-ready.

After staging the exact CI-qualified revision, with the chosen model already
resident, run sudo bash scripts/qualify_nucbox_qc_service.sh from that checkout.
It refuses active/enabled units, unexpected unit files/drop-ins and mismatched
installed Python modules. It temporarily starts only the dedicated held service,
tests authenticated heartbeat, wrong token and malformed/held inspection
responses, then kills only its main process and checks automatic recovery with
a different PID. It stops the service on exit and leaves it disabled.
No chat call, model load, SSH changes, or existing service restart is needed.
A passing held lifecycle is not boot-persistence evidence, model qualification,
or permission to remove the inspection hold. Production activation remains a
separate protected gate after exact model examination and target containment.

## Exact staged semantic diagnostic

During an explicitly idle maintenance window, after staging and while the held
service is stopped, run from the exact checkout on NucBox:

    umask 077
    python3 -m penny.qc.staged_semantic_exam --config /etc/penny-qc/proxy.json --credential /path/to/private/token --output /path/to/new/private/report.jsonl

The operator must have read access to the staged settings and private token
(or use a protected owner-run command). Do not copy either credential to Git.
This defaults to the existing 100 known-answer fixtures adapted to the actual
production semantic protocol and exact staged adapter settings. Use
--suite production-semantic-v1 for the separate 24-case diagnostic. The model must already
be the sole resident candidate with the exact configured digest/context.
It will not pull or intentionally switch models; it cannot reserve the GPU
against another client, so the idle window is essential. Existing Research
and Frigate remain untouched. A failure leaves the report for diagnosis.

Repeat with --verify /path/to/private/report.jsonl instead of --output to
recompute case scores, exact quotes, token budgets, fixture/prompt/schema
fingerprints and summary without inference. This verifies consistency, not
provenance: keep original execution evidence under owner control. The 100-case suite reuses the existing examination coverage, with blocked
observations required to contain no quote and all false approvals critical.
The 24-case diagnostic cannot substitute for the 100-case examination;
verification requires the same explicit suite. Neither public suite replaces
independent acceptance criteria or proves execution provenance. No automatic service
activation, authority grant or product acceptance follows from either command.

## Production authorization boundary

The normal service entry point now refuses to open a listener without both
manager-provisioned activation and full examination report credentials.
The held unit is unchanged. Staging includes the same runtime and examination
modules so startup can recompute the full 100-case result without inference.
The candidate production unit is deployment/qc/penny-qc-proxy-production.service;
it is not installed or enabled by these tools. Use the existing unit name only
after separate owner-approved commissioning. Do not run both units.

Activation schema penny.qc-activation/v1 has approval_id (explicit owner
approval reference), config_sha256 (exact staged JSON bytes), runtime_sha256
(activation_gate.runtime_fingerprint over the installed module inventory),
report_sha256 (exact full report bytes), and evidence (exact keys:
held_lifecycle, target_resources, reviewer_containment,
independent_model_acceptance; each is the SHA-256 of its independently
reviewed private acceptance record). All hashes are lowercase SHA-256.
The root-managed files activation.json and semantic-report.jsonl must be
private mode 0600 outside Git, loaded through systemd credentials. Do not
create these records from synthetic tests or placeholder hashes. The service
checks the approval record shape, exact configuration/runtime/report binding
and recomputed full-suite pass at startup. The evidence hashes are references
to owner-reviewed records, not a cryptographic assertion that tests ran.
The manager and root installation remain the trusted boundary. Actual
evidence collection and owner-approved provisioning/rollback are separate
outstanding steps. No release, task completion or publishing is authorized.

## Provisioning and rollback
After independent approval and physical tests, prepare a root-owned mode-0700
bundle directory outside Git. The six files must be root-owned mode 0600:
activation.json, semantic-report.jsonl, held_lifecycle.json,
target_resources.json, reviewer_containment.json, independent_model_acceptance.json.
The latter four are the actual reviewed acceptance records, not placeholders.
Their raw bytes must match the approval digests. Run only from an owner-reviewed
exact checkout, with the dedicated QC unit stopped and disabled:

    sudo bash scripts/provision_nucbox_qc_activation.sh provision /absolute/private/bundle

This validates the full report and all evidence digests before switching the
existing unit to the installed production template. It stages private credentials
and restores the held template on ordinary failure. It neither starts nor
enables the unit. After target commissioning or if aborting, explicitly stop
and disable only penny-qc-proxy.service before running:

    sudo bash scripts/provision_nucbox_qc_activation.sh rollback

Rollback restores the held template and removes only the provisioned approval
and report copies. Original private evidence is retained. An interrupted
provision can be reconciled by rollback while stopped/disabled. Never use
these scripts to replace an unknown unit or a unit with drop-ins. Physical
execution, successful authenticated startup, resource contention and reboot
persistence still require observed target evidence.

## MacBook reviewer credential boundary

Remote native task policies no longer accept an inline SSH/bearer credential.
Their existing remote object must contain exactly credential_sha256 (SHA-256
of the private reviewer record bytes). The trusted worker resolves a fixed
sibling of the native policy directory, ~/.penny-reviewer, never a path chosen
by task text. Use the private_record store (directory 0700, files 0600).
The record filename is the canonical SHA-256 of {"board":"penny-business",
"task_id":the exact task ID,"purpose":"remote-reviewer"} plus .json.
The record contains exactly schema penny.remote-reviewer/v1, task_id, remote
(the existing host/key/known/token/max_health_age object). Provision the record
and bind its digest before releasing the task. Legacy inline remote policies
fail closed until migrated; local QC policies are unchanged.

Producer preflight and submission parse only the reference. The existing
native review claim is validated before opening the adapter and resolving
the secret. Missing, changed, foreign or unsafe records block the review;
there is no local fallback. This is application-level least privilege,
not proof of OS isolation: same-UID processes may still read private files
unless the actual producer sandbox denies them. Before commissioning, prove
negative producer reads of this root, SSH identity, task policy, protected
database/receipts and reviewer process access using the actual live sandbox.
Do not put real credentials in diagnostic output or Git.

### Held migration of existing remote policies

Use only the owner-reviewed checkout and a maintenance window with the
existing gateway stopped and all native business tasks held. Prevent any
other operator or service manager from restarting it during maintenance.
Use the MacBook's existing compatible Hermes Python environment:

    python3 scripts/migrate_macbook_reviewer_policy.py --task-id EXACT_EXISTING_TASK_ID

The command checks the existing native board and worker inventory without
mutating task state. It validates the candidate through the same native
policy parser, persists the immutable private credential first, then
atomically replaces only the selected task policy. A retry reconciles
an identical private credential; conflicting credentials fail closed.
Already migrated policies are validated without replacement. It prints
no credential bytes and does not start the gateway or release tasks.
Existing local policies and unrelated business cards are untouched.
Old backups or snapshots may still contain the previous token; separately
review their access and rotate the bearer credential before commissioning.
Physical producer containment is still required.

### Existing physical probe reconciliation

Do not duplicate the existing owner live containment card. Its earlier
initial reported result was 0/11 audit checks, task ready, workspace write absent.
Later owner evidence superseded it: 11/11 checks passed on the original card,
with intact canaries, workspace positive controls and worker exit. Preserve
that historical pass; do not repeat it unchanged. On the MacBook, use the exact existing probe directory:

    python3 scripts/reconcile_macbook_containment.py --probe-root /absolute/existing/penny-live-containment.DIRECTORY

This is read-only: exact native task and workspace, existing rotated/current
Glassbox audits, command and timestamp match, exact denial target, all
matching outcomes, intact harmless canaries, positive workspace control,
and terminal held state are required. Missing audit fields or unrelated
denials fail closed; actual schema compatibility must be verified on target.
No real protected file is probed or printed. The historical four-canary
terminal test does not cover the new reviewer credential root, SSH identity,
receipts, file-tool boundary or reviewer process access. Even a terminal
pass is explicitly not reviewer containment approval. Extend coverage using
owner-created harmless canaries and actual tool execution before authorizing
production. Do not bypass a denied tool capability or release a second card.

### Native file-tool denial evidence

The historical file-tool card subsequently recorded 16/16 protected
denials, four intact canaries and workspace write/patch success. It was held
after a timed-out run and retry; the owner later observed worker exit.
Positive read/search payloads and new reviewer credential boundary remain
unverified. The pure file_containment_audit verifier accepts only exact
session-scoped Glassbox denial lines for the four file tools and each owner
canary, never unrelated errors or approximate path matches. It deliberately
does not certify positive controls, worker exit or production authorization.
Use trusted private native logs, not a model's summary; never publish logs.

## Commission the provisioned production unit

Only after the protected owner-approved activation bundle is provisioned,
during an idle maintenance window on NucBox:

    sudo bash scripts/commission_nucbox_qc.sh

This requires the existing production unit to be inactive and disabled,
the runtime to match the reviewed checkout, and the exact approved model
to be the sole resident candidate. Startup itself revalidates authorization.
It checks fresh authenticated readiness, wrong-token and malformed-body
rejection, a real known-answer semantic inspection through the existing
strict client, and a fresh successful completion heartbeat. It kills only
the dedicated QC main process, verifies automatic recovery, and repeats
the live checks before enabling the unit. On ordinary failure it stops and
disables only QC; use the separate rollback procedure to restore the held
template. No SSH changes, model download, unrelated restart or task release.
Boot enablement is not reboot proof: after an owner-authorized reboot,
verify actual active state, authenticated model heartbeat and native remote
review. No automatic reboot is performed. The maintenance window remains
necessary because a resident inventory check cannot reserve the GPU.

## Explicit GPT-OSS reasoning setting

Historical selection was installed gpt-oss:20b with medium reasoning.
Superseded by the high/0.2 qualified candidate recorded below. AdapterConfig
and semantic evidence accept the exact named levels low, medium, high in
addition to existing boolean/null controls. The existing adapter transmits
the named value unchanged; the report and remote evidence bind its type and
value. A named request is not independent proof of effective inference effort:
verify the installed model's supported thinking values on the target first.
Do not repair malformed responses, relax the source quotation gate or infer
a qualified model from an earlier smoke result. Use a fresh private candidate
configuration and report; preserve the original Qwen report. Only load the
candidate in an owner-approved idle window, without evicting Research.

## NucBox shared-GPU admission boundary

The deployed held and production proxies require the exact configured QC
model to be the sole resident model. The existing adapter rechecks this
before and after every inspection; the diagnostic uses the same inventory
validator. A competing model causes a failed probe or inspection, never a
successful evidence record. No unload, eviction, model preload, new queue
or service change is performed by the proxy. The local MacBook adapter's
existing default is unchanged. These sampled checks are NOT an atomic GPU
lease: Research could start and finish between samples. The actual native
Research admission and model lifecycle must be coordinated and qualified
on target before unattended operation. Do not treat this guard as proof of
resource coordination or change Research's existing preload configuration.

### Read-only Research runtime preflight

As the normal NucBox operator (no sudo), from the reviewed checkout run:

    bash scripts/inspect_nucbox_research_runtime.sh

This lists only matching unit names and selected status/path properties,
Hermes executable location and checkout revision if present, and current
Ollama inventory. It does not dump environment, command arguments, config
contents, secrets, logs, or board data. An unavailable user manager is
reported as unavailable, not proof of inactivity. Neither a resident model
nor a service PID proves the absence of native Research work. The owner
must ensure an idle window for physical qualification. The actual Research
admission hook must be identified before an automatic handoff can be safely
wired; no new scheduler or model-control privilege is granted by this step.

### Dependency sampling readiness

A periodic residency probe occupies the same single operation slot as an
inspection. With a fresh prior sample, heartbeat now reports failed with
probe-in-progress during that probe, not ready. Actual dependency failure,
operation expiry and held inspection policy remain fail-closed. A completed
successful probe restores readiness (or qualification-only in held mode).
This is an admission snapshot, not a lease: a concurrent probe can still
start after a health response. A busy response must not be confused with an
inspection result; do not retry an uncertain result as if nothing executed.

### Working-directory access preflight

Target staging at 03a7fd5 completed, but systemd returned 200/CHDIR before
Python executed. Check every path component using namei -l, including /opt
and /opt/penny. Existing root-owned shared parents may lack other traversal
permission despite having no group/world write bit. Staging now refuses
such parents and checks its explicit application/config directories as well.
This mode-bit check is not a full ACL or systemd namespace access proof.
Do not recursively chmod /opt, change DynamicUser, disclose credentials or
restage an existing deployment. Diagnose exact path/ACL first and authorize
only the necessary targeted repair. Reset failure state only on the dedicated
unit before retrying a materially corrected held installation.

Target namei identified /opt/penny/qc/app mode 0700 (root-owned), not a
shared parent problem. The installer now creates app, app/penny and
app/penny/qc explicitly at mode 0755, checking each mode under umask 077.
Repair only these exact known root-owned application directories in an
existing held deployment after checking their source inventory and modes;
leave private credentials, systemd sandbox and unrelated paths unchanged.

## Frozen passing candidate — 2026-12-08

Owner target examination passed at exact 2baea4f252ba38fac588029d9dc6cdab2a1fff98:
100/100 correct/valid/grounded, zero critical false approvals, report
SHA-256 622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4.
Use the exact optimized private configuration and report, not a regenerated
configuration with guessed defaults. High reasoning, temperature 0.2,
8192 context and 4096 output tokens. Freeze this candidate.
The earlier held installation was at 03a7fd5, not the passing runtime.
Before applying any delta, compare every installed activation inventory
module and held/production template against the exact predecessor; reject
unknown bytes, unexpected unit state or drop-ins. Reconcile only changed
files and protected nonsecret configuration, retain a root-owned backup,
leave the token/venv/SSH/other services unchanged. The fresh-install script
refuses existing objects by design; do not remove them to bypass that guard.
Independent representative acceptance, resource coordination, reviewer
containment, live commissioning and reboot remain outstanding.

### Physical reconciliation passed

Owner run penny-qc-reconcile.fmz5ctBi at exact tooling 9bef0eabe (PR CI
48195246728 passed) reconciled the five modules and exact nonsecret config,
then passed renewed held lifecycle against 2baea4f2. Original files remain
in /opt/penny/qc/.held-backup-psocy6n0. Final inactive/disabled; no inspection
authorized. Do not reinstall or repeat unchanged tests. Preserve the private
report and lifecycle evidence for subsequent independent activation review.
