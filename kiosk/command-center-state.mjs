// Read-only nine-tile projection from existing Hermes and brain-health snapshots.
import { projectProduction, projectPennyAiStatus, projectNucboxAiStatus } from "./production-state.mjs";

const isRecord = value => value !== null && typeof value === "object" && !Array.isArray(value);
const isTime = value => Number.isSafeInteger(value) && value >= 0;
const makeTile = (key, title, state, summary, items = [], empty = "No current entries") =>
  ({ key, title, state, summary, items, empty });
const taskItems = (rows, detail) => rows.map(row => ({ label: row.title, detail: detail(row) }));

function macEndpoint(snapshot, now) {
  const mac = snapshot?.mac;
  if (!isRecord(snapshot) || snapshot.schema !== "penny-brain-health/v1" ||
      !isTime(snapshot.sampled_at) || now - snapshot.sampled_at < -2 || now - snapshot.sampled_at > 30 ||
      !isRecord(mac) || typeof mac.status !== "string" || mac.status.length > 80 ||
      !isTime(mac.checked_at) || now - mac.checked_at < -2 || now - mac.checked_at > 30) {
    return { state: "unknown", summary: "Mac inference endpoint unavailable", items: [] };
  }
  const status = mac.status.toLowerCase();
  const state = ["busy", "processing", "running", "active"].includes(status) ? "active"
    : ["ready", "standby", "idle"].includes(status) ? "idle" : "inactive";
  const model = typeof mac.model === "string" && mac.model.length <= 100 ? mac.model : "Model not reported";
  return { state, summary: `${model} · ${status}`, items: [{ label: "Endpoint checked", detail: String(mac.checked_at) }] };
}

export function projectCommandCenter(hermes, brains, now) {
  const connection = ["connected", "stale", "unavailable"].includes(hermes?.connection)
    ? hermes.connection : "unavailable";
  const board = projectProduction(connection === "connected" ? hermes.production : null, now);
  if (connection !== "connected") board.connection = connection;
  const penny = projectPennyAiStatus(hermes, now);
  const nucbox = projectNucboxAiStatus(brains, now);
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
  ].map(([label, count]) => ({ label, detail: String(count) })) : [];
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
  const mac = macEndpoint(brains, now);
  const local = isRecord(brains) && brains.schema === "penny-brain-health/v1" &&
    isRecord(brains.local) && isTime(brains.sampled_at) && now - brains.sampled_at >= -2 &&
    now - brains.sampled_at <= 30 && isTime(brains.local.checked_at) &&
    now - brains.local.checked_at >= -2 && now - brains.local.checked_at <= 30
    ? `${brains.local.model ?? "Model unknown"} · ${brains.local.status ?? "status unknown"}`
    : "Local model health unavailable or stale";

  return {
    sources: { hermes: connection, production: board.connection,
      brains: mac.state === "unknown" ? "unavailable" : "connected" },
    indicators: { penny, nucbox },
    tiles: [
      makeTile("penny", "PENNY · CURRENT WORK", penny.state, penny.detail,
        taskItems(running, row => `${row.assignee} · ${row.id}`),
        !live ? "Task assignment unavailable" : penny.state === "active"
          ? "Runtime active · task association unavailable in safe feed" : "No active task assignment"),
      makeTile("queue", "TASK QUEUE", live ? (blocked.length ? "warning" : running.length ? "active" : "idle") : "unknown",
        live ? `${board.admittedCount} admitted · ${board.plannedCount === null ? "planned backlog unavailable" : `${board.plannedCount} planned`}` : "Scheduler data unavailable", queue),
      makeTile("qc", "INDEPENDENT QC", nucbox.state, `${nucbox.label} · ${nucbox.detail}`,
        [{ label: "Awaiting review", detail: live ? String(review.length) : "Unknown" },
         { label: "Returned for rework", detail: live ? String(rework.length) : "Unknown" },
         { label: "Verified completions", detail: live ? String(done.length) : "Unknown" }]),
      makeTile("blocked", "BLOCKED · NEEDS ATTENTION", live ? (blocked.length ? "warning" : "idle") : "unknown",
        live ? `${blocked.length} blocked task${blocked.length === 1 ? "" : "s"}` : "Blocked queue unavailable",
        taskItems(blocked, row => `${row.assignee} · block reason not exported`), "No blocked tasks"),
      makeTile("activity", "RECENT RUNTIME ACTIVITY", connection === "connected" ? (recent.length ? "active" : "idle") : "unknown",
        connection === "connected" ? `${recent.length} events in last 5 minutes · ${events.length} records loaded` : `Hermes ${connection}`, activity),
      makeTile("deliverables", "DELIVERABLES · FILE EVIDENCE", artifacts.length ? "idle" : "unknown",
        artifacts.length ? `${artifactCount} detected across ${artifacts.length} tasks` : "Artifact inventory not connected",
        artifacts.slice(0, 30).map(row => ({ label: row.title, detail: `${row.artifact_count} detected artifacts` })),
        "Unknown · missing evidence is not zero artifacts"),
      makeTile("tests", "TEST RESULTS · QUALIFICATION", "unknown",
        "Test-result evidence is not included in the current task snapshot schema", [],
        "Connect authoritative CI evidence before showing pass/fail totals"),
      makeTile("macbook", "MACBOOK · INFERENCE ENDPOINT", mac.state, mac.summary, mac.items),
      makeTile("nucbox", "NUCBOX · QC SERVER", nucbox.state, nucbox.detail,
        [{ label: "Local model", detail: local },
         { label: "QC worker", detail: isRecord(brains?.qc_worker)
           ? `${brains.qc_worker.status ?? "status unknown"} · heartbeat ${brains.qc_worker.checked_at ?? "unknown"}`
           : "Not registered · no worker heartbeat" }]),
    ],
  };
}
