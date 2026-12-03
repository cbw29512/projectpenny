import test from "node:test";
import assert from "node:assert/strict";
import {commandState,validQueuedWork,queueLines} from "../../kiosk/command.mjs";
const s={sampled_at:100,active:null,paused:false,enabled:true,uncertain:false,visitor_busy:false,counts:{}};
test("status is derived only from actual recorded runtime evidence",()=>{
 assert.equal(commandState(s)[0],"Idle");
 assert.equal(commandState(null)[0],"Unavailable");
 assert.equal(commandState({...s,paused:true})[0],"Paused");
 assert.equal(commandState({...s,uncertain:true})[0],"Recovery required");
 assert.equal(commandState({...s,visitor_busy:true})[0],"Replying");
 assert.equal(commandState({...s,active:{kind:"business draft",lease_until:101}})[0],"Brainstorming");
 assert.equal(commandState({...s,active:{kind:"workshop",lease_until:99}})[0],"Interrupted");
});
test("queue is bounded, private and labels expiry without predicting dispatch",()=>{
 const row={task_id:"00000000-0000-0000-0000-000000000001",kind:"memory review",title:null,submitted_at:10,deadline:99};
 assert.ok(validQueuedWork([row],100));
 assert.match(queueLines([row],100)[0],/expired/);
 assert.ok(!validQueuedWork([{...row,payload:"secret"}],100));
 assert.ok(!validQueuedWork([row,row],100));
 assert.match(queueLines(undefined,100)[0],/unavailable/);
});
