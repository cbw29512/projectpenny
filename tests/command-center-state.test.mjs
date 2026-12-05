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
  assert.equal(find(view, "nucbox").state, "idle");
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
  const queue = find(view, "queue");
  const pages = Math.ceil(queue.items.length / 2);
  const visible = [];
  for (let page = 0; page < pages; page++) {
    const rows = commandCenterRows(view, page * 8, 2);
    assert.equal(rows.length, 9);
    const tile = rows.find(item => item.key === "queue");
    assert.equal(tile.page, page + 1);
    assert.ok(tile.visible.length > 0 && tile.visible.length <= 2);
    visible.push(...tile.visible);
  }
  assert.deepEqual(visible, queue.items);
});

const examSnapshot = (extra = {}) => ({
  schema: "penny-qc-exam/v1", run_id: "12345678-1234-4123-8123-123456789abc",
  state: "running", sampled_at: now, started_at: now - 20, case_count: 24,
  completed: 6, correct: 5, valid: 6, grounded: 6, critical_accepts: 0,
  current_case: "sem-007", ...extra,
});
const examView = (extra = {}, connection = "connected") =>
  projectCommandCenter({ ...hermes([], [], connection), qc_exam: examSnapshot(extra) }, brains(), now);

test("live QC qualification uses measured case counts but not the worker light", () => {
  const view = examView();
  assert.equal(find(view, "tests").state, "active");
  assert.match(find(view, "tests").summary, /6\/24.*in progress/);
  assert.equal(view.indicators.nucbox.state, "inactive");
  assert.match(find(view, "qc").items[3].detail, /6\/24/);
  assert.equal(view.indicators.qc.state, "active");
});

test("stale examination checkpoint is not active", () => {
  const view = examView({ sampled_at: now - 40, started_at: now - 50 });
  assert.equal(find(view, "tests").state, "unknown");
  assert.match(find(view, "tests").summary, /stale/);
});

test("complete diagnostic never authorizes production", () => {
  const view = examView({ state: "completed", completed: 24, correct: 23,
    valid: 24, grounded: 24, current_case: null });
  assert.match(find(view, "tests").summary, /diagnostic passed/);
  assert.match(find(view, "tests").items.at(-1).detail, /not production approval/);
  assert.equal(view.indicators.nucbox.state, "inactive");
});

test("critical false accept and incomplete qualification cannot pass", () => {
  const bad = examView({ state: "completed", completed: 24, correct: 23,
    valid: 24, grounded: 24, critical_accepts: 1, current_case: null });
  assert.match(find(bad, "tests").summary, /diagnostic failed/);
  assert.match(find(examView({ state: "completed", current_case: null }), "tests").summary, /rejected/);
});

test("malformed counts and private fields are rejected", () => {
  for (const extra of [{ correct: 7 }, { current_case: "secret prompt" }, { private: "secret prompt" }]) {
    const tile = find(examView(extra), "tests");
    assert.match(tile.summary, /rejected/);
    assert.equal(JSON.stringify(tile).includes("secret prompt"), false);
  }
});

test("disconnected transport cannot present QC examination as live", () => {
  assert.equal(find(examView({}, "stale"), "tests").state, "unknown");
  assert.notEqual(examView({}, "stale").indicators.qc.state, "active");
});
