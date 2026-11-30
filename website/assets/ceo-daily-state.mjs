// A reviewed historical report, not live work status or financial proof.
const SCHEMA="penny-ceo-daily-v1";
const KEYS=["plans_requested","plans_delegated","plans_held","listings_saved",
  "internal_tasks_succeeded","internal_tasks_failed","internal_tasks_expired",
  "internal_tasks_canceled","suggestions_reviewed"];
const exact=(v,keys)=>v!==null&&typeof v==="object"&&!Array.isArray(v)&&
  Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const formatter=new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",
  year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",
  second:"2-digit",hourCycle:"h23"});
function local(epoch){
  const p=Object.fromEntries(formatter.formatToParts(new Date(epoch*1000)).map(x=>[x.type,x.value]));
  return {day:p.year+"-"+p.month+"-"+p.day,time:p.hour+":"+p.minute+":"+p.second};
}
function next(day){
  const t=Date.parse(day+"T00:00:00Z");
  if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==day)throw Error("Invalid day");
  return new Date(t+86400000).toISOString().slice(0,10);
}
export function parseDailyReport(text,now){
  try{
    if(typeof text!=="string"||text.length>4096||!Number.isSafeInteger(now))return null;
    const v=JSON.parse(text);
    if(!exact(v,["schema","status","generated_at","expires_at","payload"])||
       v.schema!==SCHEMA||v.status!=="reviewed"||
       ![v.generated_at,v.expires_at].every(Number.isSafeInteger)||
       !(0<v.generated_at&&v.generated_at<=now&&now<v.expires_at&&v.expires_at-v.generated_at<=3600))
      return null;
    const p=v.payload;
    if(!exact(p,["schema","day","start","end","metrics"])||p.schema!==SCHEMA||
       typeof p.day!=="string"||!/^20\d\d-\d\d-\d\d$/.test(p.day)||
       ![p.start,p.end].every(Number.isSafeInteger)||p.end>v.generated_at||
       ![82800,86400,90000].includes(p.end-p.start)||
       local(p.start).day!==p.day||local(p.start).time!=="00:00:00"||
       local(p.end).day!==next(p.day)||local(p.end).time!=="00:00:00"||
       local(now).day!==next(p.day)||!exact(p.metrics,KEYS)||
       !KEYS.every(k=>Number.isSafeInteger(p.metrics[k])&&p.metrics[k]>=0))return null;
    return {day:p.day,expiresAt:v.expires_at,metrics:{...p.metrics}};
  }catch{return null;}
}
