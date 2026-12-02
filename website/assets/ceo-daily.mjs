import {parseDailyReport} from "./ceo-daily-state.mjs";
function boot(){
  const get=id=>document.getElementById(id);
  const source=get("ceo-daily-snapshot"),status=get("ceo-daily-status");
  if(!source||!status)return;
  const cells=[...document.querySelectorAll("[data-ceo-daily]")];
  let timer;
  function render(){
    clearTimeout(timer);
    const data=parseDailyReport(source.textContent,Math.floor(Date.now()/1000));
    for(const cell of cells){
      const key=cell.dataset.ceoDaily;
      cell.textContent=data&&Object.hasOwn(data.metrics,key)?String(data.metrics[key]):"Unavailable";
    }
    status.textContent=data?"Reviewed report for "+data.day+" (Eastern Time).":
      "No current reviewed daily CEO report.";
    if(data)timer=setTimeout(render,Math.max(1,data.expiresAt*1000-Date.now()));
  }
  window.addEventListener("pageshow",render);
  window.addEventListener("pagehide",()=>clearTimeout(timer));
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="visible")render();
  });
  render();
}
try{boot();}catch{console.error("Daily CEO report unavailable.");}
