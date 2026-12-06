import {projectResearch,projectEscalations} from "./research-state.mjs";

export function renderResearch(doc,brains,hermes,board,now){
  const put=(id,value)=>{const node=doc.getElementById(id);if(node)node.textContent=value==null?"—":String(value);};
  try{
    const r=projectResearch(brains?.research,now,console.warn);
    const e=projectEscalations(hermes?.owner_escalations,board,now,console.warn);
    const card=doc.getElementById("research-ai-indicator");
    if(card)card.dataset.state=r.state;
    put("research-status",r.label);
    put("research-detail",r.detail);
    put("research-current",r.assignment);
    put("research-model",r.model);
    put("research-calls",r.calls);
    put("research-sources",r.sources);
    put("research-proposal-count",r.proposals?.length);
    put("research-elapsed",r.elapsed==null?null:Math.floor(r.elapsed/60)+"m "+r.elapsed%60+"s");
    const list=doc.getElementById("research-suggestions");
    const needs=doc.getElementById("owner-attention");
    const panel=doc.getElementById("owner-attention-panel");
    const item=(title,details)=>{
      const node=doc.createElement("article"),heading=doc.createElement("strong");
      heading.textContent=title;node.append(heading);
      for(const text of details){const p=doc.createElement("p");p.textContent=text;node.append(p);}
      return node;
    };
    if(list)list.replaceChildren(...(r.proposals?.length?r.proposals.map(p=>item(p.title,[p.summary,
      p.status==="leads_only"?"LEADS ONLY · not verified":"AWAITING QC · not approved",
      "Sources: "+(p.source_count??"unknown")])):[item(r.proposals===null?"Proposal feed unavailable":"No proposals reported",[])]));
    put("owner-attention-count",e.available?e.items.length:"—");
    if(panel)panel.dataset.state=!e.available?"unknown":e.items.length?"urgent":"clear";
    if(needs)needs.replaceChildren(...(e.items.length?e.items.map(x=>item(x.title+" · "+x.agent,
      ["Blocker: "+x.reason,"Attempted: "+x.attempted,"Chris: "+x.owner_action,"Task: "+x.task_id])):[item(e.detail,[])]));
  }catch(error){
    console.warn("Research/attention display unavailable",error.name);
    const card=doc.getElementById("research-ai-indicator"),panel=doc.getElementById("owner-attention-panel");
    if(card)card.dataset.state="unknown";if(panel)panel.dataset.state="unknown";
    put("research-status","UNKNOWN");put("research-detail","Display refresh failed");
    for(const id of ["research-current","research-model","research-calls","research-sources","research-proposal-count","research-elapsed","owner-attention-count"])put(id,null);
    for(const id of ["research-suggestions","owner-attention"]){const node=doc.getElementById(id);if(node)node.textContent="Display unavailable";}
  }
}
