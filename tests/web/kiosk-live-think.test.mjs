import test from "node:test";
import assert from "node:assert/strict";
import {pollDelay,thinkStatus} from "../../kiosk/state.mjs";
const idle={sampled_at:100,active:null,enabled:true,paused:false,counts:{}};
test("active work gets faster polling without inventing progress",()=>{
  assert.equal(pollDelay(idle),5000);
  assert.equal(pollDelay({...idle,counts:{queued:1}}),1000);
  assert.equal(pollDelay({...idle,active:{lease_until:120}}),1000);
  assert.equal(pollDelay(null),5000);
  assert.match(thinkStatus({...idle,active:{lease_until:120}}),/awaiting recorded output/);
  assert.match(thinkStatus({...idle,active:{lease_until:99}}),/Interrupted/);
  assert.match(thinkStatus({...idle,candidate_queue:{pending_count:1}}),/review required/);
  assert.match(thinkStatus(null),/unavailable/);
});

test("paused, disabled and uncertain queues do not cause fast polling",()=>{
  const queued={...idle,counts:{queued:1}};
  for(const patch of [{paused:true},{enabled:false},{uncertain:true}]) {
    assert.equal(pollDelay({...queued,...patch}),5000);
    // Preserve live observation during an interrupted or draining task.
    assert.equal(pollDelay({...queued,...patch,active:{lease_until:120}}),1000);
    assert.equal(pollDelay({...queued,...patch,visitor_busy:true}),1000);
  }
});
