import {validQueuedWork} from './command.mjs';
// Reject stale or malformed runtime evidence before presenting it as live.
export function validSnapshot(s, now) {
  try {
    const integer = n => Number.isSafeInteger(n) && n >= 0;
    const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
    if (!record(s) || !integer(now) || !integer(s.sampled_at)
        || s.sampled_at > now + 2 || now - s.sampled_at > 10) return false;
    if (!["paused","enabled","uncertain","visitor_busy"].every(k => typeof s[k] === "boolean")) return false;
    if (!record(s.counts) || !Object.values(s.counts).every(integer)) return false;
    if (!Array.isArray(s.recent) || s.recent.length > 5
        || !s.recent.every(r => record(r) && integer(r.finished_at)
          && r.finished_at <= s.sampled_at && typeof r.status === "string")) return false;
    if (s.active !== null && (!record(s.active) || !integer(s.active.started_at)
        || !integer(s.active.lease_until) || s.active.started_at > s.sampled_at)) return false;
    if (s.latest_plan !== null && (!record(s.latest_plan)
        || !integer(s.latest_plan.recorded_at) || s.latest_plan.recorded_at > s.sampled_at
        || typeof s.latest_plan.outcome !== "string")) return false;
    const m = s.latest_measurement;
    if (m !== null && (!record(m) || !integer(m.recorded_at) || m.recorded_at > s.sampled_at
        || !integer(m.measured_count) || !integer(m.target) || m.target === 0)) return false;
    const money = s.finance;
    if (money !== undefined && money !== null && (!record(money)
        || money.status !== "recorded_unreconciled"
        || !["net_receipts","expenses","recorded_cash","community_support"].every(k => Number.isSafeInteger(money[k])))) return false;
    if (s.business_board !== undefined && !validBoard(s.business_board,s.sampled_at)) return false;
    const q = s.candidate_queue;
    if (q !== undefined && (!record(q) || !integer(q.pending_count)
        || (q.pending_count===0 ? q.latest_title!==null :
          typeof q.latest_title!=="string" || q.latest_title.length>120 || !q.latest_title.length))) return false;
    if (s.think_events !== undefined && !validThinkEvents(s.think_events,s.sampled_at)) return false;
    if (s.business_rank !== undefined && !validBusinessRank(s.business_rank,s.sampled_at)) return false;
    if (s.queued_work !== undefined && !validQueuedWork(s.queued_work,s.sampled_at)) return false;
    if (s.learning !== undefined && !validLearning(s.learning,s.sampled_at)) return false;
    return true;
  } catch {
    return false;
  }
}

// Stable ordering and rotation state are independent of the polling cadence.
export function feedState(previous, recent) {
  const rows = [...recent].sort((a,b)=>b.finished_at-a.finished_at ||
    String(a.task_id ?? "").localeCompare(String(b.task_id ?? "")));
  const signature = JSON.stringify(rows.map(r=>[r.task_id,r.finished_at,r.status,r.title,r.kind]));
  return {rows, signature, changed: previous !== signature};
}
export function nextFeedOffset(offset, height, viewport) {
  const max = Math.max(0,height-viewport);
  return max === 0 || offset >= max ? 0 : Math.min(max, offset+Math.max(1,Math.floor(viewport*0.75)));
}

export const boardLanes = [["new","NEW IDEAS"],["working","WORKING"],["target_missed","TARGET MISSED"],["target_met","TARGET MET"],["closed_unmeasured","CLOSED / UNMEASURED"]];
export function validBoard(rows, now) {
  return Array.isArray(rows) && rows.length<=32 && rows.every(r=>r && typeof r.opportunity_id==="string" && typeof r.title==="string" && r.title.length<=120 && boardLanes.some(([k])=>k===r.lane) && typeof r.state==="string" && Number.isSafeInteger(r.updated_at) && r.updated_at>=0 && r.updated_at<=now && ((r.finance_status==="unavailable" && r.direct_result_cents===null)||(r.finance_status==="attributed_unreconciled" && Number.isSafeInteger(r.direct_result_cents))));
}
export function boardGroups(rows) {
  return boardLanes.map(([key,label])=>({key,label,rows:rows.filter(r=>r.lane===key).sort((a,b)=>b.updated_at-a.updated_at||a.opportunity_id.localeCompare(b.opportunity_id))}));
}

