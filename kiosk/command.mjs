// Derive display state from durable evidence, never from a model's claim.
export function commandState(s) {
  if (!s) return ["Unavailable","No fresh runtime evidence."];
  if (s.active && s.active.lease_until<=s.sampled_at)
    return ["Interrupted","Task lease expired; operator review required."];
  if (s.active) {
    const labels={"business draft":"Brainstorming","memory review":"Reviewing","workshop":"Working","memory-informed task":"Thinking"};
    return [labels[s.active.kind]??"Working","Internal task claimed; result not yet recorded."];
  }
  if (s.visitor_busy) return ["Replying","Private visitor response task in progress; text withheld."];
  if (s.uncertain) return ["Recovery required","Inference state uncertain; no new work claimed."];
  if (s.paused || !s.enabled) return ["Paused","Awaiting authorized restart."];
  if (s.counts?.queued) return ["Queued","Waiting for scheduler dispatch."];
  if (s.candidate_queue?.pending_count || s.learning?.pending)
    return ["Awaiting review","A recorded candidate requires review."];
  return ["Idle","No active or queued internal work recorded."];
}
export function validQueuedWork(rows,now) {
  const kinds=["workshop","business draft","memory review","memory-informed task","internal task"];
  const integer=n=>Number.isSafeInteger(n)&&n>=0;
  return Array.isArray(rows)&&rows.length<=8&&new Set(rows.map(r=>r?.task_id)).size===rows.length&&
    rows.every(r=>r&&Object.keys(r).length===5&&typeof r.task_id==="string"&&r.task_id.length===36&&
    kinds.includes(r.kind)&&(r.title===null||typeof r.title==="string"&&r.title.length<=120)&&
    integer(r.submitted_at)&&r.submitted_at<=now&&integer(r.deadline)&&r.deadline>r.submitted_at);
}
export function queueLines(rows,now) {
  if(rows===undefined) return ["Queue evidence unavailable"];
  if(!rows.length) return ["No internal tasks queued"];
  return rows.map(r=>(r.title??r.kind)+(r.deadline<=now?" · expired / pending cleanup":""));
}
let signature=null;
export function renderCommand(s) {
  const [label,reason]=commandState(s);
  document.getElementById("command-status").textContent=label;
  document.getElementById("command-reason").textContent=reason;
  // No routing telemetry exists yet. Never infer assignment from endpoint health.
  document.getElementById("assigned-model").textContent=s?"Not recorded":"Unavailable";
  const lines=queueLines(s?.queued_work,s?.sampled_at);
  const next=JSON.stringify(lines);
  if(next===signature)return;
  signature=next;
  const list=document.getElementById("work-queue");
  list.replaceChildren(...lines.map((line,index)=>{
    const li=document.createElement("li");
    const icon=document.createElement("span");icon.className="event-icon";
    icon.textContent=s?.queued_work?.length?String(index+1)+".":"–";
    const label=document.createElement("span");label.textContent=line;
    li.append(icon,label);return li;
  }));
  list.scrollTop=0;
}

// Show a recommendation derived from current evidence, never an invented queue item.
export function watchNext(s) {
  if(!s)return ["Live evidence unavailable",""];
  if(s.active&&s.active.lease_until<=s.sampled_at)return ["Review expired task lease","Operator recovery required"];
  if(s.active||s.visitor_busy)return ["Finish the current task","Await recorded outcome"];
  if(s.uncertain)return ["Verify inference recovery","Do not retry an uncertain request"];
  if(s.paused||!s.enabled)return ["Await authorized restart",""];
  if(s.counts?.queued)return ["Dispatch queued work","Scheduler selects the next claim"];
  const overdue=[...(s.business_board??[])].filter(r=>r.state==="overdue")
    .sort((a,b)=>a.updated_at-b.updated_at||a.opportunity_id.localeCompare(b.opportunity_id))[0];
  if(overdue)return ["Review "+overdue.title,"Deadline passed without a recorded measurement"];
  if(s.candidate_queue?.pending_count)return ["Review "+s.candidate_queue.latest_title,"Business draft awaiting review"];
  if(s.learning?.pending)return ["Review pending memory candidates","Independent approval required"];
  return ["Await eligible authorized work","No recorded next task"];
}

export function activityRows(events) {
  if(!events?.length)return [{icon:"–",tone:"neutral",at:null,label:events===undefined?"Activity unavailable":"No recorded decisions yet"}];
  return [...events].sort((a,b)=>b.at-a.at||a.event_id.localeCompare(b.event_id)).map(e=>{
    const win=["succeeded","sticker_review_passed"].includes(e.status);
    const loss=["failed","sticker_review_failed","rejected"].includes(e.status);
    return {icon:win?"✓":loss?"×":"◇",tone:win?"win":loss?"loss":"new",at:e.at,
      label:(e.title?e.title+" · ":"")+e.status.replaceAll("_"," ")+" · "+e.kind.replaceAll("_"," ")};
  });
}
