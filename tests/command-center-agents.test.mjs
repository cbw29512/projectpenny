import test from "node:test";
import assert from "node:assert/strict";
import { projectCommandCenter } from "../kiosk/command-center-state.mjs";
const now = 1000;
const task = (id, status, assignee) => ({
  board: "penny-business", id, title: id, assignee, status,
  started_at: null, deadline_at: null, artifact_count: null, revision: null, qc: null,
});
const view = (tasks = [], qc = "online", penny = "online", checked_at = now) =>
  projectCommandCenter({ connection: "connected", events: [],
    agent_gateways: { penny: {state: penny, checked_at}, qc: {state: qc, checked_at} },
    production: {schema_version: 1, sampled_at: now, tasks, backlog: null} }, null, now);

test("QC gateway parked does not mark Penny down", () => {
  const projected = view([], "parked");
  assert.equal(projected.indicators.qc.label, "DOWN");
  assert.equal(projected.indicators.penny.state, "idle");
});
test("online QC alone is not proof of active or idle work", () => {
  assert.equal(view().indicators.qc.label, "ONLINE");
  assert.equal(view().indicators.qc.state, "unknown");
});
test("QC task assignment is not misattributed to Penny", () => {
  const projected = view([task("inspect export", "running", "qc")]);
  assert.equal(projected.indicators.penny.state, "idle");
  assert.equal(projected.tiles.find(t => t.key === "penny").items.length, 0);
  assert.match(projected.tiles.find(t => t.key === "qc").items.at(-1).label, /inspect export/);
});
test("queue lists actual tasks and assignees", () => {
  const projected = view([task("build puzzle", "ready", "penny"), task("check PDF", "review", "penny")]);
  const queue = projected.tiles.find(t => t.key === "queue");
  assert.ok(queue.items.some(t => t.label === "build puzzle" && t.detail === "ready · penny"));
  assert.ok(queue.items.some(t => t.label === "check PDF" && t.detail === "review · penny"));
});
test("expired gateway probe never proves QC online", () => {
  assert.equal(view([], "online", "online", now - 40).indicators.qc.label, "UNKNOWN");
});
