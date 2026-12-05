import test from "node:test";
import assert from "node:assert/strict";
import { projectCommandCenter } from "../kiosk/command-center-state.mjs";
import { commandCenterRows } from "../kiosk/command-center-view.mjs";

const now = 1000;
const revision = "a".repeat(40);
const task = (id, status, extra = {}) => ({
  board: "penny-business", id, title: `Task ${id}`, assignee: "penny", status,
  started_at: status === "running" ? 990 : null, deadline_at: null,
  artifact_count: null, revision, qc: null, ...extra,
});
const hermes = (tasks = [], events = [], connection = "connected") => ({
  connection, events, production: connection === "connected"
    ? { schema_version: 1, sampled_at: now, tasks, backlog: null } : null,
});
const brains = (extra = {}) => ({
  schema: "penny-brain-health/v1", sampled_at: now,
  local: { model: "qwen3:14b", status: "ready", checked_at: now },
  mac: { model: "penny-27b", status: "standby", checked_at: now },
  ...extra,
});
const find = (projection, key) => projection.tiles.find(item => item.key === key);

test("always renders exactly nine fixed command-center tiles", () => {
  const view = projectCommandCenter(hermes(), brains(), now);
  assert.equal(view.tiles.length, 9);
  assert.deepEqual(view.tiles.map(item => item.key), ["penny", "queue", "qc", "blocked", "activity", "deliverables", "tests", "macbook", "nucbox"]);
});

test("current work and queue counts come from admitted scheduler tasks", () => {
  const view = projectCommandCenter(hermes([task("t_run", "running"), task("t_ready", "ready"), task("t_review", "review")]), brains(), now);
  assert.equal(find(view, "penny").items[0].label, "Task t_run");
  assert.equal(find(view, "queue").items.find(item => item.label === "Ready").detail, "1");
  assert.equal(find(view, "queue").items.find(item => item.label === "Awaiting QC").detail, "1");
});

test("blocked cards do not invent a reason absent from the snapshot", () => {
  const view = projectCommandCenter(hermes([task("t_block", "blocked")]), brains(), now);
  assert.match(find(view, "blocked").items[0].detail, /block reason not exported/);
});

test("missing artifact and test evidence remain explicitly unknown", () => {
  const view = projectCommandCenter(hermes([task("t_1", "done")]), brains(), now);
  assert.equal(find(view, "deliverables").state, "unknown");
  assert.match(find(view, "deliverables").summary, /not connected/);
  assert.equal(find(view, "tests").state, "unknown");
  assert.match(find(view, "tests").summary, /not included/);
});

test("QC remains inactive until a fresh explicit worker heartbeat exists", () => {
  const view = projectCommandCenter(hermes(), brains(), now);
  assert.equal(view.indicators.nucbox.state, "inactive");
  assert.equal(find(view, "nucbox").state, "inactive");
  assert.match(find(view, "nucbox").items[1].detail, /Not registered/);
});

test("fresh QC worker heartbeat is active and standby is idle", () => {
  const active = projectCommandCenter(hermes(), brains({ qc_worker: { status: "running", checked_at: now } }), now);
  const idle = projectCommandCenter(hermes(), brains({ qc_worker: { status: "ready", checked_at: now } }), now);
  assert.equal(active.indicators.nucbox.state, "active");
  assert.equal(idle.indicators.nucbox.state, "idle");
});

test("runtime activity exposes only approved event metadata", () => {
  const view = projectCommandCenter(hermes([], [{ timestamp: 998, status: "tool_executing", tool_name: "read_file", private: "must not appear" }]), brains(), now);
  assert.equal(find(view, "activity").items[0].label, "TOOL EXECUTING");
  assert.equal(find(view, "activity").items[0].detail, "read_file");
  assert.equal(JSON.stringify(view).includes("must not appear"), false);
});

test("stale Hermes transport does not present stale task cards as live", () => {
  const view = projectCommandCenter(hermes([task("t_1", "running")], [], "stale"), brains(), now);
  assert.equal(view.sources.production, "stale");
  assert.equal(find(view, "penny").items.length, 0);
  assert.equal(find(view, "queue").state, "unknown");
});

test("Mac inference endpoint is distinguished from MacBook host health", () => {
  const view = projectCommandCenter(hermes(), brains(), now);
  assert.equal(find(view, "macbook").state, "idle");
  assert.match(find(view, "macbook").summary, /inference|penny-27b|standby/i);
});

test("tile overflow rotates without changing fixed tile count", () => {
  const view = projectCommandCenter(hermes([task("t1", "ready"), task("t2", "ready"), task("t3", "ready"), task("t4", "ready")]), brains(), now);
  const rows = commandCenterRows(view, 1000, 2);
  assert.equal(rows.length, 9);
  assert.equal(rows.find(item => item.key === "queue").visible.length, 2);
});
