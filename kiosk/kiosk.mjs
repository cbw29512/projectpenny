// Display only durable state; no AI requests, innerHTML, writes or fake progress.
const set = (id, value) => {
  // Do not replace identical text nodes on every state refresh.
  const node = document.getElementById(id);
  const text = value == null ? "" : String(value);
  if (node.textContent !== text) node.textContent = text;
};
const stamp = value => new Date(value * 1000).toLocaleString();
const currency = new Intl.NumberFormat("en-US", {style:"currency",currency:"USD"});
import { renderCommand, watchNext, activityRows } from "./command.mjs";
import { reaction, expressions } from "./emotion.mjs";
import { validSnapshot, feedState, nextFeedOffset, boardGroups, missionProgress, pollDelay, thinkStatus, thinkJournal, rankRows, candidateLabel, learningLabels } from "./state.mjs";
function showReaction(s) {
  const {emotion, comment} = reaction(s);
  const [brows, mouth] = expressions[emotion];
  document.getElementById("brows").setAttribute("d", brows);
  document.getElementById("mouth").setAttribute("d", mouth);
  document.getElementById("mouth").setAttribute("fill", emotion === "celebrating" ? "#974d4b" : "none");
  set("emotion", "Expression: " + emotion);
  set("think-status",thinkStatus(s));
  if(document.getElementById("aside").textContent!==comment) {
    set("aside", comment);
    document.getElementById("aside").scrollTop=0;
  }
}

let thinkSignature=undefined;
function updateThinkJournal(events) {
  const signature=JSON.stringify(events??null);
  if(signature===thinkSignature) return;
  thinkSignature=signature;
  const list=document.getElementById("think-journal");
  list.replaceChildren(...activityRows(events).map(row=>{
    const item=document.createElement("li");
    item.dataset.tone=row.tone;
    const icon=document.createElement("span");icon.className="event-icon";icon.textContent=row.icon;
    const label=document.createElement("span");label.textContent=row.label;
    const time=document.createElement("time");time.className="event-time";time.textContent=row.at===null?"":new Date(row.at*1000).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"});
    if(row.at!==null)time.title=stamp(row.at);
    item.append(icon,label,time);return item;
  }));
  list.scrollTop=0;
}
let feedSignature = null;
let lastAdvance = 0;
function updateFeed(recent) {
  const state = feedState(feedSignature,recent);
  const window = document.getElementById("feed-window");
  if (!state.changed) return;
  feedSignature = state.signature;
  const list = document.getElementById("history");
  list.replaceChildren(...state.rows.map(item => {
    const li = document.createElement("li");
    li.textContent = stamp(item.finished_at) + " · " + (item.title ?? item.kind) + " — " + item.status;
    return li;
  }));
  if (!state.rows.length) {
    const li = document.createElement("li");
    li.textContent = "No recorded business activity";
    list.append(li);
  }
  window.scrollTop = 0;
  lastAdvance = Date.now();
  set("feed-position", state.rows.length + " recent tasks");
}
function advanceFeed() {
  if (document.body.dataset.offline !== "false" || Date.now()-lastAdvance < 8000) return;
  const window = document.getElementById("feed-window");
  const next = nextFeedOffset(window.scrollTop,window.scrollHeight,window.clientHeight);
  window.scrollTo({top:next,behavior:next===0?"instant":"smooth"});
  lastAdvance = Date.now();
}
setInterval(advanceFeed,1000);
// Rotate long Think commentary independently of the task feed and board.
setInterval(()=>{
  if(document.body.dataset.offline!=="false") return;
  for(const panel of document.querySelectorAll(".watch-scroll,.bubble")) {
    if(panel.matches(":hover")||panel.contains(document.activeElement))continue;
    panel.scrollTo({top:nextFeedOffset(panel.scrollTop,panel.scrollHeight,panel.clientHeight),behavior:"auto"});
  }
},8000);

