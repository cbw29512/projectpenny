import test from "node:test";
import assert from "node:assert/strict";
import {reaction, expressions} from "../../kiosk/emotion.mjs";
const base = {sampled_at:1000,active:null,visitor_busy:false,uncertain:false,paused:false,enabled:true,counts:{},recent:[],latest_measurement:null};
const draft = {status:"succeeded",finished_at:990,hypothesis:"unverified demand"};
test("idle and stale never celebrate",()=>{
  assert.equal(reaction(base).emotion,"neutral");
  assert.equal(reaction(null).emotion,"neutral");
  assert.equal(reaction({...base,recent:[{...draft,finished_at:1}]}).emotion,"neutral");
});
test("real active work and uncertainty take precedence",()=>{
  assert.equal(reaction({...base,active:{lease_until:1100},recent:[draft]}).emotion,"focused");
  assert.equal(reaction({...base,active:{lease_until:999}}).emotion,"concerned");
  assert.equal(reaction({...base,uncertain:true,recent:[draft]}).emotion,"concerned");
});
test("task completion is not business success",()=>{
  const r=reaction({...base,recent:[draft]});
  assert.equal(r.emotion,"pleased");
  assert.match(r.comment,/not yet/);
  assert.equal(reaction({...base,recent:[{...draft,hypothesis:null}]}).emotion,"reflective");
  assert.equal(reaction({...base,recent:[{...draft,status:"failed"}]}).emotion,"reflective");
});
test("measured outcome determines celebration or disappointment",()=>{
  const m={recorded_at:999,target:5,measured_count:3};
  const miss=reaction({...base,latest_measurement:m});
  assert.equal(miss.emotion,"disappointed");
  assert.match(miss.comment,/3 of 5/);
  assert.match(miss.comment,/cause is not yet established/);
  assert.equal(reaction({...base,latest_measurement:{...m,measured_count:5}}).emotion,"celebrating");
  assert.equal(reaction({...base,latest_measurement:{...m,measured_count:null}}).emotion,"neutral");
});
test("every reaction has a face; no pretend planning",()=>{
  assert.equal(reaction({...base,paused:true}).emotion,"patient");
  assert.equal(reaction({...base,latest_plan:{outcome:"no_eligible_work"}}).emotion,"patient");
  for(const r of [reaction(base),reaction(null),reaction({...base,paused:true})])
    assert.ok(expressions[r.emotion]);
});

test("optimism does not erase setbacks or blockers",()=>{
  const missed = reaction({...base,latest_measurement:{recorded_at:999,target:5,measured_count:3}});
  assert.match(missed.comment,/3 of 5/);
  assert.match(missed.comment,/Target missed/);
  assert.match(missed.comment,/The mission stays/);
  assert.match(reaction({...base,uncertain:true}).comment,/verified recovery/);
  assert.match(reaction({...base,paused:true}).comment,/authorization/);
  assert.match(reaction(null).comment,/No new progress can be confirmed/);
  assert.match(reaction({...base,recent:[draft]}).comment,/not yet/);
});

test("overdue business evidence takes precedence over old draft success",()=>{
  const row={opportunity_id:"a",title:"Travel checklist",state:"overdue",lane:"working",updated_at:100};
  const s={...base,recent:[draft],business_board:[row]};
  const r=reaction(s);
  assert.equal(r.emotion,"concerned");
  assert.match(r.comment,/Travel checklist/);
  assert.match(r.comment,/without a recorded measurement/);
  assert.equal(reaction({...s,active:{lease_until:1100}}).emotion,"focused");
  assert.equal(reaction({...s,uncertain:true}).emotion,"concerned");
  assert.doesNotMatch(reaction({...s,business_board:[{...row,state:"stopped",lane:"closed_unmeasured"}]}).comment,/deadline passed/);
});
test("pending ideas recommend evaluation without pretending research",()=>{
  const s={...base,business_board:[{lane:"new",state:"proposed"}]};
  assert.match(reaction(s).comment,/awaiting evaluation/);
  assert.match(reaction(s).comment,/before approval/);
  assert.match(reaction({...s,paused:true}).comment,/authorization/);
});

test("unresolved candidate drives next business action",()=>{
  const s={...base,candidate_queue:{pending_count:1,latest_title:"Sticker idea"}};
  assert.match(reaction(s).comment,/Sticker idea/);
  assert.match(reaction(s).comment,/positive profit/);
  assert.equal(reaction({...s,active:{lease_until:1100}}).emotion,"focused");
});

test("recorded sticker events inspire humor without inventing sales",()=>{
  const event={event_id:"sticker-render:a",kind:"business_task",at:999,status:"sticker_prototype_rendered",title:"Sticker idea"};
  const s={...base,think_events:[event]};
  assert.match(reaction(s).comment,/private sticker prototype is rendered/);
  assert.equal(reaction(s).emotion,"pleased");
  assert.equal(reaction({...s,think_events:[{...event,at:1}]}).emotion,"neutral");
  assert.equal(reaction({...s,active:{lease_until:1100}}).emotion,"focused");
  assert.equal(reaction({...s,think_events:[{...event,status:"sticker_review_failed"}]}).emotion,"disappointed");
  assert.match(reaction({...s,think_events:[{...event,status:"sticker_review_passed"}]}).comment,/not a sale/);
  assert.equal(reaction({...s,latest_measurement:{recorded_at:1000,target:1,measured_count:1}}).emotion,"celebrating");
});
