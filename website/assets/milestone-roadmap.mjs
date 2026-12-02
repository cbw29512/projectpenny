import {roadmap} from "./milestone-roadmap-state.mjs";
import {usd} from "./progress-state.mjs";

function boot() {
  const source=document.getElementById("progress-snapshot");
  const notice=document.getElementById("milestone-roadmap-status");
  const list=document.getElementById("milestone-roadmap-list");
  const next=document.getElementById("milestone-roadmap-next");
  if(!source||!notice||!list||!next) return;
  let timer;
  function render() {
    clearTimeout(timer);
    try {
      const state=roadmap(source.textContent,Math.floor(Date.now()/1000));
      list.replaceChildren(...state.rows.map(row=>{
        const item=document.createElement("li");
        const title=document.createElement("strong");
        title.textContent=row.threshold+" — "+row.title;
        const status=document.createElement("small");
        status.textContent=row.status==="threshold_met"?"Threshold met in reviewed snapshot; award review separate":
          row.status==="not_yet"?"Not yet reached":"Unverified";
        const body=document.createElement("div");
        body.append(title,status);item.append(body);
        return item;
      }));
      notice.textContent=state.status==="reviewed"?
        "Reviewed historical commercial result after recorded costs: "+usd(state.amount)+
        ". Proposed milestones; not verified awards or after-tax profit.":
        "No valid reviewed financial snapshot. Milestones remain unverified.";
      next.textContent=state.amount===null?"Next milestone unavailable until finances are reviewed.":
        state.next?"Next planned milestone: "+state.next.threshold:
        "All listed thresholds met. The next chapter continues; more milestones can be added.";
      if(state.expiresAt!==null)
        timer=setTimeout(render,Math.max(1,state.expiresAt*1000-Date.now()));
    } catch {
      list.replaceChildren();
      notice.textContent="Milestone roadmap unavailable.";
      next.textContent="";
      console.error("Penny milestone roadmap could not be rendered.");
    }
  }
  window.addEventListener("pageshow",render);
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="visible") render();
  });
  render();
}
try { boot(); } catch { console.error("Penny milestone roadmap initialization failed."); }
