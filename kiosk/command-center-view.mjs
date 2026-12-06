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
    ["queued","QUEUED",["ready","backlog"]],
    ["building","BUILDING",["running"]],
    ["review","QC REVIEW",["review"]],
    ["rework","REWORK",["rework"]],
    ["approved","APPROVED",["done"]],
    ["attention","ATTENTION",["blocked","unverified","unknown"]]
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
      return status("working","WORKING",event.tool_name ? "Recent tool: "+event.tool_name : "Recent tool-execution event");
    if(o.queue?.running) return status("unknown","ASSIGNED","Running task · activity not verified");
    if(o.queue?.blocked && !o.queue.ready && !o.queue.rework)
      return status("blocked","BLOCKED","Blocked assignments · no ready work");
    if(age>=-2 && age<=30 && ["session_ended","completed"].includes(event.status) && o.queue)
      return status("idle","IDLE","Session ended · no running assignment");
  }else if(o.qcAssignment) return status("unknown","ASSIGNED","QC task assigned · activity not verified");
  return status("unknown","ONLINE","Gateway online · activity not verified");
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
        const item=element("article","floor-item");item.append(element("strong","floor-item-title",row.title));
        const detail=row.lane==="unverified"?"Done · QC evidence unavailable":row.lane==="rework"?"Defect reason not exported":row.lane==="blocked"?"Block reason not exported":row.lane==="inspecting"?"QC assigned · activity unknown":(row.assignee??"Unassigned")+" · "+(row.status??"planned");
        item.append(element("small","floor-detail",detail));
        if(row.board) item.append(element("small","floor-detail",row.board + " · " + row.id));
        if(row.qc_verdict) item.append(element("small","floor-detail","QC verdict: " + row.qc_verdict.toUpperCase()));
        list.append(item);
      }
      section.append(list,element("small","command-tile-footer",live&&lane.pages>1?"Page "+lane.page+"/"+lane.pages:""));grid.append(section);
    }
    root.replaceChildren(grid);root.dataset.connection=projection.sources.production;
  }catch(error){root.replaceChildren(element("p","command-empty","Production floor unavailable"));root.dataset.connection="unavailable";console.warn("Production floor render failed",error.name);}
}

export function renderCommandOverview(doc, projection) {
  // All values come from the validated projection; missing evidence remains unknown.
  const put = (id, value) => { const node = doc.getElementById(id); if (node) node.textContent = value == null ? "—" : String(value); };
  try {
    const overview = projection.overview;
    const business = projection.business;
    // Financial and attempt metrics have no authoritative feed yet.
    // Keep their unavailable values visible rather than reporting fabricated zeros.
    const money = cents => Number.isSafeInteger(cents) ?
      (cents / 100).toLocaleString("en-US", {style:"currency",currency:"USD"}) : null;
    put("business-revenue", money(business?.revenueCents));
    put("business-profit", money(business?.netProfitCents));
    put("business-published", business?.publishedProducts);
    put("business-attempts", business?.runAttempts);
    put("business-blocked", business?.blockedTasks);
    put("business-approved", business?.qcApprovedTasks);
    put("shared-endpoint", projection.sharedEndpoint ?? "Shared endpoint unavailable");
    for (const agent of ["penny", "qc"]) {
      const work = projection.agentWork?.[agent];
      const elapsed = Number.isSafeInteger(work?.elapsedSeconds)
        ? Math.floor(work.elapsedSeconds / 60) + "m " + (work.elapsedSeconds % 60) + "s elapsed" : "Elapsed unknown";
      put(agent + "-work-context", !work ? "Scheduler unavailable" : !work.count ? "No running product task"
        : work.board + " · " + work.taskId + " · " + elapsed +
          (work.count > 1 ? " · " + work.count + " assignments" : ""));
    }
    const queue = overview?.queue;
    const exam = overview?.exam;
    put("penny-current", overview?.assignment);
    put("qc-current", overview?.qcAssignment ?? (exam?.state==="running" && !exam.stale ? "Qualification · "+exam.current : "No active QC assignment verified"));
    for (const key of ["ready","running","rework","blocked"]) put("penny-"+key, queue?.[key]);
    put("qc-waiting", queue?.review);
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