let boardSignature=null, boardIndex=0, boardGroupsNow=[];
function drawBoard() {
  const grid=document.getElementById("board-grid");
  grid.replaceChildren(...boardGroupsNow.map(group=>{
    const lane=document.createElement("div"); lane.className="board-lane"; lane.dataset.lane=group.key;
    const heading=document.createElement("small"); heading.textContent=group.label+" · "+group.rows.length;
    const title=document.createElement("p"), finance=document.createElement("small");
    const row=group.rows[boardIndex%Math.max(1,group.rows.length)];
    title.textContent=row?row.title+" · "+row.state:"No recorded ideas";
    finance.textContent=row?(row.direct_result_cents===null?"Result unverified":"Direct result "+currency.format(row.direct_result_cents/100)):"";
    lane.append(heading,title,finance); return lane;
  }));
}
function updateBoard(rows) {
  const signature=JSON.stringify(rows??null);
  if(signature===boardSignature){set("board-note",rows===undefined?"Board projection unavailable":"Latest "+rows.length+" ideas · targets are not sales");return;}
  boardSignature=signature; boardIndex=0; boardGroupsNow=boardGroups(rows??[]); drawBoard();
  set("board-note",rows===undefined?"Board projection unavailable":"Latest "+rows.length+" ideas · targets are not sales");
}
setInterval(()=>{if(document.body.dataset.offline==="false" && boardGroupsNow.some(g=>g.rows.length>1)){boardIndex++;drawBoard();}},8000);
let rankSignature=undefined;
function updateRank(rows) {
  const signature=JSON.stringify(rows??null);
  if(signature===rankSignature) return;
  rankSignature=signature;
  const list=document.getElementById("rank-list");
  const ordered=rankRows(rows);
  const lines=ordered.length?ordered.map((r,i)=>(i+1)+". +"+r.score+" · "+r.title+" · "+r.missed+" missed"): [rows===undefined?"Ranking unavailable":"No ranked businesses"];
  list.replaceChildren(...lines.map(line=>{
    const item=document.createElement("li");item.textContent=line;return item;
  }));
  list.scrollTop=0;
}
function render(s) {
  document.body.dataset.offline = "false";
  set("health", "LIVE · LOCAL");
  set("updated", stamp(s.sampled_at));
  showReaction(s);
  renderCommand(s);
  const next=watchNext(s);
  set("watch-next",next[0]);set("watch-next-note",next[1]);
  set("watch-local",s.enabled&&!s.paused?"Scheduler enabled":"Scheduler paused or disabled");
  set("watch-mac","Assignment telemetry unavailable");
  updateThinkJournal(s.think_events);
  const finance = s.finance;
  for (const [id,key] of [["receipts","net_receipts"],["expenses","expenses"],["cash","recorded_cash"],["support","community_support"]]) {
    set(id, finance ? currency.format(finance[key]/100) : "Unverified");
  }
  set("finance-status", finance ? "Recorded ledger totals · not reconciled cash or spending authority" : "No Penny financial entries available");
  const mission=missionProgress(finance);
  const bar=document.getElementById("mission-bar");
  if (mission) {
    bar.value=mission.bar;
    set("mission-progress",mission.percent.toLocaleString("en-US",{maximumFractionDigits:6})+"% · "+currency.format(mission.remaining/100)+" remaining");
    set("mission-result","Recorded commercial result: "+currency.format(mission.earned/100));
  } else {
    bar.removeAttribute("value");
    set("mission-progress","Unverified");
    set("mission-result","Recorded commercial result: unavailable");
  }
  const m = s.latest_measurement;
  set("measurement", m ? m.title + " · " + m.measured_count + " / " + m.target + " · " + m.metric + " · " + stamp(m.recorded_at) : "No measurement recorded");
  set("done", s.counts.succeeded ?? 0);
  set("queue", s.counts.queued ?? 0);
  set("failed", (s.counts.failed ?? 0) + " failed tasks");
  const learning=learningLabels(s.learning);
  set("learning-active",learning.active); set("learning-pending",learning.pending);
  set("learning-recall",learning.recall);
  let activity = "Idle — no eligible work running";
  let detail = "";
  let elapsed = "";
  if (s.active) {
    const expired = s.active.lease_until <= s.sampled_at;
    activity = expired ? "Interrupted — review required" : "Task in progress";
    detail = s.active.title ?? s.active.kind;
    elapsed = Math.max(0, s.sampled_at - s.active.started_at) + " seconds elapsed";
  } else if (s.visitor_busy) {
    activity = "Private visitor task in progress";
  } else if (s.uncertain) {
    activity = "Safety gate — inference state uncertain";
    detail = "Checking or awaiting recovery; no progress claimed.";
  } else if (s.paused || !s.enabled) {
    activity = "Paused — awaiting authorization";
  } else if (s.counts.queued) {
    activity = "Work queued";
  }
  set("activity", activity); set("detail", detail); set("elapsed", elapsed);
  set("plan", s.latest_plan ? "Last planner decision: " + s.latest_plan.outcome + " · " + stamp(s.latest_plan.recorded_at) : "No hourly decision recorded");
  const q = s.candidate_queue;
  set("board-candidates",candidateLabel(q));
  set("candidate-queue", q === undefined ? "Candidate queue unavailable" : q.pending_count ? q.pending_count + " awaiting review · " + q.latest_title : "No recent unresolved candidates");
  const latest = s.recent[0];
  set("title", latest ? latest.title ?? latest.kind : "No result available");
  set("speech", latest ? latest.prototype ?? latest.hypothesis ?? ("Task " + latest.status + " — no staged output") : "");
  updateFeed(s.recent);
  updateBoard(s.business_board);
  updateRank(s.business_rank);
}

async function poll() {
  let delay=pollDelay(null);
  try {
    const response = await fetch("/api/state", {cache:"no-store", signal:AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error("state unavailable");
    const state = await response.json();
    if (!validSnapshot(state, Math.floor(Date.now()/1000))) throw new Error("stale or invalid state");
    render(state);
    delay=pollDelay(state);
  } catch {
    document.body.dataset.offline = "true";
    set("health", "OFFLINE / STALE");
    set("activity", "Live state unavailable");
    set("detail", "Last successful snapshot remains below; do not treat it as current.");
    set("elapsed", "");
    showReaction(null);
    renderCommand(null);
    set("watch-next","Live evidence unavailable");set("watch-next-note","");
    set("watch-local","Stale");set("watch-mac","Unknown");
    set("done","—");set("queue","—");set("measurement","Measurement unavailable");
    thinkSignature=undefined;
    document.getElementById("think-journal").replaceChildren();
    set("board-note","STALE · last recorded board");
    set("board-candidates","STALE · pending drafts unavailable");
    rankSignature=undefined;
    document.getElementById("rank-list").textContent="Ranking stale";
    set("candidate-queue","STALE · candidate queue unavailable");
    set("learning-active","—"); set("learning-pending","STALE");
    set("learning-recall","Learning evidence stale"); set("failed","Failures stale");
    set("finance-status", "STALE · last recorded totals, not current");
    document.getElementById("mission-bar").removeAttribute("value");
    set("mission-progress","STALE · unavailable");
    set("mission-result","Recorded commercial result: stale");
  } finally {
    setTimeout(poll, delay);
  }
}
poll();
