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
  review.append(node('b','PRODUCT QC'),
    node('span','PASS — · FAIL —'),
    node('small','Verified product receipt feed unavailable'));
  target.append(review);
}
