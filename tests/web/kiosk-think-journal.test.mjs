import test from "node:test";
import assert from "node:assert/strict";
import {validThinkEvents,thinkJournal} from "../../kiosk/state.mjs";
const event={event_id:"plan:1",at:100,kind:"planner",status:"no_eligible_work",title:null};
test("journal displays actual ordered event summaries",()=>{
  const newer={...event,event_id:"review:2",at:101,kind:"candidate_review",status:"deferred",title:"Sticker idea"};
  assert.equal(validThinkEvents([event,newer],101),true);
  assert.match(thinkJournal([event,newer])[0],/deferred.*Sticker idea/);
  assert.equal(validThinkEvents([event,event],101),false);
  assert.equal(validThinkEvents([newer],100),false);
  assert.equal(validThinkEvents([{...event,kind:"private_chat"}],101),false);
  assert.deepEqual(thinkJournal(undefined),["Decision history unavailable"]);
});
