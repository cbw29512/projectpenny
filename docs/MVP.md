# MVP / Definition of Done
Scope agreed; implementation pending. Detailed configuration thresholds remain provisional.

## A. Private core
- [ ] Benchmark Qwen3-14B quantized on a 16 GB GPU: 8192 context initial target, full GPU residency, measured throughput and stability. No paid inference.
- [ ] FastAPI backend, PostgreSQL durable state, replaceable local inference adapter, Docker portable deployment. Proposed Reflex UI. No public home-network listener.
- [ ] Bounded durable scheduler, verified priorities, transactional transitions, recovery, deadlines; non-LLM status.
- [ ] Versioned identity, canonical artwork and controlled expressions; final artwork and voice require approval.
- [ ] Consent-controlled personal memory and evidence-backed business learning; no untrusted policy mutation.
- [ ] Independent Guardian, approved tools, isolated development, no unrestricted shell or payment credentials.
- [ ] Balanced Vault and separate Founder Ledger. Actual startup costs only; no fabricated balances. Mixed revenue allocation pending approval.
- [ ] Restore drill and portable migration manifest; bounded logs and backups; secrets excluded.

## B. Private end-to-end
- [ ] Individual asynchronous chat, opt-in follow-ups and private reply delivery.
- [ ] Community proposals and votes influence real decisions; traceable evidence and explanations, opt-in credit.
- [ ] Business workflow researches, prototypes, tests and measures outcomes within approved limits.
- [ ] Mobile-first World, Inbox, Council, Vault, diary, ventures, wishlist, member impact and actual availability.
- [ ] Growth milestones represent verified progress; no fabricated life events or finances.
- [ ] Payment sandbox, verified events, refunds, expiry and replay protection. No live funds yet.

## C. Public launch gate
- [ ] Separate external hosting, TLS, authenticated endpoints, edge defense, application quotas, private inference and database.
- [ ] Load and adversarial tests: caps, priorities, starvation, restart, injection, cross-member privacy, forged entitlements, memory poisoning, runaway tools.
- [ ] No automatic paid scaling; enforce costs outside model; public status works while queue closed.
- [ ] Accounting and payment-provider/legal review, pricing approval and final founder authorization.
- [ ] No public access to the founder's personal network.

## D. Brain & Heart upgrade — founder-approved direction (2026-12-02)

### Objective and architectural boundaries

One Penny, two computers, one continuous identity. Extend the existing project rather than creating a separate agent or replacing the application.

- **Brain:** Dedicated MacBook M1 Max (64 GB unified memory, subject to arrival and hardware verification) runs local model inference for reasoning, planning, research and coding. Use the existing replaceable inference adapter; model and context settings are benchmark-dependent.
- **Heart:** NucBox remains the authoritative home of Penny's identity, PostgreSQL state, memory, learning, scheduler, Guardian, Vault, business workflow and kiosk. The model is replaceable; durable identity and history are not tied to model weights.
- Keep the existing inference backend available for tested fallback; no duplicate scheduler, independent personality or authoritative memory store on the MacBook.
- Local AI only initially; zero additional spending without explicit founder approval. No changes to Web Bible (Grok), unrelated projects or existing NucBox services. All existing constitutional, security, consent, accounting and public-launch gates remain in force.
- MacBook inference must be private, reachable only by authorized clients on the private network, with authenticated transport, bounded requests, deadlines, controlled recovery and no public listener. Model output is untrusted; Guardian and durable state transitions remain outside the model.

### Ordered milestones and acceptance gates

1. **Stabilize existing Penny on the NucBox.**
   - [ ] Inventory the deployed runtime, schema migrations, services, branch/commit provenance and open PRs; reconcile overlapping implementations without blind merges.
   - [ ] Establish a verified regression baseline, backup/restore and rollback plan; prove existing workloads remain unaffected.
2. **Prepare the dedicated MacBook brain.**
   - [ ] Configure reliable plugged-in operation, native accelerated local inference, secure remote administration, service restart and health monitoring.
   - [ ] Benchmark candidate models for reasoning, coding, tool/structured-output correctness, context capacity, memory, throughput and sustained stability. Record versions, measured results and resource limits; do not assume advertised context is usable.
3. **Certify and connect brain to heart.**
   - [ ] Reuse the existing inference boundary with versioned configuration; validate identity, memory retrieval, structured results and Guardian enforcement against the existing baseline.
   - [ ] Exercise network failure, timeout, invalid output, reboot, stale-worker fencing and fallback/rollback. No duplicated tasks or external effects. Switch primary inference only after acceptance and authorized cutover.
4. **Certify continuous learning.**
   - [ ] Audit and reuse existing memory and learning primitives. Distinguish knowledge, experiences and evidence-backed lessons through compatible metadata or views rather than duplicate stores.
   - [ ] Demonstrate the experience -> evaluate -> candidate -> quarantine/validate -> approve -> recall -> measure cycle, including consent, provenance, confidence, retention, revocation and resistance to memory poisoning.
   - [ ] Prove useful lessons improve subsequent task outcomes with repeatable evaluations; no automatic weight training, constitutional changes or fabricated accomplishments.
