// Fixed-size 3x3 renderer. Overflow rotates within each tile; no page scrolling.
const PAGE_SIZE = 3;
const ROTATE_SECONDS = 8;

export function commandCenterRows(projection, now, pageSize = PAGE_SIZE) {
  return projection.tiles.map(tile => {
    const items = Array.isArray(tile.items) ? tile.items : [];
    const pages = Math.max(1, Math.ceil(items.length / pageSize));
    const page = Math.floor(now / ROTATE_SECONDS) % pages;
    return { ...tile, page: page + 1, pages, visible: items.slice(page * pageSize, (page + 1) * pageSize) };
  });
}

// The floor shows actual scheduler cards; no synthetic project or page state.
export function productionFloorRows(board, now, capacity=3) {
  const lanes=board?.lanes ?? {};
  const definitions=[
    ["queued","QUEUE",["ready","backlog"]],
    ["building","IN PROGRESS",["running"]],
    ["review","QC REVIEW",["review"]],
    ["rework","FAIL / REWORK",["rework"]],
    ["approved","PASS",["done"]],
    ["attention","BLOCKED / ATTENTION",["blocked","unverified","unknown"]]
  ];
  return definitions.map(([key,label,keys])=>{
    const all=keys.flatMap(k=>(lanes[k]??[]).map(row=>({...row,lane:k}))).filter(row=>
      key!=="building" || String(row.assignee).toLowerCase()!=="qc");
    if(key==="review") all.unshift(...(lanes.running??[]).filter(row=>String(row.assignee).toLowerCase()==="qc").map(row=>({...row,lane:"inspecting"})));
    const pages=Math.max(1,Math.ceil(all.length/capacity)), page=Math.floor(now/8)%pages;
    return {key,label,count:all.length,page:page+1,pages,rows:all.slice(page*capacity,(page+1)*capacity)};
  });
}
export function floorAgentStatus(projection, agent, now) {
  const o=projection.overview, gateway=o?.gatewayStates?.[agent];
  const status=(state,label,detail)=>({state,label,detail});
  if(["parked","down"].includes(gateway)) return status("down","DOWN","Gateway "+gateway);
  if(gateway!=="online") return status("unknown","UNKNOWN","Gateway status unavailable");
  if(agent==="qc" && o.exam?.state==="running" && !o.exam.stale)
    return status("inspecting","INSPECTING","Qualification · "+o.exam.current);
  if(agent==="penny"){
    const event=o.latestEvent, age=event ? now-event.timestamp : Infinity;
    if(age>=-2 && age<=30 && event.status==="model_processing")
      return status("thinking","THINKING","Recent model-processing event");
    if(age>=-2 && age<=30 && event.status==="tool_executing")
      return status("working","WORKING","Recent tool-execution event");
    if(o.queue?.running) return status("unknown","ASSIGNED","Running task · activity not verified");
    if(o.queue?.blocked && !o.queue.ready && !o.queue.rework)
      return status("blocked","BLOCKED","Blocked assignments · no ready work");
    if(age>=-2 && age<=30 && ["session_ended","completed"].includes(event.status) && o.queue)
      return status("idle","IDLE","Session ended · no running assignment");
  }else if(o.qcAssignment) return status("unknown","ASSIGNED","QC task assigned · activity not verified");
  return status("unknown","ONLINE","Gateway online · activity not verified");
}
// Reuse the same validated agent states; connection health is not agent activity.
export function footerStatuses(projection, now) {
  const agent = role => {
    const current = floorAgentStatus(projection, role, now);
    const state = ["thinking","working","inspecting"].includes(current.state) ? "running" : current.state;
    return {state, label:state === "running" ? "RUNNING" : current.label};
  };
  const research = projection.company?.status;
  const feed = value => value === "connected" ? {state:"running",label:"CONNECTED"} :
    value === "stale" ? {state:"unknown",label:"STALE"} : {state:"unknown",label:"UNAVAILABLE"};
  return {penny:agent("penny"),qc:agent("qc"),
    research:research === "DOWN" ? {state:"down",label:"DOWN"} :
      {state:"unknown",label:["ASSIGNED","ONLINE"].includes(research) ? research : "UNKNOWN"},
    hermes:feed(projection.sources?.hermes),production:feed(projection.sources?.production)};
}

