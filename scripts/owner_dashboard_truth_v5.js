// v5: retain memory, display native board records and bounded run evidence.
const pennyTruthV5Outcomes=new Set(['completed','blocked','timed_out','crashed','spawn_failed',
  'changes_requested','review_requested','released','reclaimed','failed','cancelled','canceled','interrupted']);
const pennyTruthV5Claims=new Set(['none','recorded','inconsistent','unknown']);
const pennyTruthV5Int=x=>Number.isSafeInteger(x)&&x>0;
function pennyTruthV5Project(feed,now){
  try{
    if(feed?.schema!=='penny-native-cards/v5'||!pennyTruthV5Int(feed.sampled_at)||
       now-feed.sampled_at < -2||now-feed.sampled_at>45||
       !Array.isArray(feed.cards)||feed.cards.length>200)return null;
    const seen=new Set();
    for(const c of feed.cards){
      if(!c||typeof c.id!=='string'||!c.id||seen.has(c.id)||
        typeof c.title!=='string'||typeof c.status!=='string'||c.status==='archived'||
        (c.assignee!==null&&typeof c.assignee!=='string')||
        !['not_applicable','policy_valid','policy_missing','policy_unavailable'].includes(c.admission)||
        !['pass','fail','unverified','not_applicable'].includes(c.receipt)||
        typeof c.input_requested!=='boolean'||!pennyTruthV5Claims.has(c.claim)||
        (c.receipt==='pass'&&c.status!=='done')||
        (c.receipt==='fail'&&!['ready','todo'].includes(c.status))||
        (c.input_requested&&!['blocked','triage'].includes(c.status)))return null;
      seen.add(c.id);
      const r=c.last_run;
      if(r!==null&&(!r||!pennyTruthV5Int(r.id)||!pennyTruthV5Int(r.ended_at)||
        r.ended_at>feed.sampled_at||!(
          (pennyTruthV5Outcomes.has(r.outcome)&&['outcome','status'].includes(r.source))||
          (r.outcome==='unknown'&&r.source==='unknown'))))return null;
    }
    return feed;
  }catch(err){console.warn('Penny v5 board projection refused');return null;}
}
function pennyTruthV5Lane(c){
  if(['blocked','triage'].includes(c.status)||c.claim==='inconsistent')return 'attention';
  if(c.status==='running'||c.claim==='recorded')return 'building';
  if(['ready','todo','scheduled'].includes(c.status))return 'queue';
  if(c.status==='review')return 'review';
  if(['done','completed'].includes(c.status))return 'pass';
  if(['rework','changes_requested'].includes(c.status))return 'rework';
  return 'attention';
}
function pennyTruthV5Run(r){
  return r?'Run #'+r.id+' · '+r.outcome.replaceAll('_',' ')+' · '+
    new Date(r.ended_at*1000).toLocaleString():'Ended run evidence unavailable';
}
function pennyTruthV5Detail(c){
  const claims={none:'No recorded claim',recorded:'Claim recorded · worker unverified',
    inconsistent:'Inconsistent claim · investigate',unknown:'Claim evidence unavailable'};
  const policy={policy_missing:'Protected policy missing',policy_unavailable:'Policy evidence unavailable',
    policy_valid:'Policy valid · cause not established',not_applicable:'Block reason not supplied by policy feed'};
  return [c.status+' · '+claims[c.claim],
    c.status==='blocked'?policy[c.admission]:null,
    c.input_requested?'Native input request · owner destination unverified':null,
    pennyTruthV5Run(c.last_run),
    c.receipt==='pass'?'Historical QC receipt · not owner approval':null].filter(Boolean);
}
function pennyTruthV5Latest(feed){
  return feed?.cards.filter(c=>c.last_run).sort((a,b)=>
    b.last_run.ended_at-a.last_run.ended_at||b.last_run.id-a.last_run.id)[0]??null;
}
function renderPennyCards(feed){
  const root=document.getElementById('penny-flex-floor');
  if(!root)return;
  const make=(tag,cls,content)=>{
    const e=document.createElement(tag);e.className=cls;
    if(content!==undefined)e.textContent=String(content);return e;
  };
  const now=Math.floor(Date.now()/1000);
  const valid=pennyTruthV5Project(feed,now);
  const lanes=[['queue','QUEUE'],['building','CLAIM / UNVERIFIED'],['review','REVIEW RECORDED'],
    ['rework','REWORK RECORDED'],['pass','DONE · NOT APPROVAL'],['attention','BLOCKED / ATTENTION']];
  const fragment=document.createDocumentFragment();
  const heading=make('header','penny-flex-header');
  heading.append(make('strong','','PENNY · NATIVE BUSINESS BOARD'),
    make('small','',valid?valid.cards.length+' records · sampled '+
      new Date(valid.sampled_at*1000).toLocaleTimeString():
      'Board data unavailable or stale · no live status'));
  fragment.append(heading);
  const grid=make('div','penny-flex-grid');
  for(const [key,label] of lanes){
    const lane=make('section','penny-flex-lane');lane.dataset.lane=key;
    const rows=valid?valid.cards.filter(c=>pennyTruthV5Lane(c)===key):[];
    const head=make('header','penny-flex-heading');
    head.append(make('strong','',label),make('span','',valid?rows.length:'—'));lane.append(head);
    if(!valid)lane.append(make('small','penny-flex-empty','Unavailable'));
    else if(!rows.length)lane.append(make('small','penny-flex-empty','No board records'));
    else{
      const pages=Math.ceil(rows.length/2),page=Math.floor(now/8)%pages;
      for(const c of rows.slice(page*2,page*2+2)){
        const item=make('article','penny-flex-card');
        item.dataset.taskKey=JSON.stringify(['penny-business',c.id]);
        item.append(make('strong','penny-flex-name',c.title));
        for(const detail of pennyTruthV5Detail(c))item.append(make('small','',detail));
        lane.append(item);
      }
      if(pages>1)lane.append(make('small','penny-flex-page','Page '+(page+1)+' / '+pages));
    }
    grid.append(lane);
  }
  fragment.append(grid);root.replaceChildren(fragment);
}
function renderCompanyMetrics(m){
  const now=Math.floor(Date.now()/1000);
  const feed=pennyTruthV5Project(m?.production_cards,now);
  renderPennyCards(feed);
  const target=el('company-measurements');
  if(target){
    target.replaceChildren();
    const box=node('div',null,'company-measure');
    box.append(node('b','PENNY · MACBOOK'),
      node('span',feed?'BOARD CONNECTED · WORKER UNVERIFIED':'BOARD UNAVAILABLE'),
      node('small','Live rendering and current model execution are unverified by this board.'));
    const u=m?.usage?.penny;
    if(u?.schema==='penny-agent-usage/v1'&&u.role==='penny'&&
      u.source==='hermes-session-route'&&typeof u.model==='string'&&
      [u.input_tokens,u.output_tokens,u.api_calls,u.sampled_at,u.observed_at].every(x=>Number.isSafeInteger(x)&&x>=0)&&
      u.api_calls>0&&u.observed_at<=u.sampled_at&&now-u.sampled_at>=-2&&now-u.sampled_at<=45){
      box.append(node('small','Last measured session · '+u.model+' · IN '+
        u.input_tokens.toLocaleString()+' · OUT '+u.output_tokens.toLocaleString()));
    }
    target.append(box);
    const latest=pennyTruthV5Latest(feed);
    const outcome=node('div',null,'company-measure');
    outcome.append(node('b','LATEST ENDED BOARD RUN'),
      node('span',latest?latest.title:'Unavailable'),
      node('small',latest?pennyTruthV5Run(latest.last_run):'No verified ended run in this feed'));
    target.append(outcome);
    const owner=node('div',null,'company-measure');
    owner.append(node('b','FINAL QC · CHRIS'),node('span','OWNER APPROVAL NOT CONNECTED'));
    const requests=feed?.cards.filter(c=>c.input_requested);
    owner.append(node('small',requests?requests.length+' native input request(s) · owner destination unverified':
      'Native input request evidence unavailable'));
    if(requests?.length)owner.append(node('small',requests[Math.floor(now/8)%requests.length].title));
    target.append(owner);
  }
  // The existing dedicated memory renderer is intentionally preserved.
  pennyRenderMacMemory(feed?.mac_memory,now);
  if(typeof pennyOpsHideBusiness==='function')pennyOpsHideBusiness();
}
