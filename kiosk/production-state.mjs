// Read-only production projection, no network or scheduler writes.
export function projectProduction(snapshot, now, log = message => { if (typeof console !== "undefined") console.warn(message); }) {
  const lanes = {backlog:[],ready:[],running:[],review:[],rework:[],blocked:[],done:[],unverified:[],unknown:[]};
  const invalid = connection => ({connection,lanes,admittedCount:null,plannedCount:null,verifiedCount:null});
  const record = x => x !== null && typeof x === "object" && !Array.isArray(x);
  const integer = x => Number.isSafeInteger(x) && x >= 0;
  const str = x => typeof x === "string" && x.trim().length > 0 && x.length <= 160;
  const sha = x => typeof x === "string" && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(x);
  const nullable = (x, check) => x === null || check(x);
  try {
    // Fail closed rather than silently dropping invalid cards.
    if (!record(snapshot) || snapshot.schema_version !== 1 || !integer(now) ||
        !integer(snapshot.sampled_at) || !Array.isArray(snapshot.tasks) ||
        (snapshot.backlog !== null && !Array.isArray(snapshot.backlog)) || snapshot.tasks.length > 200 ||
        (snapshot.backlog?.length ?? 0) > 200) throw Error("Invalid snapshot");
    const age = now - snapshot.sampled_at;
    if (age > 45 || age < -2) return invalid("stale");
    const ids = new Set(), planned = new Set();
    const map = new Map([["triage","backlog"],["todo","backlog"],["scheduled","backlog"],
      ["ready","ready"],["running","running"],["review","review"],["changes_requested","rework"],
      ["rework","rework"],["blocked","blocked"],["failed","blocked"]]);
    // Validate the entire snapshot before populating display lanes.
    for (const t of snapshot.tasks) {
      if (!record(t) || ![t.board,t.id,t.title,t.assignee,t.status].every(str) ||
          !nullable(t.started_at, v => integer(v) && v <= snapshot.sampled_at) ||
          !nullable(t.deadline_at, integer) ||
          (t.started_at !== null && t.deadline_at !== null && t.deadline_at < t.started_at) ||
          !nullable(t.artifact_count, integer) || !nullable(t.revision, sha)) throw Error("Invalid task metadata");
      const key = JSON.stringify([t.board,t.id]);
      if (ids.has(key)) throw Error("Duplicate task");
      ids.add(key);
      if (t.qc !== null && (!record(t.qc) || !str(t.qc.reviewer) ||
          !sha(t.qc.revision) || !["pass","fail","blocked"].includes(t.qc.verdict) ||
          !integer(t.qc.reviewed_at) || t.qc.reviewed_at > snapshot.sampled_at ||
          !str(t.qc.evidence_ref))) throw Error("Invalid QC metadata");
    }
    for (const p of (snapshot.backlog ?? [])) {
      if (!record(p) || !str(p.id) || !str(p.title) || planned.has(p.id)) throw Error("Invalid planned item");
      planned.add(p.id);
    }
    for (const t of snapshot.tasks) {
      // The adapter must authenticate reviewer identity; this is a second guard.
      const matched = t.qc !== null && t.revision !== null && t.qc.revision === t.revision &&
        t.qc.reviewer.trim().toLowerCase() !== t.assignee.trim().toLowerCase();
      const verdict = matched ? t.qc.verdict : null;
      const terminal = ["done","completed"].includes(t.status);
      let lane = terminal ? (verdict === "pass" ? "done" : "unverified") : (map.get(t.status) ?? "unknown");
      // Native correction can return a failed submission to ready. Preserve
      // the evidenced failure until the next production claim, without
      // pretending a running correction is still waiting for work.
      if (terminal || t.status === "review" || t.status === "ready") {
        if (verdict === "fail") lane = "rework";
        if (verdict === "blocked") lane = "blocked";
      }
      lanes[lane].push({board:t.board,id:t.id,title:t.title,assignee:t.assignee,status:t.status,
        started_at:t.started_at,deadline_at:t.deadline_at,artifact_count:t.artifact_count,
        revision:t.revision,qc_verdict:verdict,admitted:true});
    }
    for (const p of (snapshot.backlog ?? [])) lanes.backlog.push({id:p.id,title:p.title,admitted:false});
    return {connection:"connected",lanes,admittedCount:snapshot.tasks.length,
      plannedCount:snapshot.backlog?.length ?? null,verifiedCount:lanes.done.length};
  } catch (error) {
    // Never display partially validated records or log private input data.
    for (const lane of Object.values(lanes)) lane.length = 0;
    try { log("Production snapshot rejected: invalid metadata"); } catch { /* logging must not prevent safe fallback */ }
    return invalid("unavailable");
  }
}

