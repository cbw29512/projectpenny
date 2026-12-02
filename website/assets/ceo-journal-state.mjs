// Only reviewed, bounded public projection. Never render private reason text.
const LABELS=Object.freeze({
  corrected:"A previously reviewed executive explanation was withdrawn.",
  ceo_plan_requested:"Penny began an executive planning assignment.",
  ceo_held:"Penny decided not to delegate a new merchandising assignment.",
  ceo_delegated:"Penny delegated a private merchandising assignment.",
  listing_draft_saved:"A private product listing was updated successfully.",
  ceo_plan_unsuccessful:"An executive planning assignment did not succeed."
});
const empty=status=>({status,events:[],expiresAt:null});
const exact=(v,keys)=>v!==null&&typeof v==="object"&&!Array.isArray(v)&&
  Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const validTime=t=>Number.isSafeInteger(t)&&t>0&&t<=253402300799;
export function parseCEOJournal(text,now){
  try{
    if(typeof text!=="string"||text.length>16384||!validTime(now))return empty("unavailable");
    const v=JSON.parse(text);
    if(!exact(v,["schema","status","generated_at","expires_at","events"])||
       !["penny-ceo-journal-v1","penny-ceo-journal-v2"].includes(v.schema)||v.status!=="reviewed"||
       !validTime(v.generated_at)||!validTime(v.expires_at)||v.generated_at>now||
       v.expires_at<=v.generated_at||v.expires_at-v.generated_at>3600||
       !Array.isArray(v.events)||v.events.length>20)return empty("unavailable");
    const detailed=v.schema==="penny-ceo-journal-v2";
    let prior=v.generated_at;
    const events=[];
    for(const e of v.events){
      if(!exact(e,detailed?["kind","day_epoch","summary"]:["kind","day_epoch"])||typeof e.kind!=="string"||
         !Object.hasOwn(LABELS,e.kind)||!validTime(e.day_epoch)||
         e.day_epoch%86400!==0||e.day_epoch>prior)return empty("unavailable");
      if(detailed){
        if(!["ceo_held","ceo_delegated","corrected"].includes(e.kind))return empty("unavailable");
        if(e.kind==="corrected"?e.summary!==null:typeof e.summary!=="string"||
          !e.summary.trim()||e.summary.length>300||!/^[ -~]+$/.test(e.summary))return empty("unavailable");
      }else if(e.kind==="corrected")return empty("unavailable");
      prior=e.day_epoch;
      events.push({label:LABELS[e.kind],date:new Date(e.day_epoch*1000).toISOString().slice(0,10),summary:detailed?e.summary:null});
    }
    if(now>=v.expires_at)return empty("stale");
    return {status:"reviewed",events,expiresAt:v.expires_at};
  }catch{return empty("unavailable");}
}
