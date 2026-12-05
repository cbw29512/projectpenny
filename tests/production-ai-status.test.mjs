import test from "node:test";
import assert from "node:assert/strict";
import {
  projectPennyAiStatus,
  projectNucboxAiStatus,
} from "../kiosk/production-state.mjs";

const now = 1000;
const hermes = (events=[], production=null, connection="connected") => ({
  connection, events, production,
});
const brains = (localStatus="ready", extra={}) => ({
  schema:"penny-brain-health/v1",
  sampled_at:now,
  local:{model:"qwen3:14b",status:localStatus,checked_at:now},
  mac:{model:"penny-qwen3.8-27b",status:"standby",checked_at:now},
  ...extra,
});

test("Penny is active when the scheduler reports a running assignment", () => {
  const result=projectPennyAiStatus(hermes([], {tasks:[{status:"running"}]}),now);
  assert.equal(result.state,"active");
});

test("Penny is active during a recent model request", () => {
  const result=projectPennyAiStatus(hermes([{timestamp:990,status:"model_processing"}]),now);
  assert.equal(result.state,"active");
});

test("Penny is idle after the Hermes session ends", () => {
  const result=projectPennyAiStatus(hermes([{timestamp:999,status:"session_ended"}]),now);
  assert.equal(result.state,"idle");
});

test("Penny honors a terminal event sharing a timestamp with the prior response", () => {
  const events=[
    {timestamp:999,status:"response_received"},
    {timestamp:999,status:"session_ended"},
  ];
  const result=projectPennyAiStatus(hermes(events),now);
  assert.equal(result.state,"idle");
});

test("Penny is idle when telemetry is healthy and no session exists", () => {
  const result=projectPennyAiStatus(hermes(),now);
  assert.equal(result.state,"idle");
});

test("Penny is inactive when telemetry is unavailable", () => {
  const result=projectPennyAiStatus(hermes([],null,"stale"),now);
  assert.equal(result.state,"inactive");
});

test("Penny is inactive after a failed session", () => {
  const result=projectPennyAiStatus(hermes([{timestamp:999,status:"failed"}]),now);
  assert.equal(result.state,"inactive");
});

test("NucBox is inactive when its QC worker has not been registered", () => {
  const result=projectNucboxAiStatus(brains(),now);
  assert.equal(result.state,"inactive");
  assert.match(result.detail,/QC worker not registered/);
});

test("NucBox QC worker is active only with a fresh active worker heartbeat", () => {
  const result=projectNucboxAiStatus(brains("ready", {
    qc_worker:{status:"running",checked_at:now},
  }),now);
  assert.equal(result.state,"active");
});

test("NucBox QC worker is grey while ready and waiting", () => {
  const result=projectNucboxAiStatus(brains("ready", {
    qc_worker:{status:"ready",checked_at:now},
  }),now);
  assert.equal(result.state,"idle");
});

test("NucBox is inactive when the QC worker heartbeat expires", () => {
  const result=projectNucboxAiStatus(brains("ready", {
    qc_worker:{status:"ready",checked_at:now-31},
  }),now);
  assert.equal(result.state,"inactive");
});

test("NucBox is inactive when brain health is stale", () => {
  const result=projectNucboxAiStatus({...brains(),sampled_at:now-31},now);
  assert.equal(result.state,"inactive");
});