export function renderStatusFooter(doc, projection, now) {
  for (const [key, status] of Object.entries(footerStatuses(projection, now))) {
    const node = doc.getElementById("footer-"+key);
    if (!node) continue;
    node.dataset.state = status.state;
    const label = node.querySelector("strong");
    if (label) label.textContent = status.label;
  }
}

export function renderCommandCenter(root, projection, now) {
  const doc=root.ownerDocument;
  const element=(tag,css,value)=>{const node=doc.createElement(tag);node.className=css;if(value!==undefined)node.textContent=String(value);return node;};
  try{
    const board=projection.overview?.board, live=board?.connection==="connected";
    const grid=element("div","floor-grid");
    const height=root.clientHeight / ((doc.defaultView?.innerWidth??1200)<=1000 ? 2 : 1);
    const capacity=Math.max(1,Math.min(5,Math.floor((height-55)/80)));
    for(const lane of productionFloorRows(board,now,capacity)){
      const section=element("section","floor-lane");section.dataset.lane=lane.key;
      const heading=element("header","floor-heading");
      heading.append(element("h2","floor-title",lane.label),element("strong","floor-count",live?lane.count:"—"));section.append(heading);
      const list=element("div","floor-items");
      if(!live)list.append(element("p","command-empty","Live queue unavailable"));
      else if(!lane.rows.length)list.append(element("p","command-empty",lane.key==="approved"?"No verified approvals":"No entries"));
      else for(const row of lane.rows){
        const item=element("article","floor-item");
        // Identity is stable across native state changes, not a new task.
        item.dataset.taskKey=JSON.stringify([row.board??null,row.id]);
        item.append(element("strong","floor-item-title",row.title));
        const detail=row.lane==="unverified"?"Done · QC evidence unavailable":row.lane==="rework"?(row.qc_verdict==="fail"?"QC FAIL · rework required":"Rework · verdict unavailable"):row.lane==="blocked"?(row.qc_verdict==="blocked"?"QC BLOCKED":"Block reason not exported"):row.lane==="inspecting"?"QC assigned · activity unknown":row.lane==="done"?"QC PASS · verified completion":(row.assignee??"Unassigned")+" · "+(row.status??"planned");
        item.append(element("small","floor-detail",detail));
        const facts=[row.admitted ? row.board+" / "+row.id : "Planned · not admitted"];
        if (["building","review"].includes(lane.key) && row.status==="running" &&
            Number.isSafeInteger(row.started_at) && row.started_at<=now) {
          facts.push("Running "+Math.floor((now-row.started_at)/60)+"m");
        }
        if (Number.isSafeInteger(row.artifact_count)) facts.push(row.artifact_count+" artifacts");
        item.append(element("small","floor-detail",facts.join(" · ")));
        list.append(item);
      }
      section.append(list,element("small","command-tile-footer",live&&lane.pages>1?"Page "+lane.page+"/"+lane.pages:""));grid.append(section);
    }
    root.replaceChildren(grid);root.dataset.connection=projection.sources.production;
  }catch(error){root.replaceChildren(element("p","command-empty","Production floor unavailable"));root.dataset.connection="unavailable";console.warn("Production floor render failed",error.name);}
}

// Count only authenticated, revision-matched verdicts from the validated board.
 // This is a current snapshot, not lifetime review-attempt history.
export function currentQcOutcomes(board) {
  if (board?.connection !== "connected") return null;
  const result = {pass:0, fail:0, blocked:0, reviewed:0, admitted:0};
  for (const rows of Object.values(board.lanes ?? {})) for (const row of rows) {
    if (!row.admitted) continue;
    result.admitted++;
    if (["pass","fail","blocked"].includes(row.qc_verdict)) {
      result[row.qc_verdict]++;
      result.reviewed++;
    }
  }
  return result;
}

