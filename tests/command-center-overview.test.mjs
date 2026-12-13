import test from "node:test";
import assert from "node:assert/strict";
import { projectCommandCenter } from "../kiosk/command-center-state.mjs";
import { renderCommandOverview, productionFloorRows, floorAgentStatus, currentQcOutcomes, footerStatuses } from "../kiosk/command-center-view.mjs";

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

test("Research down and generic blocked cards never imply verified owner escalation", () => {
  const source = feed(null), root = doc();
  source.agent_gateways = {research:{state:"down",checked_at:now}};
  source.production.tasks.push(task("Internal defect","blocked","penny"));
  renderCommandOverview(root,projectCommandCenter(source,null,now));
  assert.equal(root.getElementById("research-ai-indicator").dataset.state,"down");
  assert.equal(root.getElementById("research-status").textContent,"DOWN");
  assert.equal(root.getElementById("company-owner-card").dataset.state,"unknown");
  assert.equal(root.getElementById("company-owner").textContent,"Owner dependencies unavailable");
  renderCommandOverview(root,projectCommandCenter(null,null,now));
  assert.equal(root.getElementById("research-ai-indicator").dataset.state,"unknown");
  assert.equal(root.getElementById("research-assigned").textContent,"—");
});

test("NucBox endpoint health is visible without claiming Research is working", () => {
  const source=feed(null), root=doc();
  const brains={schema:"penny-brain-health/v1",sampled_at:now,
    local:{model:"qwen3:14b",status:"busy",checked_at:now}};
  renderCommandOverview(root,projectCommandCenter(source,brains,now));
  assert.match(root.getElementById("research-brain").textContent,/qwen3:14b.*busy/);
  assert.equal(root.getElementById("research-status").textContent,"UNKNOWN");
  assert.equal(root.getElementById("research-ai-indicator").dataset.state,"unknown");
  renderCommandOverview(root,projectCommandCenter(source,brains,now+31));
  assert.match(root.getElementById("research-brain").textContent,/unavailable/);
});


test("product verdicts are current revision evidence, not inferred from queue status", () => {
  const source=feed(null), root=doc(), rev="a".repeat(64);
  const reviewed=(id,status,verdict,revision=rev,reviewer="qc")=>({...task(id,status,"penny"),revision:rev,
    qc:{reviewer,revision,verdict,reviewed_at:now-1,evidence_ref:"receipt-"+id}});
  source.production.tasks=[reviewed("Good","done","pass"),reviewed("Bad","review","fail"),
    reviewed("Missing","review","blocked"),reviewed("Old","done","pass","b".repeat(64)),
    reviewed("Self","done","pass",rev,"penny"),task("Unknown failure","changes_requested","penny")];
  let p=projectCommandCenter(source,null,now);
  assert.deepEqual(currentQcOutcomes(p.overview.board),{pass:1,fail:1,blocked:1,reviewed:3,admitted:6});
  renderCommandOverview(root,p);
  assert.equal(root.getElementById("qc-product-pass").textContent,"1");
  assert.equal(root.getElementById("qc-product-fail").textContent,"1");
  assert.equal(root.getElementById("qc-product-coverage").textContent,"Current revisions · 3/6 tasks with verdicts");
  assert.equal(productionFloorRows(p.overview.board,now,5).find(x=>x.key==="approved").count,1);
  source.production.tasks=[task("No receipt","done","penny")];
  renderCommandOverview(root,projectCommandCenter(source,null,now));
  assert.equal(root.getElementById("qc-product-pass").textContent,"—");
  renderCommandOverview(root,projectCommandCenter(null,null,now));
  assert.equal(root.getElementById("qc-product-coverage").textContent,"Product review evidence unavailable");
});


test("footer shows measured running, idle, down and unknown separately", () => {
  const source=feed();
  source.agent_gateways={penny:{state:"online",checked_at:now},qc:{state:"online",checked_at:now},research:{state:"down",checked_at:now}};
  source.events=[{timestamp:now,status:"model_processing"}];
  let statuses=footerStatuses(projectCommandCenter(source,null,now),now);
  assert.equal(statuses.penny.state,"running");
  assert.equal(statuses.qc.state,"running");
  assert.equal(statuses.research.state,"down");
  assert.equal(statuses.hermes.label,"CONNECTED");
  source.production.tasks=[];
  source.events=[{timestamp:now,status:"session_ended"}];
  source.qc_exam=null;
  statuses=footerStatuses(projectCommandCenter(source,null,now),now);
  assert.equal(statuses.penny.state,"idle");
  assert.equal(statuses.qc.state,"unknown");
  source.agent_gateways.penny.checked_at=now-50;
  assert.equal(footerStatuses(projectCommandCenter(source,null,now),now).penny.state,"unknown");
  statuses=footerStatuses(projectCommandCenter(null,null,now),now);
  assert.ok(Object.values(statuses).every(x=>x.state==="unknown"));
});


