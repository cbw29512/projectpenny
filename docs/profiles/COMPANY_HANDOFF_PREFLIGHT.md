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
integration. The offline workflow now covers this draft branch.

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

## Durable decision feedback adapter

The existing decision-learning mapper now has an immutable private archive
adapter in penny/runtime/decision_archive.py. It stores the exact applied
message, rationale, reconciled AppliedDecision and derived lesson under the
applied message digest using the same protected private record helper as QC.
Exact replay is idempotent; conflicting records, changed rationale or lesson,
and missing evidence fail closed. On restart the trusted handoff adapter
must supply the independently reconciled receipts, not discover authority
by scanning files. The adapter reconstructs the lesson and uses the existing
role/topic-scoped learning projection; QC receives no decision content.
No new ledger, task, scheduler, release authority or model tool. The private
root and transport authentication still require owner/runtime provisioning;
this adapter does not issue a native applied receipt or certify a live exchange.
The existing offline suite exercises the actual archive with synthetic receipts.

## Native CEO decision and feedback boundary

The staged native_decision adapter uses the existing live bound-worker claim
authentication and native complete_task(expected_run_id=...) on the already
assigned proposal card. It requires an owner-provisioned DecisionLane (exact
board DB, task, workspace, proposal, authority, profiles and correction cap),
independently verified QC message, and native Research->QC->Penny review
history binding the exact revision and QC message digest. The same native
metadata keys must be used by the upstream Research and QC adapters.
Do not use the P01 production card for this route. Prepare an immutable intent
before completion, recheck the fence, commit once, then reconcile exact
terminal run/event and metadata before writing the existing decision-learning
archive. A failed acknowledgement is recoverable on a fresh connection;
pending/conflicting evidence does not repeat a transition. No product card,
publication or spending is authorized by completion of a proposal. The
existing private archive provides feedback; QC does not receive it. The
new tests exercise native API boundaries with simulated rows and real private
storage. This does not authenticate the remote QC evidence itself, commission
a role, install a model tool, or prove a live three-role exchange. The
Research submission and QC review entry points still need to create these
exact native handoffs under qualified transport and policy. Preserve existing
R001 records and the separate P01 acceptance gate.

## Native upstream proposal adapter

Research submits and revises, QC requests correction or forwards to Penny,
using the existing native request_review and request_changes run fences.
The adapter derives state from the previous native terminal event and its
protected intent, checks the revision, correction budget and independent QC
message digest, authenticates the current bound claim, writes an exclusive
intent and rechecks the fence before mutating once. Terminal evidence can
be reconciled without another mutation. The digest-bound native history is
compatible with the existing CEO decision adapter and durable feedback.
The synthetic integration test exercises the entire five-run correction and
decision chain against simulated native rows and actual private storage.
The gateway entry point, actual cross-host transport/evidence authentication,
reference provisioning and live R001 commissioning are still outstanding.
No new task or scheduler, no inferred approval of actual research, no public
release. The trusted caller must independently authenticate QC evidence;
a matching hash alone is not proof of its origin. Preserve the existing
research report and correction evidence, do not create duplicate assignments.

## Authenticated QC proposal receipt candidate

The native upstream handoff now derives its verified QC digest from a
versioned HMAC-SHA256 receipt and exact evidence bytes, not a caller-supplied
digest. The receipt binds the board, configured QC profile, complete proposal
message (including run, revision, action and authority), evidence digest and
issue time. A trusted service supplies a dedicated randomly generated 32-byte
secret and bounded freshness policy; no key is written to Git or model input.
The signing service must run the independent evidence checks first. HMAC
authenticates holders of the secret, not the truth of their claims: the
receiver is trusted too, and neither agent may access the secret or issuer.
The candidate limit is 2 MiB per evidence record and 1–3600 seconds for
configured freshness; qualify these bounds on the target.
An immutable v2 private intent retains the receipt after verification;
recovery trusts that protected intent and reconciles native events without
requiring a fresh signature. No live v1 intent migration is implied; inventory
any pre-existing intents before installation and do not silently reinterpret
them. The CEO adapter still requires independently supplied QC provenance.
The authenticated network route, trusted checker/issuer, key provisioning,
clock agreement and actual gateway wiring remain uncommissioned. No new
service, scheduler, model-facing tool or permission has been installed.

