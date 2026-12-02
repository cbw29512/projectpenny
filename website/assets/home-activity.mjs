// Public work observation is independent of fictional scene and private chat.
// Explicit opt-in only. Refreshing the local UI never polls the network.
import {createActivityReader} from "./activity-reader.mjs";
import {bindActivityReader} from "./activity-reader-render.mjs";
const ORIGIN="https://projectpenny.netlify.app";

export function bindHomeActivity({document,window,origin,secure,fetcher,clock,
                                  schedule,unschedule}){
  const get=id=>document.getElementById(id);
  const root=get("public-work-observation");
  if(root?.dataset.live!=="true")return null;
  if(origin!==ORIGIN||secure!==true)throw Error("Approved HTTPS origin required");
  const label=get("public-work-label"),stamp=get("public-work-stamp"),
    refresh=get("public-work-refresh");
  if(!label||!stamp||!refresh)throw Error("Missing observation controls");
  let view=null,timer=null;
  function stop(){
    if(timer!==null)unschedule(timer);
    timer=null;view?.close();view=null;
  }
  function update(){
    if(timer!==null)unschedule(timer);
    timer=null;
    if(!view||document.visibilityState==="hidden")return;
    view.render();
    // Only expire stale observations and re-enable the manual refresh button.
    timer=schedule(update,1000);
  }
  function start(){
    if(document.visibilityState==="hidden")return;
    if(!view)view=bindActivityReader({label,stamp,refresh},
      createActivityReader({enabled:true,fetcher,clock}));
    update();
  }
  window.addEventListener("pageshow",start);
  window.addEventListener("pagehide",stop);
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="hidden"){
      if(timer!==null)unschedule(timer);timer=null;
    }else start();
  });
  start();
  return Object.freeze({stop});
}

try{
  if(typeof document!=="undefined")bindHomeActivity({document,window,
    origin:location.origin,secure:globalThis.isSecureContext,
    fetcher:(path,opts)=>fetch(path,opts),clock:Date.now,
    schedule:(fn,ms)=>setTimeout(fn,ms),unschedule:id=>clearTimeout(id)});
}catch{console.error("Public work observation unavailable.");}
