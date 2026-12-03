// Separate read-only poll: a failed engine must not mark the other offline.
const labels=Object.freeze({ready:"● Ready",standby:"● Standby",
  unreachable:"● Unreachable",mismatch:"● Model mismatch",unknown:"● Unknown"});
export function healthState(value,key,now) {
  const model=key==="local"?"qwen3:14b":"qwen3.8:27b-q4_K_M";
  const row=value?.[key];
  if(value?.schema!=="penny-brain-health/v1" ||
     !Number.isSafeInteger(value.sampled_at)||value.sampled_at>now+2||
     now-value.sampled_at>10||row?.model!==model||
     !Object.hasOwn(labels,row?.status)||
     !Number.isSafeInteger(row.checked_at)||row.checked_at>now+2||
     now-row.checked_at>20)return "unknown";
  return row.status;
}
function display(value) {
  const now=Math.floor(Date.now()/1000);
  for(const key of ["local","mac"]) {
    const node=document.getElementById("watch-"+key);
    const state=healthState(value,key,now);
    node.dataset.health=state;
    if(node.textContent!==labels[state])node.textContent=labels[state];
  }
}
async function poll() {
  try {
    const response=await fetch("/api/brains",{cache:"no-store",signal:AbortSignal.timeout(4000)});
    if(!response.ok)throw Error("health unavailable");
    display(await response.json());
  } catch {
    display(null);
  } finally {
    setTimeout(poll,5000);
  }
}
if(typeof document!=="undefined")poll();
