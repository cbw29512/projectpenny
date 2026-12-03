import test from "node:test";
import assert from "node:assert/strict";
import {watchNext,activityRows} from "../../kiosk/command.mjs";
const state={active:null,visitor_busy:false,uncertain:false,paused:false,enabled:true,counts:{},sampled_at:100};
test("watch next prioritizes runtime safety, never invents queue items",()=>{
 assert.equal(watchNext({...state,uncertain:true})[0],"Verify inference recovery");
 assert.equal(watchNext({...state,counts:{queued:1}})[0],"Dispatch queued work");
 assert.equal(watchNext(state)[0],"Await eligible authorized work");
});
test("overdue unmeasured experiment is review, not a failure",()=>{
 assert.deepEqual(watchNext({...state,business_board:[{state:"overdue",title:"Sticker",updated_at:1,opportunity_id:"a"}]}),["Review Sticker","Deadline passed without a recorded measurement"]);
});
test("newest first, stable ties, measurement not classified as success",()=>{
 const old={event_id:"a",at:1,status:"failed",kind:"business_task",title:"Old"};
 const newer={event_id:"b",at:2,status:"measured",kind:"experiment",title:"New"};
 const rows=activityRows([old,newer]);
 assert.equal(rows[0].at,2);assert.equal(rows[0].tone,"new");
 assert.equal(rows[1].tone,"loss");
 assert.equal(activityRows([])[0].at,null);
});
