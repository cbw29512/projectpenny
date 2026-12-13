// Existing dashboard: display real counters with explicit measurement scope.
function renderCompanyMetrics(m){
  const target=el('company-measurements');
  if(!target)return;
  target.replaceChildren();
  const valid=m?.schema===1?m:null;
  const count=x=>Number.isSafeInteger(x)&&x>=0;
  for(const role of ['penny','qc','research']){
    const row=valid?.usage?.[role];
    const safe=row?.schema==='penny-agent-usage/v1'&&row.role===role&&
      row.source==='hermes-session-route'&&typeof row.model==='string'&&
      [row.input_tokens,row.output_tokens,row.api_calls,row.sampled_at,row.observed_at].every(count)&&
      row.api_calls>0&&row.observed_at<=row.sampled_at&&
      row.sampled_at<=Date.now()/1000+2&&Date.now()/1000-row.sampled_at<=45;
    const box=node('div',null,'company-measure');
    box.append(node('b',role==='qc'?'QC ORCHESTRATOR TOKENS':role.toUpperCase()+' TOKENS'));
    box.append(node('span',safe?`IN ${row.input_tokens.toLocaleString()} · OUT ${row.output_tokens.toLocaleString()}`:'— · NO MEASUREMENT'));
    box.append(node('small',safe?`${row.model} · session route · ${row.api_calls} calls · ${new Date(row.observed_at*1000).toLocaleTimeString()}`:'Native usage unavailable'));
    target.append(box);
  }
  const q=valid?.qualification;
  const qualified=q?.schema==='penny-qc-qualification/v1'&&q.report_sha256==='622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4'&&
    q.case_count===100&&q.correct===100&&q.valid===100&&q.grounded===100&&q.critical_accepts===0&&q.production_authorized===false&&
    count(q.input_tokens)&&count(q.output_tokens);
  const exam=node('div',null,'company-measure');
  exam.append(node('b','NUCBOX QC · HISTORICAL EXAM'),
    node('span',qualified?'PASS 100 · FAIL 0':'— · NO EVIDENCE',qualified?'status-running':''),
    node('small',qualified?`IN ${q.input_tokens.toLocaleString()} · OUT ${q.output_tokens.toLocaleString()} · diagnostic only`:'Public examination not connected'));
  target.append(exam);
  const review=node('div',null,'company-measure');
  const r=valid?.product_reviews;
  const policyCoverage=r?.schema==='penny-product-review-metrics/v2'&&r.scope==='protected-product-policy-records'&&
    [r.sampled_at,r.tasks,r.validated_policies,r.unavailable_policies].every(count)&&
    r.tasks>=1&&r.tasks<=20&&r.validated_policies+r.unavailable_policies===r.tasks&&
    r.sampled_at<=Date.now()/1000+2&&Date.now()/1000-r.sampled_at<=45;
  const coverage=policyCoverage&&r.validated_policies>0&&
    [r.candidate_attempts,r.verified_attempts,r.unverified_attempts].every(count)&&
    r.candidate_attempts<=100&&r.verified_attempts+r.unverified_attempts===r.candidate_attempts;
  const v=r?.verdicts;
  const verified=coverage&&r.verified_attempts>0&&v&&
    [v.pass,v.fail,v.blocked].every(count)&&v.pass+v.fail+v.blocked===r.verified_attempts;
  const row=node('span',null);
  row.append(node('b',verified?`PASS ${v.pass}`:'PASS —','status-running'),
    document.createTextNode(' · '),
    node('b',verified?`FAIL ${v.fail}`:'FAIL —','status-attention'));
  // Inline verdicts override the shared measurement heading style.
  for(const child of row.querySelectorAll('b'))child.style.display='inline';
  const u=r?.inspection_usage?.['nucbox-qc'];
  const measured=verified&&u&&[u.observations,u.input_tokens,u.output_tokens].every(count)&&u.observations>0;
  review.append(node('b','PRODUCT QC · VERIFIED HISTORY'),row,
    node('small',coverage?`${r.verified_attempts}/${r.candidate_attempts} scoped reviews${verified?` · blocked ${v.blocked}`:''}`:'Review coverage unavailable'),
    node('small',policyCoverage?`${r.validated_policies}/${r.tasks} policies valid · ${r.unavailable_policies} unavailable`:'Policy coverage unavailable',policyCoverage&&r.unavailable_policies>0?'status-attention':''),
    node('small',measured?`Inspector IN ${u.input_tokens.toLocaleString()} · OUT ${u.output_tokens.toLocaleString()}`:'Inspector usage unavailable'));
  target.append(review);
}
