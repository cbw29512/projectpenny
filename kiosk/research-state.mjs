// Read-only department projection. Never infer agent activity from GPU residency.
const record=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const label=(x,n)=>typeof x==="string"&&x.trim().length>0&&x.length<=n;
const states=new Set(["running","blocked","submitted","leads_only","awaiting_evidence","failed","idle"]);
export function projectResearch(feed,now,log=()=>{}){
  const unknown=detail=>({state:"unknown",label:"UNKNOWN",detail,assignment:null,model:null,calls:null,sources:null,proposals:null});
  try{
    if(!record(feed)||feed.schema!=="penny-research-status/v1"||
       !count(now)||!count(feed.sampled_at)||!count(feed.started_at)||
       feed.started_at>feed.sampled_at||feed.sampled_at>now+2||
       !label(feed.run_id,100)||!states.has(feed.state)||
       !label(feed.assignment,160)||!label(feed.model,100)||!label(feed.phase,160)||
       ![feed.tool_calls,feed.sources].every(x=>x===null||count(x))||
       !(feed.proposals===null||Array.isArray(feed.proposals)&&feed.proposals.length<=10))
      throw Error("Invalid research checkpoint");
    const ids=new Set();
    for(const p of feed.proposals??[]){
      if(!record(p)||!label(p.id,100)||ids.has(p.id)||!label(p.title,120)||
         !label(p.summary,220)||!(p.source_count===null||count(p.source_count))||
         !["unreviewed","leads_only"].includes(p.status))
        throw Error("Invalid proposal metadata");
      ids.add(p.id);
    }
    const age=now-feed.sampled_at,stale=feed.state==="running"&&age>30;
    return {state:stale?"unknown":feed.state==="running"?"working":["blocked","failed"].includes(feed.state)?"blocked":"idle",
      label:stale?"STALE":({running:"RESEARCHING",blocked:"BLOCKED",submitted:"AWAITING QC",leads_only:"LEADS ONLY",awaiting_evidence:"NEEDS REVIEW",failed:"FAILED",idle:"IDLE"})[feed.state],
      detail:(stale?"Last checkpoint · ":"")+feed.phase+" · "+Math.max(0,age)+"s ago",
      assignment:feed.assignment,model:feed.model,calls:feed.tool_calls,sources:feed.sources,
      proposals:feed.proposals,elapsed:feed.sampled_at-feed.started_at};
  }catch(error){log("Research checkpoint unavailable or rejected");return unknown("Research telemetry unavailable");}
}
// The board proves blocked tasks, but not that Chris must act. Only an explicit
// escalation record tied to an existing blocked task belongs in the red panel.
export function projectEscalations(feed,board,now,log=()=>{}){
  const unknown={available:false,items:[],detail:"Owner escalation feed not connected"};
  try{
    if(!record(feed)||feed.schema!=="penny-owner-escalations/v1"||!count(now)||
      !count(feed.sampled_at)||now-feed.sampled_at>45||feed.sampled_at>now+2||
      board?.connection!=="connected"||!Array.isArray(feed.items)||feed.items.length>50)return unknown;
    const blocked=new Map((board.lanes?.blocked??[]).map(t=>[JSON.stringify([t.board,t.id]),t]));
    const seen=new Set(),items=[];
    for(const x of feed.items){
      if(!record(x)||!label(x.board,160)||!label(x.task_id,160)||
        !label(x.reason,220)||!label(x.attempted,220)||!label(x.owner_action,220)||
        !label(x.evidence_ref,160)||!count(x.updated_at)||x.updated_at>feed.sampled_at||
        !["authority_required","recovery_exhausted","missing_owner_input"].includes(x.reason_type))
        throw Error("Invalid escalation");
      const key=JSON.stringify([x.board,x.task_id]),task=blocked.get(key);
      if(seen.has(key))throw Error("Duplicate escalation");
      seen.add(key);
      if(!task)continue; // Closed or changed tasks never remain red.
      items.push({title:task.title,agent:task.assignee,task_id:x.task_id,reason:x.reason,
        attempted:x.attempted,owner_action:x.owner_action,updated_at:x.updated_at});
    }
    return {available:true,items,detail:items.length?items.length+" unresolved owner actions":"No recorded owner actions"};
  }catch(error){log("Owner escalation checkpoint rejected");return unknown;}
}
