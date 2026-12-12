// Slim operational projection. Existing API and native board remain authoritative.
const PENNY_OPS_MODELS={penny:'penny:latest',qc:'penny:latest',research:'gpt-oss:20b'};
const PENNY_OPS_MAINTENANCE={
  't_7ebe22d4':'Owner live containment qualification',
  't_c25152fe':'Owner file-tool containment qualification'
};
const pennyOpsCount=x=>Number.isSafeInteger(x)&&x>=0;
const pennyOpsFresh=(sample,now)=>pennyOpsCount(sample)&&now-sample>=-2&&now-sample<=45;

function pennyOpsProject(m,now){
  const feed=m?.production_cards;
  const seen=new Set();
  const valid=m?.schema===1&&feed?.schema==='penny-native-cards/v3'&&
    pennyOpsFresh(feed.sampled_at,now)&&Array.isArray(feed.cards)&&feed.cards.length<=200&&
    feed.cards.every(c=>{
      if(!c||typeof c.id!=='string'||!c.id||typeof c.title!=='string'||!c.title||
         typeof c.status!=='string'||c.status==='archived'||
         (c.assignee!==null&&typeof c.assignee!=='string')||
         !['not_applicable','policy_valid','policy_missing','policy_unavailable'].includes(c.admission)||
         !['pass','fail','unverified','not_applicable'].includes(c.receipt)||
         typeof c.input_requested!=='boolean'||(c.receipt==='pass'&&c.status!=='done')||
         (c.receipt==='fail'&&!['ready','todo'].includes(c.status))||
         (c.input_requested&&!['blocked','triage'].includes(c.status))||
         seen.has(c.id))return false;
      seen.add(c.id);return true;
    });
  // Exclude only the two exact, deliberately held maintenance canaries.
  // A changed title, assignment or status is visible again, never suppressed.
  const cards=valid?feed.cards.filter(c=>!(c.status==='blocked'&&c.assignee==='penny'&&
    PENNY_OPS_MAINTENANCE[c.id]===c.title)):null;
  const roles={};
  for(const role of ['penny','qc','research']){
    const active=cards?.filter(c=>c.status==='running'&&c.assignee===role);
    const waiting=cards?.filter(c=>role==='qc'?c.status==='review':
      c.assignee===role&&['ready','todo','scheduled','triage'].includes(c.status));
    const u=m?.usage?.[role];
    const matched=u?.schema==='penny-agent-usage/v1'&&u.role===role&&
      u.source==='hermes-session-route'&&u.model===PENNY_OPS_MODELS[role]&&
      pennyOpsFresh(u.sampled_at,now)&&pennyOpsCount(u.observed_at)&&u.observed_at<=u.sampled_at&&
      [u.input_tokens,u.output_tokens,u.api_calls].every(pennyOpsCount)&&u.api_calls>0;
    roles[role]={state:!cards?'UNKNOWN':active.length?'ACTIVE':waiting.length?'WAITING':'NO ACTIVE BOARD TASK',
      // Task activity is not proof of a model inference or a remote worker.
      active:active?.length??null,waiting:waiting?.length??null,
      usage:matched&&role!=='qc'?u:null};
  }
  const r=m?.product_reviews,v=r?.verdicts;
  const verified=r?.schema==='penny-product-review-metrics/v2'&&
    r.scope==='protected-product-policy-records'&&pennyOpsFresh(r.sampled_at,now)&&
    [r.tasks,r.validated_policies,r.unavailable_policies,r.candidate_attempts,
      r.verified_attempts,r.unverified_attempts].every(pennyOpsCount)&&
    r.tasks>=1&&r.tasks<=20&&r.validated_policies>0&&
    r.validated_policies+r.unavailable_policies===r.tasks&&r.candidate_attempts<=100&&
    r.verified_attempts>0&&r.verified_attempts+r.unverified_attempts===r.candidate_attempts&&
    v&&[v.pass,v.fail,v.blocked].every(pennyOpsCount)&&
    v.pass+v.fail+v.blocked===r.verified_attempts;
  const local=r?.inspection_usage?.qc;
  return {feed:cards?{...feed,cards}:null,roles,
    maintenance:cards?feed.cards.length-cards.length:null,
    inputRequests:cards?cards.filter(c=>c.input_requested):null,
    reviews:verified?{pass:v.pass,fail:v.fail,blocked:v.blocked,attempts:r.verified_attempts,
      policies:r.validated_policies,totalPolicies:r.tasks,
      usage:local&&[local.observations,local.input_tokens,local.output_tokens].every(pennyOpsCount)&&
        local.observations>0?local:null}:null};
}