const aiRecord = value => value !== null && typeof value === "object" && !Array.isArray(value);
const aiTimestamp = value => Number.isSafeInteger(value) && value >= 0;
const aiResult = (state, detail) => ({
  state, label: state === "active" ? "ACTIVE" : state === "idle" ? "IDLE" : "INACTIVE", detail,
});

// A running Kanban assignment or a recent non-terminal Hermes event means Penny is working.
// A fresh telemetry connection with no active session means she is idle, not offline.
export function projectPennyAiStatus(snapshot, now) {
  const inactive = detail => aiResult("inactive", detail);
  const idle = detail => aiResult("idle", detail);
  const active = detail => aiResult("active", detail);
  if (!aiRecord(snapshot) || !aiTimestamp(now) || snapshot.connection !== "connected" ||
      !Array.isArray(snapshot.events)) {
    return inactive("Hermes telemetry unavailable");
  }
  const running = Array.isArray(snapshot.production?.tasks)
    ? snapshot.production.tasks.filter(task => aiRecord(task) && task.status === "running").length : 0;
  if (running > 0) return active(`Executing ${running} assigned task${running === 1 ? "" : "s"}`);
  let latest = null;
  for (const event of snapshot.events) {
    if (!aiRecord(event) || !aiTimestamp(event.timestamp) || typeof event.status !== "string") continue;
    // Preserve source order when events share a one-second timestamp.
    if (latest === null || event.timestamp >= latest.timestamp) latest = event;
  }
  if (latest === null) return idle("Connected · waiting for assignment");
  const age = now - latest.timestamp;
  if (age < -2) return inactive("Invalid Hermes event timestamp");
  if (["failed","interrupted","error"].includes(latest.status)) {
    return inactive(`Last session ${latest.status}`);
  }
  if (["session_ended","completed"].includes(latest.status)) {
    return idle("Session ended · waiting for assignment");
  }
  const activeStatuses = new Set([
    "session_started","model_processing","tool_executing","tool_returned","response_received",
  ]);
  if (age <= 180 && activeStatuses.has(latest.status)) {
    const detail = latest.tool_name
      ? `Working · ${latest.tool_name}` : "Processing assigned work";
    return active(detail);
  }
  return idle("No active session · waiting for assignment");
}

// The generic Ollama health check is not proof that the independent QC worker exists.
// Only a fresh, explicit qc_worker heartbeat can produce green or idle QC states.
export function projectNucboxAiStatus(snapshot, now) {
  const inactive = detail => aiResult("inactive", detail);
  const idle = detail => aiResult("idle", detail);
  const active = detail => aiResult("active", detail);
  if (!aiRecord(snapshot) || snapshot.schema !== "penny-brain-health/v1" ||
      !aiTimestamp(now) || !aiTimestamp(snapshot.sampled_at)) {
    return inactive("NucBox health unavailable");
  }
  const sampleAge = now - snapshot.sampled_at;
  if (sampleAge < -2 || sampleAge > 30) return inactive("NucBox heartbeat expired");
  const local = snapshot.local;
  if (!aiRecord(local) || typeof local.status !== "string" ||
      !aiTimestamp(local.checked_at) || now - local.checked_at < -2 ||
      now - local.checked_at > 30) {
    return inactive("Local inference health unavailable");
  }
  const model = typeof local.model === "string" && local.model.length <= 100
    ? local.model : "Local model";
  const worker = snapshot.qc_worker;
  if (!aiRecord(worker)) {
    return inactive(`${model} ready · QC worker not registered`);
  }
  if (typeof worker.status !== "string" || !aiTimestamp(worker.checked_at) ||
      now - worker.checked_at < -2 || now - worker.checked_at > 30) {
    return inactive("QC worker heartbeat expired");
  }
  const status = worker.status.toLowerCase();
  if (["busy","processing","running","active"].includes(status)) {
    return active(`QC worker active · ${model}`);
  }
  if (["ready","standby","idle"].includes(status)) {
    return idle(`QC worker ready · ${model}`);
  }
  return inactive(`QC worker ${status}`);
}
