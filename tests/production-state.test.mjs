import test from "node:test";
import assert from "node:assert/strict";
import { projectProduction } from "../kiosk/production-state.mjs";
function cases(project, assert) {
  const now=1000, revision="a".repeat(40);
  const task={board:"fixture",id:"t_1",title:"Example",assignee:"maker",status:"running",
    started_at:990,deadline_at:1200,artifact_count:0,revision,qc:null};
  const pass={reviewer:"qc",revision,verdict:"pass",reviewed_at:999,evidence_ref:"fixture-report"};
  const sample=(tasks=[task],backlog=[])=>({schema_version:1,sampled_at:now,tasks,backlog});
  const view=(change={})=>project(sample([{...task,...change}]),now);
  return [
    ["running and zero artifacts",()=>assert(view().lanes.running[0].artifact_count===0)],
    ["missing artifact evidence",()=>assert(view({artifact_count:null}).lanes.running[0].artifact_count===null)],
    ["ready",()=>assert(view({status:"ready"}).lanes.ready.length===1)],
    ["todo",()=>assert(view({status:"todo"}).lanes.backlog.length===1)],
    ["blocked",()=>assert(view({status:"blocked"}).lanes.blocked.length===1)],
    ["review not completed",()=>assert(view({status:"review",qc:pass}).lanes.review.length===1)],
    ["done with matching independent pass",()=>assert(view({status:"done",qc:pass}).verifiedCount===1)],
    ["done without QC",()=>assert(view({status:"done"}).lanes.unverified.length===1)],
    ["stale revision",()=>assert(view({status:"done",qc:{...pass,revision:"b".repeat(40)}}).verifiedCount===0)],
    ["self review",()=>assert(view({status:"done",qc:{...pass,reviewer:" MAKER "}}).verifiedCount===0)],
    ["failed review",()=>assert(view({status:"review",qc:{...pass,verdict:"fail"}}).lanes.rework.length===1)],
    ["blocked QC",()=>assert(view({status:"review",qc:{...pass,verdict:"blocked"}}).lanes.blocked.length===1)],
    ["unknown status",()=>assert(view({status:"new-status"}).lanes.unknown.length===1)],
    ["stale snapshot",()=>assert(project(sample(),now+46).connection==="stale")],
    ["future snapshot",()=>assert(project(sample(),now-3).connection==="stale")],
    ["duplicate task",()=>assert(project(sample([task,task]),now).connection==="unavailable")],
    ["invalid task",()=>assert(view({artifact_count:-1}).connection==="unavailable")],
    ["planned separate",()=>{const p=project(sample([], [{id:"P02",title:"Next"}]),now);assert(p.admittedCount===0&&p.plannedCount===1&&!p.lanes.backlog[0].admitted)}],
    ["missing QC fields",()=>assert(view({qc:{verdict:"pass"}}).connection==="unavailable")],
    ["empty board",()=>assert(project(sample([]),now).admittedCount===0)],
    ["duplicate backlog",()=>assert(project(sample([], [{id:"P02",title:"Next"},{id:"P02",title:"Next"}]),now).connection==="unavailable")],
    ["malformed deadline",()=>assert(view({deadline_at:980}).connection==="unavailable")]
  ];
}
for (const [name, run] of cases(projectProduction, assert.ok)) test(name, run);
