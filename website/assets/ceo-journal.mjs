import {parseCEOJournal} from "./ceo-journal-state.mjs";
function boot(){
  const get=id=>document.getElementById(id);
  const source=get("ceo-journal-snapshot"),status=get("ceo-journal-status"),
    list=get("ceo-journal-events");
  if(!source||!status||!list)return;
  let timer;
  function render(){
    clearTimeout(timer);
    const state=parseCEOJournal(source.textContent,Math.floor(Date.now()/1000));
    list.replaceChildren();
    if(state.status!=="reviewed"){
      status.textContent=state.status==="stale"?"Journal snapshot expired.":"No reviewed executive journal connected.";
      return;
    }
    status.textContent="Reviewed recent executive activity (UTC dates). Not a complete history.";
    for(const event of state.events){
      const item=document.createElement("li"),date=document.createElement("time"),
        label=document.createElement("p");
      date.dateTime=event.date;date.textContent=event.date;
      label.textContent=event.label;item.append(date,label);
      if(event.summary!==null){
        const explanation=document.createElement("p");
        explanation.textContent="Reviewed explanation: "+event.summary;
        item.append(explanation);
      }
      list.append(item);
    }
    timer=setTimeout(render,Math.max(1,state.expiresAt*1000-Date.now()));
  }
  window.addEventListener("pageshow",render);
  window.addEventListener("pagehide",()=>clearTimeout(timer));
  render();
}
try{boot();}catch{console.error("CEO journal unavailable.");}
