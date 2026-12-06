import test from "node:test";
import assert from "node:assert/strict";
import {projectResearch,projectEscalations} from "../kiosk/research-state.mjs";
import {renderResearch} from "../kiosk/research-view.mjs";

const now=1000;
const research={schema:"penny-research-status/v1",run_id:"r001",state:"running",
  sampled_at:now,started_at:900,assignment:"Business opportunity discovery",
  model:"penny-research:9b-64k",phase:"Retrieving public sources",tool_calls:3,sources:2,
  proposals:[{id:"lead-1",title:"Example only",summary:"Synthetic fixture",source_count:2,status:"unreviewed"}]};
const board={connection:"connected",lanes:{blocked:[{board:"penny-business",id:"t1",title:"Product",assignee:"penny"}]}};
const item={board:"penny-business",task_id:"t1",reason:"Missing owner input",
  attempted:"Checked available records",owner_action:"Provide approved reference",
  evidence_ref:"review-1",updated_at:999,reason_type:"missing_owner_input"};
const escalations={schema:"penny-owner-escalations/v1",sampled_at:now,items:[item]};
test("real checkpoint reports actual research stage and counters",()=>{
  const r=projectResearch(research,now);
  assert.equal(r.label,"RESEARCHING");assert.equal(r.calls,3);assert.equal(r.sources,2);
  assert.equal(r.elapsed,100);assert.equal(r.proposals[0].status,"unreviewed");
});
test("stale or absent research cannot look active",()=>{
  assert.equal(projectResearch(research,now+31).label,"STALE");
  assert.equal(projectResearch(null,now).calls,null);
  assert.equal(projectResearch({schema:"penny-brain-health/v1",local:{status:"ready"}},now).label,"UNKNOWN");
});
test("terminal blocked outcome is not successful even if process exited zero",()=>{
  assert.equal(projectResearch({...research,state:"blocked",proposals:[]},now+100).label,"BLOCKED");
});
test("malformed or self-approved proposals rejected",()=>{
  for(const p of [{...research.proposals[0],status:"approved"},{...research.proposals[0],source_count:-1}]){
    assert.equal(projectResearch({...research,proposals:[p]},now).label,"UNKNOWN");
  }
  assert.equal(projectResearch({...research,proposals:[research.proposals[0],research.proposals[0]]},now).label,"UNKNOWN");
});
test("only explicit owner actions on blocked authoritative tasks appear",()=>{
  assert.equal(projectEscalations(null,board,now).available,false);
  assert.equal(projectEscalations(escalations,board,now).items[0].owner_action,item.owner_action);
  assert.equal(projectEscalations(escalations,{...board,lanes:{blocked:[]}},now).items.length,0);
  assert.equal(projectEscalations(escalations,board,now+46).available,false);
  assert.equal(projectEscalations({...escalations,items:[{...item,attempted:""}]},board,now).available,false);
});
test("red panel clears on missing feed, displays literal untrusted content",()=>{
  const nodes=new Map();
  const make=()=>({dataset:{},textContent:"",children:[],append(x){this.children.push(x);},replaceChildren(...x){this.children=x;}});
  const doc={createElement:make,getElementById(id){if(!nodes.has(id))nodes.set(id,make());return nodes.get(id);}};
  renderResearch(doc,{research:{...research,proposals:[{...research.proposals[0],title:"<img src=x>"}]}},{owner_escalations:escalations},board,now);
  assert.equal(nodes.get("owner-attention-panel").dataset.state,"urgent");
  assert.equal(nodes.get("research-suggestions").children[0].children[0].textContent,"<img src=x>");
  renderResearch(doc,null,null,null,now);
  assert.equal(nodes.get("owner-attention-panel").dataset.state,"unknown");
  assert.equal(nodes.get("research-status").textContent,"UNKNOWN");
});
