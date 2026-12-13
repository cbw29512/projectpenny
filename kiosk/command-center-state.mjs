// Read-only nine-tile projection from existing Hermes and brain-health snapshots.
import { projectProduction, projectPennyAiStatus } from "./production-state.mjs";
const isRecord = value => value !== null && typeof value === "object" && !Array.isArray(value);
const isTime = value => Number.isSafeInteger(value) && value >= 0;
const makeTile = (key, title, state, summary, items = [], empty = "No current entries") =>
  ({ key, title, state, summary, items, empty });
const taskItems = (rows, detail) => rows.map(row => ({ label: row.title, detail: detail(row) }));
function modelEndpoint(snapshot, now, key) {
  const mac = snapshot?.[key];
  if (!isRecord(snapshot) || snapshot.schema !== "penny-brain-health/v1" ||
      !isTime(snapshot.sampled_at) || now - snapshot.sampled_at < -2 || now - snapshot.sampled_at > 30 ||
      !isRecord(mac) || typeof mac.status !== "string" || mac.status.length > 80 ||
      !isTime(mac.checked_at) || now - mac.checked_at < -2 || now - mac.checked_at > 30) {
    return { state: "unknown", summary: `${key === "mac" ? "MacBook" : "NucBox"} inference endpoint unavailable`, items: [] };
  }
  const status = mac.status.toLowerCase();
  const state = ["busy", "processing", "running", "active"].includes(status) ? "active"
    : ["ready", "standby", "idle"].includes(status) ? "idle" : "inactive";
  const model = typeof mac.model === "string" && mac.model.length <= 100 ? mac.model : "Model not reported";
  const metadata = [mac.parameter_size, mac.quantization_level].filter(v => typeof v === "string" && v.length <= 32).join(" · ");
  const context = isTime(mac.context_length) ? mac.context_length.toLocaleString() + " tokens" : "Unknown";
  const memory = isTime(mac.size_vram) ? (mac.size_vram / 1e9).toFixed(2) + " GB" : "Unknown";
  return { state, summary: `${model} · ${status}`, items: [{ label: "Model details", detail: metadata || "Not reported" }, { label: "Context", detail: context }, { label: "GPU allocation", detail: memory }] };
}
function gateway(snapshot, name, now) {
  const row = snapshot?.agent_gateways?.[name];
  return snapshot?.connection === "connected" && isRecord(row) && isTime(row.checked_at) &&
    now - row.checked_at >= -2 && now - row.checked_at <= 30 && ["online","parked","down","unknown"].includes(row.state) ? row.state : "unknown";
}
const indicator = (state, label, detail) => ({ state, label, detail });
function qcExamination(snapshot, now, connected) {
  const unavailable = { state: "unknown", summary: "Test-result evidence is not included in the current task snapshot schema", items: [] };
  if (!connected || !isRecord(snapshot)) return unavailable;
  const q = snapshot;
  const fields = ["schema", "run_id", "state", "sampled_at", "started_at", "case_count", "completed", "correct", "valid", "grounded", "critical_accepts", "current_case"];
  if (Object.keys(q).length !== fields.length || fields.some(key => !Object.hasOwn(q, key)) ||
      q.schema !== "penny-qc-exam/v1" || typeof q.run_id !== "string" ||
      !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(q.run_id) ||
      !["running", "completed", "aborted"].includes(q.state) ||
      !isTime(q.sampled_at) || !isTime(q.started_at) || q.started_at > q.sampled_at ||
      q.sampled_at > now + 2 || ![1, 24].includes(q.case_count) ||
      ![q.completed, q.correct, q.valid, q.grounded, q.critical_accepts].every(isTime) ||
      q.completed > q.case_count || q.valid > q.completed || q.grounded > q.valid ||
      q.correct > q.grounded || q.critical_accepts > q.valid - q.correct ||
      (q.state === "running" && (q.completed >= q.case_count || typeof q.current_case !== "string" ||
        !/^sem-0(?:0[1-9]|1[0-9]|2[0-4])$/.test(q.current_case))) ||
      (q.state !== "running" && q.current_case !== null) ||
      (q.state === "completed" && q.completed !== q.case_count)) {
    return { ...unavailable, summary: "QC examination telemetry rejected" };
  }
  const stale = q.state === "running" && now - q.sampled_at > 30;
  const passed = q.state === "completed" && q.correct * 100 >= q.case_count * 95 &&
    q.valid === q.case_count && q.grounded === q.case_count && q.critical_accepts === 0;
  const label = q.case_count === 1 ? "QC pilot" : "QC examination";
  const outcome = stale ? "last checkpoint stale" : q.state === "running" ? "in progress"
    : q.state === "aborted" ? "aborted" : passed ? "diagnostic passed" : "diagnostic failed";
  return {
    state: stale ? "unknown" : q.state === "running" ? "active" : passed ? "idle" : "warning",
    summary: `${label} · ${q.completed}/${q.case_count} · ${outcome}`,
    metrics: { total:q.case_count, completed:q.completed, correct:q.correct, grounded:q.grounded, critical:q.critical_accepts, state:q.state, stale, passed, current:q.current_case },
    items: [{ label: "Correct / evaluated", detail: `${q.correct}/${q.completed}` },
      { label: "Valid / exact evidence", detail: `${q.valid} / ${q.grounded}` },
      { label: "Critical false accepts", detail: String(q.critical_accepts) },
      { label: stale ? "Last reported case" : "Current case", detail: q.current_case ?? "None" },
      { label: "Checkpoint", detail: new Date(q.sampled_at * 1000).toLocaleTimeString() },
      { label: "Authorization", detail: "Diagnostic only · not production approval" }],
  };
}
// These optional fields require independently verified exporter/collector wiring.
export function projectUsage(row, role, now) {
  if (!isRecord(row) || Object.keys(row).length !== 9 ||
      row.schema !== "penny-agent-usage/v1" || row.role !== role ||
      row.source !== "hermes-session-route" ||
      typeof row.model !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,159}$/.test(row.model) ||
      ![row.sampled_at,row.observed_at,row.input_tokens,row.output_tokens,row.api_calls].every(isTime) ||
      row.observed_at > row.sampled_at || row.sampled_at > now+2 || now-row.sampled_at > 45 ||
      row.api_calls < 1 || !isTime(row.input_tokens+row.output_tokens) ||
      row.input_tokens+row.output_tokens === 0) return null;
  return {model:row.model,input:row.input_tokens,output:row.output_tokens,calls:row.api_calls,observed:row.observed_at};
}
export function projectQualifiedReport(row) {
  if (!isRecord(row) || Object.keys(row).length !== 12 ||
      row.schema !== "penny-qc-qualification/v1" ||
      row.report_sha256 !== "622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4" ||
      row.model !== "gpt-oss:20b" || row.production_authorized !== false ||
      ![row.case_count,row.correct,row.valid,row.grounded,row.critical_accepts,row.input_tokens,row.output_tokens].every(isTime) ||
      row.case_count !== 100 || row.correct !== 100 || row.valid !== 100 || row.grounded !== 100 ||
      row.critical_accepts !== 0 || row.input_tokens+row.output_tokens <= 0 ||
      row.input_tokens+row.output_tokens > 819200 || row.output_tokens > 409600 ||
      typeof row.case_seconds !== "number" || !Number.isFinite(row.case_seconds) || row.case_seconds < 0) return null;
  return {correct:row.correct,total:row.case_count,input:row.input_tokens,output:row.output_tokens,seconds:row.case_seconds};
}
export function projectCommandCenter(hermes, brains, now) {
  const connection = ["connected", "stale", "unavailable"].includes(hermes?.connection)
    ? hermes.connection : "unavailable";
  const board = projectProduction(connection === "connected" ? hermes.production : null, now);
  if (connection !== "connected") board.connection = connection;
  const pennyGateway = gateway(hermes, "penny", now), qcGateway = gateway(hermes, "qc", now);
  const researchGateway = gateway(hermes, "research", now);
  const producerTasks = (board.lanes?.running ?? []).filter(t => t.assignee.toLowerCase() === "penny");
  const penny = ["parked","down"].includes(pennyGateway) ? indicator("inactive", "DOWN", `Gateway ${pennyGateway}`)
    : projectPennyAiStatus(hermes && { ...hermes, production: { tasks: producerTasks } }, now);
  const live = board.connection === "connected";
  const lanes = live ? board.lanes : null;
  const running = lanes?.running ?? [], ready = lanes?.ready ?? [], review = lanes?.review ?? [];
  const rework = lanes?.rework ?? [], blocked = lanes?.blocked ?? [], done = lanes?.done ?? [];
  const unverified = lanes?.unverified ?? [], unknown = lanes?.unknown ?? [];
  const queue = live ? [
    ["Ready", ready.length], ["In progress", running.length], ["Awaiting QC", review.length],
    ["Rework", rework.length], ["Blocked", blocked.length], ["Verified done", done.length],
    ["Done · unverified", unverified.length], ["Unknown status", unknown.length],
    ["Planned backlog", board.plannedCount === null ? "Not connected" : board.plannedCount],
  ].map(([label, count]) => ({ label, detail: String(count) })).concat(
    [...ready, ...review, ...rework, ...(lanes?.backlog ?? [])].slice(0, 30).map(t => ({ label: t.title, detail: `${t.status ?? "planned"} · ${t.assignee ?? "unassigned"}` }))) : [];
  const events = Array.isArray(hermes?.events) ? hermes.events.filter(event =>
    isRecord(event) && isTime(event.timestamp) && event.timestamp <= now + 2 &&
    typeof event.status === "string" && event.status.length <= 160 &&
    (event.tool_name == null || (typeof event.tool_name === "string" && event.tool_name.length <= 160)))
    .sort((a, b) => b.timestamp - a.timestamp) : [];
  const recent = events.filter(event => now - event.timestamp >= -2 && now - event.timestamp <= 300);
  const activity = events.slice(0, 30).map(event => ({
    label: event.status.replaceAll("_", " ").toUpperCase(),
    detail: event.tool_name ?? "Runtime event", timestamp: event.timestamp,
  }));
  const artifacts = live ? Object.values(lanes).flat().filter(row =>
    row.admitted && Number.isSafeInteger(row.artifact_count)) : [];
  const artifactCount = artifacts.reduce((sum, row) => sum + row.artifact_count, 0);
  const mac = modelEndpoint(brains, now, "mac");
  // Local endpoint health is useful, but is not evidence of a particular role running.
  const nucbox = modelEndpoint(brains, now, "local");
  const exam = qcExamination(hermes?.qc_exam, now, connection === "connected");
  const qc = ["parked", "down"].includes(qcGateway) ? indicator("inactive", "DOWN", `Gateway ${qcGateway}`)
    : exam.state === "active" ? indicator("active", "WORKING", exam.summary)
    : qcGateway === "online" ? indicator("unknown", "ONLINE", "No live inspection observed · qualification only")
    : indicator("inactive", "UNKNOWN", "QC gateway or activity not verified");
  return {
    sources: { hermes: connection, production: board.connection,
      brains: mac.state === "unknown" ? "unavailable" : "connected" },
    indicators: { penny, qc },
    usage: {
      penny: projectUsage(connection === "connected" ? hermes?.agent_usage?.penny : null, "penny", now),
      qc: projectUsage(connection === "connected" ? hermes?.agent_usage?.qc : null, "qc", now),
      research: projectUsage(nucbox.state !== "unknown" ? brains?.agent_usage?.research : null, "research", now)
    },
    qualifiedReport: projectQualifiedReport(nucbox.state !== "unknown" ? brains?.qc_qualification : null),
    company: { ...projectCompanyQueue(board, researchGateway), researchBrain: nucbox,
      intelligence: projectExternalIntelligence(connection === "connected" ? hermes.external_intelligence : null, now) },
    overview: { assignment: live ? (producerTasks[0]?.title ?? "No running assignment") : "Scheduler unavailable",
      queue: live ? { ready:ready.filter(t=>t.assignee.toLowerCase()==="penny").length, running:producerTasks.length, rework:rework.filter(t=>t.assignee.toLowerCase()==="penny").length, blocked:blocked.filter(t=>t.assignee.toLowerCase()==="penny").length, review:review.length } : null, exam: exam.metrics ?? null, board, gatewayStates: {penny:pennyGateway,qc:qcGateway}, latestEvent: connection === "connected" ? recent.length ? {status:recent[0].status,timestamp:recent[0].timestamp} : null : null, qcAssignment: running.find(t=>t.assignee.toLowerCase()==="qc")?.title ?? null },
    tiles: [
      makeTile("penny", "PENNY · CURRENT WORK", penny.state, penny.detail,
        taskItems(producerTasks, row => `${row.assignee} · ${row.id}`),
        !live ? "Task assignment unavailable" : penny.state === "active"
          ? "Runtime active · task association unavailable in safe feed" : "No active task assignment"),
      makeTile("queue", "TASK QUEUE", live ? (blocked.length ? "warning" : running.length ? "active" : "idle") : "unknown",
        live ? `${board.admittedCount} admitted · ${board.plannedCount === null ? "planned backlog unavailable" : `${board.plannedCount} planned`}` : "Scheduler data unavailable", queue),
      makeTile("qc", "QC · MACBOOK", qc.state, `${qc.label} · ${qc.detail}`,
        [{ label: "Awaiting review", detail: live ? String(review.length) : "Unknown" },
         { label: "Returned for rework", detail: live ? String(rework.length) : "Unknown" },
         { label: "Verified completions", detail: live ? String(done.length) : "Unknown" },
         { label: "QC qualification", detail: exam.summary },
         ...taskItems(review, row => `Awaiting inspection · ${row.assignee}`),
         ...taskItems(running.filter(row => row.assignee.toLowerCase() === "qc"), row => `Assigned QC work · ${row.id}`)]),
      makeTile("blocked", "BLOCKED · NEEDS ATTENTION", live ? (blocked.length ? "warning" : "idle") : "unknown",
        live ? `${blocked.length} blocked task${blocked.length === 1 ? "" : "s"}` : "Blocked queue unavailable",
        taskItems(blocked, row => `${row.assignee} · block reason not exported`), "No blocked tasks"),
      makeTile("activity", "RECENT RUNTIME ACTIVITY", connection === "connected" ? (recent.length ? "active" : "idle") : "unknown",
        connection === "connected" ? `${recent.length} events in last 5 minutes · ${events.length} records loaded` : `Hermes ${connection}`, activity),
      makeTile("deliverables", "DELIVERABLES · FILE EVIDENCE", artifacts.length ? "idle" : "unknown",
        artifacts.length ? `${artifactCount} detected across ${artifacts.length} tasks` : "Artifact inventory not connected",
        artifacts.slice(0, 30).map(row => ({ label: row.title, detail: `${row.artifact_count} detected artifacts` })),
        "Unknown · missing evidence is not zero artifacts"),
      makeTile("tests", "TEST RESULTS · QUALIFICATION", exam.state,
        exam.summary, exam.items,
        "Connect authoritative CI evidence before showing pass/fail totals"),
      makeTile("macbook", "MACBOOK · SHARED BRAIN", mac.state, mac.summary, mac.items),
      makeTile("nucbox", "MONITORING · CONNECTIONS", connection === "connected" ? "idle" : "unknown",
        `Hermes ${connection} · production ${board.connection}`,
        [{ label: "Penny gateway", detail: pennyGateway }, { label: "QC gateway", detail: qcGateway },
         { label: "Shared inference", detail: mac.summary },
         { label: "NucBox inference endpoint", detail: nucbox.summary }]),
    ],
  };
}