function pennyOpsHiddenMetric(...args){
  // Preserve legacy rendering and diagnostic data; only hide exact selected metrics.
  const result=metric(...args);
  if(result?.classList)result.classList.add('penny-ops-hidden');
  return result;
}

function pennyOpsHideBusiness(){
  const business=el('business');
  const bottom=business?.closest('.bottom');
  if(!bottom)return;
  const panel=[...bottom.children].find(c=>c===business||c.contains(business));
  // Never hide the attention panel when an unfamiliar DOM nests both together.
  if(panel&&!/OWNER ATTENTION|BLOCKERS \/ ALERTS/.test(panel.textContent.toUpperCase())){
    // The native floor now carries ordinary blockers. Only hide the old
    // mixed attention section when its exact two panels can be identified.
    if(bottom.children.length===2&&/OWNER ATTENTION|BLOCKERS \/ ALERTS/.test(bottom.textContent.toUpperCase())){
      bottom.classList.add('penny-ops-hidden');
    }else{
      panel.classList.add('penny-ops-hidden');
      bottom.classList.add('penny-ops-single');
    }
  }
}

function renderCompanyMetrics(m){
  const view=pennyOpsProject(m,Math.floor(Date.now()/1000));
  renderPennyCards(view.feed);
  const target=el('company-measurements');
  if(!target)return;
  target.replaceChildren();
  const labels={penny:'PENNY · MACBOOK',qc:'QC · MACBOOK',research:'RESEARCH · NUCBOX'};
  for(const role of ['penny','qc','research']){
    const row=view.roles[role];
    const box=node('div',null,'company-measure');
    box.append(node('b',labels[role]),
      node('span',row.state,row.state==='ACTIVE'?'status-running':''));
    const u=row.usage;
    if(u){
      box.append(node('small',`Last session · IN ${u.input_tokens.toLocaleString()} · OUT ${u.output_tokens.toLocaleString()}`));
    }else if(role!=='qc'){
      box.append(node('small','Current-model token measurement unavailable'));
    }
    if(role==='qc'){
      const q=view.reviews;
      box.append(node('small',q?`Verified reviews · PASS ${q.pass} · FAIL ${q.fail} · BLOCKED ${q.blocked}`:
        'Independent receipt history unavailable'));
      if(q){
        box.append(node('small',`${q.attempts} verified attempts · ${q.policies}/${q.totalPolicies} policies`));
        if(q.usage)box.append(node('small',`Local inspector · IN ${q.usage.input_tokens.toLocaleString()} · OUT ${q.usage.output_tokens.toLocaleString()}`));
      }
    }
    if(role==='penny'&&view.maintenance>0){
      box.append(node('small',`${view.maintenance} maintenance holds excluded from production floor`));
    }
    target.append(box);
  }
  const input=node('div',null,'company-measure penny-input-requests');
  input.append(node('b','NATIVE INPUT REQUESTS'));
  if(view.inputRequests===null)input.append(node('small','Task feed unavailable'));
  else if(!view.inputRequests.length)input.append(node('small','No typed input requests · owner-specific feed not connected'));
  else{
    const rows=view.inputRequests;
    const page=Math.floor(Date.now()/8000)%Math.ceil(rows.length/2);
    input.append(node('small',`${rows.length} request(s) · owner destination unverified`));
    for(const c of rows.slice(page*2,page*2+2))input.append(node('small',c.title));
  }
  target.append(input);
  pennyOpsHideBusiness();
}
