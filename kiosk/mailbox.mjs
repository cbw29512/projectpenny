// Timestamped local evidence only. Remote text is never rendered as markup.
const phases = Object.freeze({
  awaiting_approval:"Received · awaiting approval",
  admitted:"Admitted to scheduler",
  awaiting_delivery_review:"Completed · awaiting delivery review",
  delivery_uncertain:"Delivery uncertain · review required",
  sent:"Delivered to GitHub"
});
const get = id => document.getElementById(id);
const clock = at => new Date(at*1000).toLocaleString();
let last = null;
let signature = null;

function validate(value, now) {
  if (!value || value.schema !== "penny-kiosk-mailbox/v1"
      || !Number.isSafeInteger(value.sampled_at) || value.sampled_at > now+5
      || !Array.isArray(value.rows) || value.rows.length>12) throw Error("invalid mailbox");
  for (const row of value.rows) {
    if (!row || !Number.isSafeInteger(row.at) || row.at<0 || row.at>value.sampled_at+5
        || typeof row.id!=="string" || !/^[0-9a-f-]{36}$/.test(row.id)
        || !["Mentor assignment","Penny reviewed reply"].includes(row.label)
        || !Object.hasOwn(phases,row.phase) || typeof row.text!=="string"
        || row.text.length>2000) throw Error("invalid message");
  }
  return value;
}
function draw(state) {
  const next = JSON.stringify(state.rows);
  if (next===signature) return;
  signature=next;
  const list=get("mailbox-messages");
  list.replaceChildren(...state.rows.map(row=>{
    const li=document.createElement("li");
    const heading=document.createElement("div"); heading.className="mailbox-row-title";
    const stamp=document.createElement("time"); stamp.textContent=clock(row.at);
    const label=document.createElement("strong"); label.textContent=row.label;
    const phase=document.createElement("small"); phase.textContent=phases[row.phase];
    const body=document.createElement("p"); body.textContent=row.text;
    heading.append(stamp,label); li.append(heading,phase,body); return li;
  }));
  if (!state.rows.length) {
    const li=document.createElement("li"); li.textContent="No verified mailbox messages"; list.append(li);
  }
  list.scrollTop=0;
}

// Keep the last real assignment visible independently of the inference runtime.
// This is a mailbox objective, not a claim that the GPU is currently working.
function objectivePanel() {
  const activity=get("activity");
  const panel=activity?.closest(".panel");
  if (!panel) return null;
  const existing=get("mentor-objective");
  if (existing) return existing;
  const section=document.createElement("div");
  section.id="mentor-objective";
  const heading=document.createElement("small");
  heading.textContent="CURRENT MENTOR OBJECTIVE";
  const task=document.createElement("p"); task.id="mentor-task";
  task.textContent="Waiting for mailbox data";
  const status=document.createElement("small"); status.id="mentor-phase";
  const time=document.createElement("p"); time.id="mentor-stamp";
  section.append(heading,task,status,time);
  panel.before(section);
  section.className="panel";
  // Relabel the existing objective field, without taking control of its data.
  for (const label of panel.querySelectorAll("small")) {
    if (label.textContent.includes("CURRENT OBJECTIVE")) {
      label.textContent="RUNTIME STATUS · OBSERVED";
      break;
    }
  }
  return section;
}
function updateObjective(state, stale) {
  if (!objectivePanel()) return;
  const latest=state?.rows.filter(row=>row.label==="Mentor assignment")
    .sort((a,b)=>b.at-a.at||b.id.localeCompare(a.id))[0];
  get("mentor-task").textContent=latest?.text??"No verified mentor assignment";
  const next={
    awaiting_approval:"Next: local approval required",
    admitted:"Next: scheduler execution or result collection",
    awaiting_delivery_review:"Next: review result before delivery",
    delivery_uncertain:"Next: reconcile delivery; do not resend blindly",
    sent:"Next: await mentor feedback or new assignment"
  };
  get("mentor-phase").textContent=(stale?"STALE · ":"")+
    (latest?phases[latest.phase]+" · "+next[latest.phase]:"No objective available");
  get("mentor-stamp").textContent=latest?"Assigned "+clock(latest.at):"";
}

async function poll() {
  try {
    const response=await fetch("/api/mailbox",{cache:"no-store",signal:AbortSignal.timeout(4000)});
    if (!response.ok) throw Error("unavailable");
    const now=Math.floor(Date.now()/1000);
    last=validate(await response.json(),now);
    draw(last);
    updateObjective(last,now-last.sampled_at>420);
    get("mailbox-health").textContent=now-last.sampled_at>420?"STALE":"CONNECTED";
    get("mailbox-updated").textContent="Checked "+clock(last.sampled_at)+" · message times below";
  } catch {
    updateObjective(last,true);
    get("mailbox-health").textContent="UNAVAILABLE / STALE";
    get("mailbox-updated").textContent=last?"Last successful check "+clock(last.sampled_at):"No successful mailbox check";
  } finally {
    setTimeout(poll,3000);
  }
}
poll();