## CEO provenance integration

The CEO adapter no longer accepts a supplied QC message or verified digest.
It selects the latest preceding native terminal handoff, reuses the existing
read-only handoff reconciler and verifies the protected authenticated v2
intent, exact revision and completed QC transition. Its decision fence binds
the full archived QC intent digest. Recovery derives the same proof without
a second mutation or a fresh signature. Missing or inconsistent intent or
native history blocks a decision. CEO intent schema is v2; no silent
migration of older candidate intents. Tests exercise missing receipt, legacy
digest argument refusal, altered native history and the full corrected
proposal lifecycle. The synthetic fixture contains no real secret or business
evidence. This removes the duplicate QC authorization parameter but does not
commission the live receipt issuer, transport or gateway.

## Bound company execution and evidence integration

The trusted bound-company entry point now connects the native claim verifier,
existing protected record store, authenticated QC receipt validator and existing
native handoff/CEO adapters. Research supplies exact proposal and source
evidence bytes; QC and CEO cannot substitute the revision. QC evidence is
authenticated before archival; exact scoped content can be retrieved by digest.
A failed claim never reaches storage or recovery. An uncertain mutation can
be reconciled on a fresh native connection only after the original claim was
authenticated and only for the exact message. Evidence records by themselves
are not authorization or proof of delivery. They may remain after a refused
transition and must not be exposed as accepted without native proof.

The bridge accepts trusted lane configuration and already retrieved result
bytes; it is not a model-facing tool. Actual gateway dispatch, protected
configuration provisioning and the independent cross-host retrieval/checker
remain required. No new scheduler, task or service. Lower-level native
adapters remain trusted internal primitives; the future gateway must use the
bound-company entry point rather than bypass the evidence storage boundary.

## Target SSH connectivity gate

Run scripts/qualify_company_link.py from the actual NucBox with the existing
MacBook operator SSH identity and already pinned known_hosts entry. The probe
uses a random synthetic challenge, verifies the MacBook OS, expected login,
exact SHA-256 echo and clock agreement within the configured two-second
tolerance plus elapsed round trip. No host key enrollment, task mutation,
file transfer, service restart, or model inference. Successful round trip
qualifies only the existing operator connectivity path, NOT a dedicated
department credential, restricted SSH tunnel, QC verdict, or production
authorization. The next step is to reconcile actual target identities and
qualify the separately restricted department transport; do not reuse the
operator identity as model authority. Keep the probe output privately.

### Observed operator link acceptance

Owner-provided NucBox output at exact 63542c9 confirms a passing physical
MacBook SSH challenge, 285 ms round trip, with the two-second configured
clock tolerance. Exact-head CI 48081973774 passed. Do not repeat this unchanged
operator link test. No departmental key or live role approval was established.

### Cross-host QC transport qualification

The next disposable probe exercises the existing ProxyServer, ProxyProtocol,
ProxyState, SemanticAdapter, ProxyTransport and RemoteClient across a
temporary NucBox-to-MacBook SSH reverse forward. No Ollama call is made:
a synthetic fixture validates exact source bytes, returns a known observation,
and rejects a wrong bearer credential. The MacBook receives an exact
checkout-derived temporary zip containing only required QC modules and
synthetic values, which is deleted by the remote temporary-directory context.
No production credential, board DB, existing service or model is changed.
The operator key is only for this owner-side diagnostic. A successful test
does not establish a production restricted key/account, actual model accuracy,
clock policy for live receipts, independent proposal checks, or gateway dispatch.
No port forwarding configuration is changed by the probe. If forwarding is
refused, inspect existing SSH settings rather than relaxing them blindly.

### Corrected target bundle packaging