// Mission basis: cumulative net commercial receipts less recorded costs/fees.
// Support and founder funding are not earnings. This is not reconciled profit.
export function missionProgress(finance) {
  const goal=100000000;
  if (!finance || finance.status!=="recorded_unreconciled" ||
      !Number.isSafeInteger(finance.net_receipts) || !Number.isSafeInteger(finance.expenses)) return null;
  const earned=finance.net_receipts-finance.expenses;
  const remaining=Math.max(0,goal-earned);
  if (!Number.isSafeInteger(earned) || !Number.isSafeInteger(remaining)) return null;
  return {goal,earned,remaining,percent:earned/goal*100,bar:Math.max(0,Math.min(100,earned/goal*100))};
}

// Poll more frequently during observed work; never overlap requests.
export function pollDelay(s) {
  if (!s) return 5000;
  // An actual running task still deserves one-second updates, even if
  // admissions have just been paused. A blocked queue cannot make progress.
  if (s.active || s.visitor_busy) return 1000;
  if (s.paused || !s.enabled || s.uncertain) return 5000;
  return s.counts?.queued > 0 ? 1000 : 5000;
}
export function thinkStatus(s) {
  if (!s) return "Live evidence unavailable";
  if (s.uncertain) return "Recovery required";
  if (s.active && s.active.lease_until <= s.sampled_at) return "Interrupted · review required";
  if (s.active || s.visitor_busy) return "Active task · awaiting recorded output";
  if (s.paused || !s.enabled) return "Paused";
  if (s.counts?.queued > 0) return "Queued work";
  if (s.candidate_queue?.pending_count > 0) return "Candidate review required";
  return "Idle · awaiting eligible work";
}

export function validThinkEvents(events,now) {
  const kinds=["planner","candidate_review","experiment","business_task"];
  return Array.isArray(events) && events.length<=24 && new Set(events.map(e=>e?.event_id)).size===events.length && events.every(e=>e && typeof e.event_id==="string" && e.event_id.length<=80 && Number.isSafeInteger(e.at) && e.at>=0 && e.at<=now && kinds.includes(e.kind) && typeof e.status==="string" && e.status.length<=80 && (e.title===null || typeof e.title==="string" && e.title.length<=120));
}
export function thinkJournal(events) {
  if (events===undefined) return ["Decision history unavailable"];
  if (!events.length) return ["No recorded decisions yet"];
  return [...events].sort((a,b)=>b.at-a.at||a.event_id.localeCompare(b.event_id)).map(e=>
    new Date(e.at*1000).toLocaleString()+" · "+e.kind.replaceAll("_"," ")+" · "+e.status.replaceAll("_"," ")+(e.title?" · "+e.title:""));
}

export function validBusinessRank(rows,now) {
  const count=n=>Number.isSafeInteger(n)&&n>=0;
  return Array.isArray(rows)&&rows.length<=32&&new Set(rows.map(r=>r?.root_id)).size===rows.length&&rows.every(r=>r&&typeof r.root_id==="string"&&typeof r.title==="string"&&r.title.length<=120&&count(r.score)&&count(r.missed)&&count(r.trials)&&r.trials>=1&&r.score+r.missed<=r.trials&&count(r.created_at)&&r.created_at<=now&&(r.score===0?r.last_success===null:count(r.last_success)&&r.last_success>=r.created_at&&r.last_success<=now));
}
export function rankRows(rows) {
  return [...(rows??[])].sort((a,b)=>b.score-a.score||(b.last_success??-1)-(a.last_success??-1)||b.created_at-a.created_at||a.root_id.localeCompare(b.root_id));
}

// Draft candidates are separate from approved experiment cards.
export function candidateLabel(q) {
  if(q===undefined) return "Pending draft count unavailable";
  return q.pending_count===0 ? "Pending drafts: 0" :
    "Pending drafts: "+q.pending_count+" · Latest: "+q.latest_title;
}

export function validLearning(value,now) {
  const count=n=>Number.isSafeInteger(n)&&n>=0;
  return value && Object.keys(value).length===5 &&
    ["active","pending","recall_events","recalled_records"].every(k=>count(value[k])) &&
    (value.recall_events===0 ? value.last_recall_at===null && value.recalled_records===0 :
      count(value.last_recall_at) && value.last_recall_at<=now);
}
export function learningLabels(value) {
  if(value===undefined) return {active:"—",pending:"Review unavailable",recall:"Learning evidence unavailable"};
  return {active:String(value.active),pending:value.pending+" awaiting review",
    recall:"Memory recall: "+value.recall_events+" attempts · "+value.recalled_records+
      " records selected"+(value.last_recall_at===null?" · no recall recorded":
      " · last "+new Date(value.last_recall_at*1000).toLocaleString())};
}