export function renderCommandOverview(doc, projection) {
  // All values come from the validated projection; missing evidence remains unknown.
  const put = (id, value) => { const node = doc.getElementById(id); if (node) node.textContent = value == null ? "—" : String(value); };
  try {
    const overview = projection.overview;
    const queue = overview?.queue;
    const exam = overview?.exam;
    const company = projection.company;
    put("research-status", company?.status ?? "UNKNOWN");
    put("research-current", company?.assignment ?? "Scheduler unavailable");
    put("research-assigned", company?.assigned);
    // Display endpoint state independently of assignment/agent activity.
    put("research-brain", company?.researchBrain?.summary ?? "NucBox inference endpoint unavailable");
    const intel = company?.intelligence;
    put("research-suggestions", intel ? `${intel.lead} leads · ${intel.reported} reported · ${intel.corroborated} corroborated` : "Intelligence feed not connected");
    // An ordinary blocked scheduler card is not a verified owner dependency.
    const ownerCard = doc.getElementById("company-owner-card");
    if (ownerCard) ownerCard.dataset.state = "unknown";
    put("company-owner", "Owner dependencies unavailable");
    const researchCard = doc.getElementById("research-ai-indicator");
    if (researchCard) researchCard.dataset.state = company?.status === "DOWN" ? "down" : "unknown";
    put("penny-current", overview?.assignment);
    put("qc-current", exam?.state==="running" && !exam.stale ? "Qualification · "+exam.current : overview?.qcAssignment ?? "No active QC assignment verified");
    for (const key of ["ready","running","rework","blocked"]) put("penny-"+key, queue?.[key]);
    put("qc-waiting", queue?.review);
    for (const role of ["penny","qc","research"]) {
      const usage=projection.usage?.[role];
      put(role+"-tokens", usage ?
        `${role === "qc" ? "Orchestrator" : "Session route"} · In ${usage.input.toLocaleString()} / Out ${usage.output.toLocaleString()} · ${usage.calls} calls · ${new Date(usage.observed*1000).toLocaleTimeString()}`
        : "Tokens: telemetry not connected");
    }
    const qualified=projection.qualifiedReport;
    put("qc-qualified-report", qualified ?
      `NucBox public exam ${qualified.correct}/${qualified.total} PASS · ${(qualified.input+qualified.output).toLocaleString()} measured tokens · historical`
      : "NucBox full exam: evidence not connected");
    const outcomes = currentQcOutcomes(overview?.board);
    for (const verdict of ["pass","fail","blocked"])
      put("qc-product-"+verdict, outcomes?.reviewed ? outcomes[verdict] : null);
    put("qc-product-coverage", outcomes ? `Current revisions · ${outcomes.reviewed}/${outcomes.admitted} tasks with verdicts` : "Product review evidence unavailable");
    const meter = doc.getElementById("qc-exam-progress");
    if (meter) {
      meter.hidden = !exam;
      if (exam) {
        meter.max = exam.total;
        meter.value = exam.completed;
        meter.dataset.outcome = exam.stale ? "stale" : exam.state !== "running" && !exam.passed ? "failed" : "normal";
      }
    }
    const outcome = !exam ? "QUALIFICATION · NO DATA" : exam.stale ? "LAST CHECKPOINT · STALE" :
      exam.state === "running" ? ((exam.total === 1 ? "PILOT · " : "EXAM · ") + exam.current) :
      exam.state === "aborted" ? "EXAM · ABORTED" :
      exam.total === 1 ? (exam.passed ? "PILOT PASSED" : "PILOT FAILED") :
      exam.passed ? "DIAGNOSTIC PASSED" : "DIAGNOSTIC FAILED";
    put("qc-exam-heading", outcome);
    put("qc-exam-count", exam ? exam.completed + "/" + exam.total : null);
    put("qc-correct", exam?.correct);
    put("qc-incorrect", exam ? exam.completed - exam.correct : null);
    const incorrect = doc.getElementById("qc-incorrect");
    if (incorrect) incorrect.classList.toggle("metric-bad", Boolean(exam && exam.completed > exam.correct));
    put("qc-accuracy", exam?.completed ? (100 * exam.correct / exam.completed).toFixed(1) + "%" : null);
    put("command-live", projection.sources.hermes === "connected" ? "MacBook telemetry connected" : "Telemetry " + projection.sources.hermes);
  } catch (error) {
    console.warn("Command center overview unavailable", error.name);
  }
}