Owner target run at 5d5a9df exited with an opaque RuntimeError despite
passing CI 48082675223. Source inspection identified omitted request.py and
result.py imports required by the QC package initializer in the transferred
zip. Include those exact files and exercise the complete bootstrap in a
separate isolated interpreter in CI (only its Darwin assertion is relaxed
on the Linux runner). Classify remote failures without exposing raw stderr.
This fixes a definite bundle defect, not proof that it was the only target
failure. Repeat the disposable tunnel probe on the corrected exact revision.
Do not alter SSH policy or existing services to force a pass.

### Target forwarding denial and corrected direction

Owner output confirms MacBook connection-specific Match User/Address policy
allows local forwarding only and PermitListen none. Preserve that policy.
The old reverse-tunnel probe remains historical and cannot pass on this
configuration. Instead the MacBook initiates a local SSH forward to NucBox.
Candidate dedicated NucBox user penny-qc-link accepts only a MacBook source-
restricted key and forwards exclusively to 127.0.0.1:18883. The reviewed
sshd Match template prevents sessions and reverse forwarding; owner must
validate effective settings and provision the pinned NucBox host key.
The new qualify_company_qc_local.py reuses the synthetic proxy, existing QC
client and verified operator command channel to launch the temporary Mac
local forward. A fixed NucBox loopback port is shared with the candidate
policy; port collision fails rather than changing another service.
No automatic installation, live QC activation or gateway changes.

### Dedicated NucBox link provisioning

Run scripts/provision_company_qc_link.sh once as spare on NucBox after
reviewing its fixed paths and account. It creates a dedicated key and pinned
NucBox host-key file on MacBook through the existing verified operator SSH
channel. It never changes MacBook sshd policy or the existing operator key.
On NucBox it refuses existing account/group/policy objects, creates a
no-home nologin system account and source-IP-restricted public key, validates
sshd syntax and every critical effective Match rule before reloading the
existing SSH service. Failure rolls back only newly created NucBox objects;
MacBook key/pin remain to support retry. No private key enters Git or stdout.
Successful provisioning is not a successful tunnel test. Run the local
transport qualification separately. MacBook owner-held key is not proof of
OS isolation from model workers sharing that UID; independent service-side
credential containment and negative access tests remain required before
commissioning. The fixed port is the proposed QC port, not a production
service activation.

### Provisioning parser repair

Owner target output at 29fd923 stopped in the MacBook public-key derivation
before NucBox account creation or policy installation. The embedded awk
program contained an unmatched quote; bash syntax validation cannot detect
that error. Use the standard two-field awk print form consistently and
execute all three actual parser expressions against a synthetic public key
in the existing regression suite. Also syntax-check the remote shell body.
The existing generated MacBook key is retained and validated on retry.
No SSH policy relaxation or repeated physical connectivity test is needed.

### Observed dedicated transport acceptance and actual model smoke

Owner output at f719188 reports successful provisioning and authenticated
MacBook-to-NucBox local QC round trip (795 ms), with exact synthetic artifact
and rejected wrong credential. Exact-head CI 48087452161 passed. Do not
re-provision or repeat the unchanged synthetic network gate. The dedicated
account is installed; live production remains held.

The existing local qualification script now optionally accepts an explicit
--live-model. It reads actual Ollama residency, rejects multiple/other
resident models, binds the observed model digest and allocated context,
and uses the same proxy and MacBook client for one known-answer synthetic
release-note inspection against actual inference. No model is pulled or
explicitly loaded; the existing adapter uses keep_alive=-1. Run only with
no competing model work. This is a smoke test, not model qualification,
independent source verification, permanent service installation, or live
Hermes approval. No auto-selection or replacement of the installed Mac QC.

### Actual model response rejection

Owner output at f692845 reached actual NucBox Ollama inference using the
resident Research model but the strict semantic response parser rejected its
output. Transport qualification remains passed; inference acceptance is not
passed. The existing parser now logs a fixed rejection category without raw
artifact, response, credential or private source text. Validation rules
remain unchanged (including exact whole-line equality); no repair or automatic
retry of malformed model output. A repeat of the diagnostic can identify the
specific failure. The Research model is not an approved independent QC model.
Do not relax the production gate or rerun SSH provisioning.

### Actual model response failure and role-scoped input wiring

