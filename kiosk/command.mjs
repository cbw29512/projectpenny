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
  document.getElementById("work-queue").replaceChildren(...lines.map(line=>{
    const li=document.createElement("li");li.textContent=line;return li;
  }));
}
