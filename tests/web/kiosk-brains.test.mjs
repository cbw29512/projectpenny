import test from "node:test";
import assert from "node:assert/strict";
import {healthState} from "../../kiosk/brains.mjs";
test("independent fresh health, never labels loaded as working",()=>{
 const state={schema:"penny-brain-health/v1",sampled_at:100,
  local:{model:"qwen3:14b",status:"ready",checked_at:99},
  mac:{model:"qwen3.8:27b-q4_K_M",status:"unreachable",checked_at:98}};
 assert.equal(healthState(state,"local",100),"ready");
 assert.equal(healthState(state,"mac",100),"unreachable");
 assert.equal(healthState(state,"local",111),"unknown");
 assert.equal(healthState({...state,mac:{...state.mac,status:"working"}},"mac",100),"unknown");
});