Owner target output at ed72053 (CI 48089000442 passed) establishes an actual
Ollama response rejected as invalid-field-set. Keep the earlier transport
acceptance, do not rerun the Research-as-QC smoke or relax the schema.
Evaluate a separate installed QC candidate during an idle maintenance window.

The native role-scoped input reader derives prior handoffs from the current
authenticated claim and existing terminal reconciliation. QC receives the
submitted revision and Research evidence; Research correction and CEO also
receive proven QC evidence. Missing proof, stale claims and mismatched
revisions fail closed. Recheck the claim before releasing bytes.
No model-facing archive access, additional scheduler or duplicate ledger.
Synthetic tests exercise these read routes. Gateway invocation, independent
source checks and protected credential provisioning remain outstanding.

### QC baseline and general production direction

Owner output at e2e5d36 (CI 48090273371 passed) reports gpt-oss:20b 8192
context, default thinking: 13/14 correct, 14/14 valid and grounded, zero
critical false accepts, smoke gate failed. qc-001 was a false rejection.
Retain the failure; not qualified. See GENERAL_PRODUCTION.md for owner-directed
general skill mastery. P01 now delegates shared contract coverage and review
orchestration to reusable modules while retaining its specific safeguards.

## Native proposal gateway connection

The existing penny-business gateway now distinguishes an explicitly protected
penny.native-proposal-policy/v1 record from product policies using the same
private per-task policy lookup. Provision lane (DecisionLane fields), archive_root,
max_context_bytes and max_result_bytes; no model supplies identities or paths.
No P01 migration, new board or scheduler. Research and CEO receive only the
role-scoped previous native input and submit bounded strict JSON final output.
The trusted worker derives message identity and digests and revalidates input
before applying the existing bound-company transition. Research claims are
unverified data, not authenticated retrieval evidence. QC dispatch fails closed
until the independent source checker and receipt issuer are connected. The
existing product tool guards remain; generic review submission cannot load a
proposal as a product. No live policy was provisioned. Cross-host Research
execution and independent proposal verification remain outstanding; the native
probe still covers P01 only. Do not commission from mocked output tests.

## Bounded independent source-review route

Protected proposal policy v2 adds source_review: sources (independently
captured source_id, HTTPS url, captured_at, sha256 and exact UTF-8 content),
max_source_age, max_receipt_age and private 32-byte key_hex. At most twelve
128 KiB sources; every configured source requires an exact nonblank line.
Research returns structured hypotheses/experiment/criteria/limitations and
source quotes. The native gateway routes QC directly to the deterministic
checker and the existing authenticated receipt and handoff machinery. A
confirmed quote or schema defect returns Research for correction; stale or
missing trusted source policy stops without an approval. CEO receives the
exact report, explicitly limited to quotation and source coverage; hypotheses,
market demand, prices today and commercial viability are NOT certified by
this check. Source acquisition and authority, independent containment of the
private policy and key, and cross-host commissioning remain outstanding.
Use only for proposals whose approved review scope is this narrow source
check. No arbitrary URL fetching, no automatic market claim verification,
no product or spend authority. Prior native blocked events cannot be skipped
by the proposal planner; explicit reconciliation is required.

## Automatic source capture candidate

Protected proposal policy v3 adds capture_plan (sources: exact source_id and
approved HTTPS URL; max_source_age, max_receipt_age, private key_hex). The
initial authenticated Research claim retrieves bounded UTF-8 HTML or plain text
through the trusted host adapter. It rejects private DNS addresses, connects to
an inspected public IP with TLS hostname verification, uses no credentials,
redirects or proxies, and caps each raw body at 128 KiB. Private archive stores
raw bytes, hash, extracted text and acquisition time once per proposal; later
Research, QC and CEO claims reuse and revalidate the same capture. No recapture
on changed policy, stale evidence or missing historical capture. Research
receives exact bounded public text as untrusted data; excessive context blocks
rather than truncates. This is a basic text extractor, not a browser, search
engine, semantic fact checker or assurance of source relevance. DNS resolution
and HTTP header processing rely on host network timeouts; target egress and
credential containment must be qualified before commissioning. No arbitrary
model-selected URLs or new paid API. Existing v2 pinned snapshots remain valid.