5. **Establish the continuous business development cycle.**
   - [ ] Research real demand, evaluate evidence and costs, propose opportunities, validate before building, prototype and test in isolation, seek approval for spending, publishing and binding agreements, and measure outcomes.
   - [ ] Reuse bounded scheduler, existing opportunity/decision records and Guardian approvals. Keep an evidence-backed experiment history and daily business report covering actions, results, failures and next decisions.
6. **Measure actual financial performance and certify operation.**
   - [ ] Reconcile genuine commercial receipts, expenses and net profit through the existing balanced Vault and separate Founder Ledger; distinguish founder funds, support and earned revenue. Report actuals only.
   - [ ] Verify continuous operation, security, backup/restore, failure recovery and truthful kiosk reporting. Public launch remains separately gated by section C.
   - [ ] Business milestones: first legitimate sale ($1), $100 cumulative net profit, $500 and $1,000 monthly net profit, recover the documented hardware investment, and pursue the existing constitutional $1 million legitimate commercial earnings goal. These are targets, not forecasts or claims of achievement.

### MacBook commissioning and private brain link — founder-approved (2026-12-02)

Hardware commissioning begins when the founder confirms the MacBook has arrived. Prepare and test the NucBox independently until then. Perform the following in order; no automatic production cutover on installation.

1. **Host readiness:** Verify actual hardware and OS; configure plugged-in continuous operation, controlled sleep settings, service supervision and restart after reboot, health monitoring, and a stable private network address or hostname. Verify recovery after a real reboot, including any disk-unlock or login prerequisites; do not weaken disk encryption to achieve unattended restart.
2. **Restricted SSH administration:** Enable Remote Login only for explicitly authorized accounts. Use a dedicated NucBox-to-MacBook service identity with key authentication (proposed Ed25519), verified/pinned Mac host key, restricted key storage and revocation procedure. Restrict Penny's automation account to reviewed maintenance/health commands; no unrestricted shell, sudo, interactive terminal, agent forwarding or access to personal files. Keep any human administrative account separate. Model output cannot select arbitrary shell commands or read SSH credentials. Same-LAN membership is not authentication; deny unauthorized clients and do not expose SSH to the public internet. Verify permitted operations and rejected unauthorized commands.
3. **Native inference:** Install a reviewed, version-pinned local inference runtime using Apple Metal acceleration; benchmark candidate models and record digest/version, context, memory use, generation speed, structured output and sustained reliability. Do not assume a specific model or 128K usable context. Retain the existing NucBox inference configuration.
4. **Private inference API:** Use the existing NucBox inference adapter for routine reasoning requests, not SSH shell commands. Bind inference to loopback behind an authenticated encrypted private transport (e.g., a separately restricted SSH tunnel or private TLS endpoint); choose the mechanism during implementation review. Restrict access to the authorized NucBox service; keep credentials outside model context and Git. Preserve identity verification, bounded input/output, timeouts, structured response validation, fixed sanitized diagnostics and scheduler fencing. No public ports, arbitrary model tools or access to NucBox data stores from the MacBook.
5. **Qualification and fallback:** Test identity/constitution, consent-controlled memory recall, learning, reasoning and coding against the existing baseline. Simulate MacBook outage, lost network, authentication rejection, timeout, malformed output and reboot. Use the certified NucBox backend only after safe task reconciliation; an uncertain request is not proof that work stopped. Preserve one active task, prevent duplicate external effects, fail closed on identity or policy failures, and prove rollback/recovery without losing memories or financial records. Confirm other NucBox services remain unaffected.
6. **Controlled activation:** Record benchmark and test evidence, approved configuration and rollback procedure; obtain founder cutover authorization before changing the primary backend. Confirm end-to-end operation before activating the continuous business workflow within existing Guardian, scheduler and zero-additional-spend limits. Keep public launch separately gated; no change to Web Bible.

Operational acceptance requires successful authorized SSH maintenance, rejected unauthorized access, authenticated private API inference, tested reboot recovery, verified primary/fallback behavior and unchanged authoritative NucBox identity/state. Exact account names, addresses, keys, runtime, model, thresholds and transport configuration are deployment-time decisions, not pre-approved implementation details. Never commit secrets.

### State and definition of done

Reuse the entities and transitions in DATA_SCHEMA.md, especially model_version, work_task, task_outcome, memory_record, opportunity, decision, compute_usage, audit_event and the ledger. Record model benchmark evidence, active configuration, task/outcome provenance and approved learning decisions. Before implementation, reconcile actual DDL and write a reviewed schema/state delta only for missing capabilities; no speculative duplicate tables.

Technical completion requires all six milestone acceptance gates to be evidenced, with one durable identity, certified primary and fallback inference, bounded recoverable execution, independently enforced permissions, verified learning and reconciled financial reporting. Commercial targets are tracked separately; passing technical tests does not establish profit. Hardware availability, actual live deployment state, model choice, numerical performance thresholds and cutover are still pending verification. Nothing in this plan authorizes spending, public deployment or immediate production changes.

## Workflow
Objective -> state/schema -> pseudocode -> implementation -> unit/integration tests. Meaningful structured logging, exception handling at boundaries, no private content in logs by default. Split modules exceeding 150 lines. No claimed test passes without execution.
