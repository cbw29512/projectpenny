import test from "node:test";
import assert from "node:assert/strict";
import { projectCommandCenter } from "../kiosk/command-center-state.mjs";
import { renderCommandOverview, productionFloorRows, floorAgentStatus } from "../kiosk/command-center-view.mjs";

const now = 1000;
const q = {schema:"penny-qc-exam/v1",run_id:"12345678-1234-4123-8123-123456789abc",
  state:"running",sampled_at:now,started_at:900,case_count:24,completed:16,correct:15,
  valid:16,grounded:15,critical_accepts:0,current_case:"sem-017"};
const task = (id, status, assignee) => ({board:"penny-business",id,title:id,assignee,status,
  started_at:null,deadline_at:null,artifact_count:null,revision:null,qc:null});
const feed = (exam=q, connection="connected") => ({connection,events:[],qc_exam:exam,
  production:{schema_version:1,sampled_at:now,backlog:null,tasks:[
    task("Build product","running","penny"),task("Next product","ready","penny"),
    task("Review file","review","penny"),task("Other inspection","running","qc")
  ]}});
const doc = () => {
  const nodes = new Map();
  return {getElementById(id) {
    if (!nodes.has(id)) nodes.set(id,{textContent:"",dataset:{},classList:{toggle(){}}});
    return nodes.get(id);
  }};
};
test("headline cards reflect validated task and examination measurements", () => {
  const projection=projectCommandCenter(feed(),null,now), root=doc();
  renderCommandOverview(root,projection);
  assert.equal(root.getElementById("penny-current").textContent,"Build product");
  assert.equal(root.getElementById("penny-running").textContent,"1");
  assert.equal(root.getElementById("penny-ready").textContent,"1");
  assert.equal(root.getElementById("qc-waiting").textContent,"1");
  assert.equal(root.getElementById("qc-exam-count").textContent,"16/24");
  assert.equal(root.getElementById("qc-exam-progress").value,16);
  assert.equal(root.getElementById("qc-incorrect").textContent,"1");
  assert.equal(root.getElementById("qc-accuracy").textContent,"93.8%");
});
test("stale exam is explicitly historical, not active", () => {
  const root=doc(), projected=projectCommandCenter(feed({...q,sampled_at:950}),null,now);
  renderCommandOverview(root,projected);
  assert.equal(root.getElementById("qc-exam-heading").textContent,"LAST CHECKPOINT · STALE");
  assert.equal(root.getElementById("qc-exam-progress").dataset.outcome,"stale");
  assert.notEqual(projected.indicators.qc.state,"active");
});
test("invalid or disconnected data clears visible counts", () => {
  const root=doc();
  for (const input of [feed({...q,correct:25}),feed(q,"stale")]) {
    renderCommandOverview(root,projectCommandCenter(input,null,now));
    assert.equal(root.getElementById("qc-exam-progress").hidden,true);
    assert.equal(root.getElementById("qc-correct").textContent,"—");
    assert.equal(root.getElementById("qc-exam-count").textContent,"—");
  }
  assert.equal(root.getElementById("penny-ready").textContent,"—");
});
test("failed qualification never looks like a pass", () => {
  const root=doc(), exam={...q,state:"completed",completed:24,correct:23,valid:24,grounded:23,current_case:null};
  renderCommandOverview(root,projectCommandCenter(feed(exam),null,now));
  assert.equal(root.getElementById("qc-exam-heading").textContent,"DIAGNOSTIC FAILED");
  assert.equal(root.getElementById("qc-exam-progress").dataset.outcome,"failed");
});

test("production floor contains real assignments, never unverified approvals", () => {
  const source=feed();
  source.production.tasks.push(task("Unverified done","done","penny"),task("Needs fixing","changes_requested","penny"));
  const p=projectCommandCenter(source,null,now), rows=productionFloorRows(p.overview.board,now,5);
  const lane=key=>rows.find(row=>row.key===key);
  assert.equal(lane("building").count,1);
  assert.equal(lane("review").count,2);
  assert.equal(lane("rework").count,1);
  assert.equal(lane("approved").count,0);
  assert.equal(lane("attention").rows[0].title,"Unverified done");
});
test("color-coded status uses observed profile activity, not model residency", () => {
  const source=feed();
  source.agent_gateways={penny:{state:"online",checked_at:now},qc:{state:"online",checked_at:now}};
  source.events=[{timestamp:now,status:"model_processing"}];
  let p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).state,"thinking");
  assert.equal(floorAgentStatus(p,"qc",now).state,"inspecting");
  source.events=[{timestamp:now,status:"tool_executing"}];
  p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).state,"working");
  source.events=[];
  p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).label,"ASSIGNED");
  source.agent_gateways.qc.state="parked";
  p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"qc",now).state,"down");
});
test("idle requires terminal evidence; blocked tasks and stale gateways differ",()=>{
  const source=feed(null);
  source.agent_gateways={penny:{state:"online",checked_at:now},qc:{state:"online",checked_at:now}};
  source.production.tasks=[];
  source.events=[{timestamp:now,status:"session_ended"}];
  let p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).state,"idle");
  assert.equal(floorAgentStatus(p,"qc",now).state,"unknown");
  source.events=[];
  source.production.tasks=[task("Blocked","blocked","penny")];
  p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).state,"blocked");
  source.agent_gateways.penny.checked_at=now-50;
  p=projectCommandCenter(source,null,now);
  assert.equal(floorAgentStatus(p,"penny",now).state,"unknown");
});


test("business counts and distinct workstream context use validated scheduler evidence", () => {
  const source=feed();
  source.production.tasks[0].started_at=940;
  source.production.tasks[3].started_at=970;
  source.production.tasks.push(task("Blocked task","blocked","penny"));
  const p=projectCommandCenter(source,null,now), root=doc();
  renderCommandOverview(root,p);
  assert.equal(root.getElementById("business-blocked").textContent,"1");
  assert.equal(root.getElementById("business-approved").textContent,"0");
  for (const id of ["business-revenue","business-profit","business-published","business-attempts"])
    assert.equal(root.getElementById(id).textContent,"—");
  assert.equal(p.agentWork.penny.assignment,"Build product");
  assert.equal(p.agentWork.qc.assignment,"Other inspection");
  assert.equal(root.getElementById("penny-work-context").textContent,"penny-business · Build product · 1m 0s elapsed");
  assert.equal(root.getElementById("qc-work-context").textContent,"penny-business · Other inspection · 0m 30s elapsed");
});
test("stale scheduler clears business counts and both assignment contexts", () => {
  const root=doc();
  renderCommandOverview(root,projectCommandCenter(feed(),null,now));
  renderCommandOverview(root,projectCommandCenter(feed(q,"stale"),null,now));
  assert.equal(root.getElementById("business-blocked").textContent,"—");
  assert.equal(root.getElementById("business-approved").textContent,"—");
  assert.equal(root.getElementById("penny-work-context").textContent,"Scheduler unavailable");
  assert.equal(root.getElementById("qc-work-context").textContent,"Scheduler unavailable");
});

test("QC product assignment remains visible during diagnostic reporting",()=>{
  const root=doc();
  renderCommandOverview(root,projectCommandCenter(feed(),null,now));
  assert.equal(root.getElementById("qc-current").textContent,"Other inspection");
  assert.equal(root.getElementById("qc-exam-count").textContent,"16/24");
});
