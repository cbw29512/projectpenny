import test from "node:test";
import assert from "node:assert/strict";
import {boardRows,cardEvidence} from "../kiosk/production-board.mjs";
const cases = [
["rotates all overflow cards",()=>{const v={lanes:{ready:[1,2,3,4,5]}};return [0,12,24].map(n=>boardRows(v,n).find(l=>l.key==="ready").rows).flat().join()==="1,2,3,4,5"}],
["empty lanes shown",()=>boardRows({lanes:{}},0).length===9],
["planned explicit",()=>cardEvidence({admitted:false},0)==="Planned · not admitted"],
["null artifacts unknown",()=>cardEvidence({admitted:true,assignee:"maker",status:"running",started_at:10,deadline_at:100,artifact_count:null,qc_verdict:null},20).includes("Artifacts unavailable")],
["zero not unknown",()=>cardEvidence({admitted:true,assignee:"maker",status:"blocked",artifact_count:0,qc_verdict:null},20).includes("0 detected artifacts")],
["deadline exceeded",()=>cardEvidence({admitted:true,assignee:"maker",status:"running",started_at:10,deadline_at:15,artifact_count:0,qc_verdict:null},20).includes("Deadline exceeded")],
["elapsed timer",()=>cardEvidence({admitted:true,assignee:"maker",status:"running",started_at:10,deadline_at:100,artifact_count:0,qc_verdict:null},75).includes("1m 5s elapsed")]
];
for(const [name,run] of cases)test(name,()=>assert.ok(run()));
