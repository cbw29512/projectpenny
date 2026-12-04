// Display-only renderer for the validated production projection.
export function boardRows(view, now, pageSize=2) {
  const definitions=[["backlog","BACKLOG"],["ready","READY"],["running","IN PROGRESS"],["review","QC REVIEW"],["rework","REWORK"],["blocked","BLOCKED"],["done","VERIFIED DONE"],["unverified","DONE — UNVERIFIED"],["unknown","UNKNOWN"]];
  // Rotate overflow without needing a keyboard or mouse; retain the full lane count.
  return definitions.map(([key,label])=>{
    const rows=view.lanes[key]??[];
    const pages=Math.max(1,Math.ceil(rows.length/pageSize));
    const page=Math.floor(now/12)%pages;
    return {key,label,count:rows.length,page:page+1,pages,rows:rows.slice(page*pageSize,(page+1)*pageSize)};
  });
}
export function cardEvidence(card, now) {
  if(!card.admitted)return "Planned · not admitted";
  const parts=[card.assignee,card.status];
  if(card.status==="running"&&card.started_at!==null){
    const seconds=Math.max(0,now-card.started_at);
    parts.push(`${Math.floor(seconds/60)}m ${seconds%60}s elapsed`);
  }
  if(card.status==="running"&&card.deadline_at!==null){
    const seconds=card.deadline_at-now;
    parts.push(seconds<0?"Deadline exceeded":`${Math.floor(seconds/60)}m ${seconds%60}s remaining`);
  }
  parts.push(card.artifact_count===null?"Artifacts unavailable":`${card.artifact_count} detected artifacts`);
  if(card.qc_verdict!==null)parts.push(`QC ${card.qc_verdict}`);
  return parts.join(" · ");
}
export function renderProductionBoard(root, view, now) {
  // Only render the validated projection. All dynamic content uses textContent.
  const doc=root.ownerDocument;
  const element=(tag,css,value)=>{
    const node=doc.createElement(tag);node.className=css;
    if(value!==undefined)node.textContent=String(value);
    return node;
  };
  try{
    const head=element("header","production-heading");
    head.append(element("h2","production-title","LIVE PRODUCTION BOARD"));
    const live=view.connection==="connected";
    head.append(element("p","production-health",live?`${view.admittedCount} admitted · ${view.plannedCount === null ? "planned backlog unavailable" : view.plannedCount + " planned"} · ${view.verifiedCount} verified`:`${String(view.connection).toUpperCase()} — live queue unavailable`));
    const grid=element("div","production-grid");
    // Keep the same nine lanes even during a connection failure.
    // Short displays show one card per lane; overflow rotates automatically.
    const capacity = (doc.defaultView?.innerHeight ?? 800) < 720 ? 1 : 2;
    for(const lane of boardRows(view,now,capacity)){
      const section=element("section","production-lane");
      section.dataset.lane=lane.key;
      const count=live ? lane.count : "—";
      section.append(element("h3","production-lane-title",`${lane.label} · ${count}`));
      const slots=element("div","production-slots");
      slots.dataset.capacity=String(capacity);
      if(!live){
        slots.append(element("p","production-empty","Live data unavailable"));
      }else if(!lane.count){
        const label=lane.key==="backlog" && view.plannedCount===null
          ? "Planned backlog unavailable" : "No entries";
        slots.append(element("p","production-empty",label));
      }else{
        for(const card of lane.rows){
          const article=element("article","production-card");
          article.append(element("strong","production-card-title",card.title));
          article.append(element("p","production-card-meta",cardEvidence(card,now)));
          if(card.admitted)article.append(element("small","production-card-id",`${card.board} / ${card.id}`));
          slots.append(article);
        }
      }
      section.append(slots);
      section.append(element("small","production-page",live && lane.pages>1
        ? `Page ${lane.page} of ${lane.pages} · rotates automatically` : ""));
      grid.append(section);
    }
    root.replaceChildren(head,grid);
    root.dataset.connection=view.connection;
  }catch(error){
    // Never keep old cards labeled as live when rendering fails.
    root.replaceChildren(element("p","production-empty","Production board unavailable"));
    root.dataset.connection="unavailable";
    if(typeof console!=="undefined")console.warn("Production board render failed");
  }
}