// Only actual scheduler assignments; proposal content and recovery reasons
// need an independently qualified archive feed, not an inferred task title.
export function projectCompanyQueue(board, researchGateway) {
  try {
    const live = board?.connection === "connected";
    const lanes = live ? board.lanes : {};
    const research = rows => (rows ?? []).filter(t => t.assignee.toLowerCase() === "research");
    const running = research(lanes.running);
    const assigned = live ? research(lanes.ready).length + running.length : null;
    const status = ["down", "parked"].includes(researchGateway) ? "DOWN" :
      running.length ? "ASSIGNED" : researchGateway === "online" ? "ONLINE" : "UNKNOWN";
    return {status, assignment: live ? running[0]?.title ?? "No running assignment reported" : "Scheduler unavailable",
      assigned, blocked: live ? (lanes.blocked ?? []).length : null,
      suggestions: null, ownerDependencies: null, learning: null, communications: null, performance: null};
  } catch (error) {
    console.warn("Company queue unavailable", error.name);
    return {status:"UNKNOWN", assignment:"Scheduler unavailable", assigned:null, blocked:null,
      suggestions:null, ownerDependencies:null, learning:null, communications:null, performance:null};
  }
}


// The private trusted exporter verifies receipts; the browser only validates
// the bounded display schema. Missing/stale evidence never becomes zero.
export function projectExternalIntelligence(snapshot, now) {
  try {
    if (!isRecord(snapshot) || snapshot.schema !== "penny-external-intelligence/v1" ||
        !isTime(snapshot.sampled_at) || now - snapshot.sampled_at < -2 ||
        now - snapshot.sampled_at > 45 || !isRecord(snapshot.counts) ||
        Object.keys(snapshot.counts).length !== 3) return null;
    const levels = ["lead", "source_reported", "corroborated"];
    const counts = snapshot.counts;
    if (!levels.every(level => isTime(counts[level]))) return null;
    const total = levels.reduce((sum, level) => sum + counts[level], 0);
    if (total > 100 || !Array.isArray(snapshot.recent) ||
        snapshot.recent.length !== Math.min(5, total)) return null;
    const kinds = ["opportunity", "failure", "workflow", "market_signal"];
    const observed = {lead:0, source_reported:0, corroborated:0};
    for (const row of snapshot.recent) {
      if (!isRecord(row) || Object.keys(row).length !== 3 ||
          !kinds.includes(row.kind) || !levels.includes(row.level) ||
          !isTime(row.retrieved_at) || row.retrieved_at > snapshot.sampled_at) return null;
      if (++observed[row.level] > counts[row.level]) return null;
    }
    return {lead:counts.lead, reported:counts.source_reported,
      corroborated:counts.corroborated};
  } catch (error) {
    console.warn("External intelligence unavailable", error.name);
    return null;
  }
}