test("native usage is role-scoped and historical QC report is separate from live activity", () => {
  const source=feed(null), root=doc();
  const usage={schema:"penny-agent-usage/v1",role:"penny",source:"hermes-session-route",model:"penny:latest",
    sampled_at:now,observed_at:now-100,input_tokens:123,output_tokens:45,api_calls:2};
  source.agent_usage={penny:usage,qc:usage};
  const report={schema:"penny-qc-qualification/v1",report_sha256:"622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4",
    model:"gpt-oss:20b",case_count:100,correct:100,valid:100,grounded:100,critical_accepts:0,
    input_tokens:100000,output_tokens:20000,case_seconds:600.5,production_authorized:false};
  const brains={schema:"penny-brain-health/v1",sampled_at:now,local:{model:"gpt-oss:20b",status:"ready",checked_at:now},
    qc_qualification:report};
  const p=projectCommandCenter(source,brains,now);
  renderCommandOverview(root,p);
  assert.match(root.getElementById("penny-tokens").textContent,/In 123 \/ Out 45/);
  assert.match(root.getElementById("qc-tokens").textContent,/not connected/);
  assert.match(root.getElementById("qc-qualified-report").textContent,/100\/100 PASS.*historical/);
  assert.equal(p.overview.exam,null);
  assert.equal(floorAgentStatus(p,"qc",now).state,"unknown");
  renderCommandOverview(root,projectCommandCenter(source,brains,now+46));
  assert.match(root.getElementById("penny-tokens").textContent,/not connected/);
  assert.match(root.getElementById("qc-qualified-report").textContent,/not connected/);
});


test("one native task traverses queue, production, QC, fail, correction and pass", () => {
  const revisionA = "a".repeat(64), revisionB = "b".repeat(64);
  const base = task("t_pilot", "ready", "penny");
  const receipt = (verdict, revision) => ({
    reviewer:"qc",revision,verdict,reviewed_at:now-1,evidence_ref:"receipt-"+revision
  });
  const stages = [
    [{...base}, "queued"],
    [{...base,status:"running",started_at:now-10}, "building"],
    [{...base,status:"review",revision:revisionA}, "review"],
    [{...base,revision:revisionA,qc:receipt("fail",revisionA)}, "rework"],
    [{...base,status:"running",revision:revisionA,qc:receipt("fail",revisionA)}, "building"],
    [{...base,status:"review",revision:revisionB,qc:receipt("fail",revisionA)}, "review"],
    [{...base,status:"done",revision:revisionB,qc:receipt("pass",revisionB)}, "approved"]
  ];
  for (const [row, expectedLane] of stages) {
    const source = feed(null);
    source.production.tasks = [row];
    const board = projectCommandCenter(source,null,now).overview.board;
    const lanes = productionFloorRows(board,now,5);
    assert.equal(lanes.reduce((n,lane)=>n+lane.count,0),1);
    const actual = lanes.find(lane=>lane.count===1);
    assert.equal(actual.key,expectedLane);
    assert.equal(actual.rows[0].id,base.id);
    assert.equal(actual.rows[0].board,base.board);
  }
});

test("missing or stale receipt never becomes a verified fail or pass", () => {
  const source = feed(null), revision = "c".repeat(64);
  source.production.tasks = [
    {...task("ready without verdict","ready","penny"),revision,
      qc:{reviewer:"qc",revision:"d".repeat(64),verdict:"fail",reviewed_at:now-1,evidence_ref:"old"}},
    task("done without receipt","done","penny"),
    task("held","blocked","penny")
  ];
  const lanes = productionFloorRows(projectCommandCenter(source,null,now).overview.board,now,5);
  assert.equal(lanes.find(l=>l.key==="queued").count,1);
  assert.equal(lanes.find(l=>l.key==="rework").count,0);
  assert.equal(lanes.find(l=>l.key==="approved").count,0);
  assert.equal(lanes.find(l=>l.key==="attention").count,2);
});
