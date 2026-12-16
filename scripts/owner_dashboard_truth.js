// Owner-led dashboard: board records are not proof of worker or render activity.
const pennyTruthCodes=new Set(['completed','blocked','timed_out','crashed','spawn_failed',
  'changes_requested','review_requested','released','reclaimed','failed','cancelled','canceled','interrupted']);
const pennyTruthClaims=new Set(['none','recorded','inconsistent','unknown']);
const pennyTruthInt=x=>Number.isSafeInteger(x)&&x>0;
function pennyTruthProject(feed,now){
  try{
    if(feed?.schema!=='penny-native-cards/v4'||!pennyTruthInt(feed.sampled_at)||
       now-feed.sampled_at < -2||now-feed.sampled_at>45||
       !Array.isArray(feed.cards)||feed.cards.length>200)return null;
    const seen=new Set();
    for(const c of feed.cards){
      if(!c||typeof c.id!=='string'||!c.id||seen.has(c.id)||
        typeof c.title!=='string'||typeof c.status!=='string'||c.status==='archived'||
        (c.assignee!==null&&typeof c.assignee!=='string')||
        !pennyTruthClaims.has(c.claim))return null;
      seen.add(c.id);
      const r=c.last_run;
      if(r!==null&&(!r||!pennyTruthInt(r.id)||!pennyTruthInt(r.ended_at)||
        r.ended_at>feed.sampled_at||!(
          (pennyTruthCodes.has(r.outcome)&&['outcome','status'].includes(r.source))||
          (r.outcome==='unknown'&&r.source==='unknown'))))return null;
    }
    return feed;
  }catch(err){console.warn('Penny board projection refused');return null;}
}
function pennyTruthLane(c){
  if(c.status==='blocked'||c.status==='triage'||c.claim==='inconsistent')return 'attention';
  if(c.status==='running'||c.claim==='recorded')return 'building';
  if(['ready','todo','scheduled'].includes(c.status))return 'queue';
  if(c.status==='review')return 'review';
  if(['done','completed'].includes(c.status))return 'pass';
  if(['rework','changes_requested'].includes(c.status))return 'rework';
  return 'attention';
}
function pennyTruthDetail(c){
  const labels={none:'No recorded claim',recorded:'Claim recorded · worker unverified',
    inconsistent:'Inconsistent claim · investigate',unknown:'Claim evidence unavailable'};
  const ended=c.last_run;
  return [c.status+' · '+labels[c.claim],
    ended?'Last ended run #'+ended.id+' · '+ended.outcome.replaceAll('_',' ')+
      ' · '+new Date(ended.ended_at*1000).toLocaleString():'Last ended run unavailable',
    c.receipt==='pass'?'Historical QC receipt · not current owner approval':null].filter(Boolean);
}
function renderPennyCards(feed){
  const root=document.getElementById('penny-flex-floor');
  if(!root)return;
  const make=(tag,cls,content)=>{
    const e=document.createElement(tag);e.className=cls;
    if(content!==undefined)e.textContent=String(content);return e;
  };
  const now=Math.floor(Date.now()/1000);
  const valid=pennyTruthProject(feed,now);
  const lanes=[['queue','QUEUE'],['building','CLAIM / UNVERIFIED'],['review','REVIEW RECORDED'],
    ['rework','REWORK RECORDED'],['pass','DONE · NOT APPROVAL'],['attention','BLOCKED / ATTENTION']];
  const fragment=document.createDocumentFragment();
  const heading=make('header','penny-flex-header');
  heading.append(make('strong','','PENNY · NATIVE BUSINESS BOARD'),
    make('small','',valid?'Sampled '+new Date(valid.sampled_at*1000).toLocaleTimeString():
      'Board data unavailable or stale · no live status'));
  fragment.append(heading);
  const grid=make('div','penny-flex-grid');
  for(const [key,label] of lanes){
    const lane=make('section','penny-flex-lane');lane.dataset.lane=key;
    const rows=valid?valid.cards.filter(c=>pennyTruthLane(c)===key):[];
    const head=make('header','penny-flex-heading');
    head.append(make('strong','',label),make('span','',valid?rows.length:'—'));lane.append(head);
    if(!valid)lane.append(make('small','penny-flex-empty','Unavailable'));
    else if(!rows.length)lane.append(make('small','penny-flex-empty','No board records'));
    else{
      const pages=Math.ceil(rows.length/2),page=Math.floor(now/8)%pages;
      for(const c of rows.slice(page*2,page*2+2)){
        const item=make('article','penny-flex-card');
        item.append(make('strong','penny-flex-name',c.title));
        for(const detail of pennyTruthDetail(c))item.append(make('small','',detail));
        lane.append(item);
      }
      if(pages>1)lane.append(make('small','penny-flex-page','Page '+(page+1)+' / '+pages));
    }
    grid.append(lane);
  }
  fragment.append(grid);root.replaceChildren(fragment);
}
function renderCompanyMetrics(m){
  // The MacBook business board is a narrow source, not a full production monitor.
  const feed=pennyTruthProject(m?.production_cards,Math.floor(Date.now()/1000));
  renderPennyCards(feed);
  const target=el('company-measurements');
  if(!target)return;
  target.replaceChildren();
  const box=node('div',null,'company-measure');
  box.append(node('b','PENNY · MACBOOK'),
    node('span',feed?'BOARD CONNECTED · WORKER UNVERIFIED':'BOARD UNAVAILABLE'),
    node('small','Live rendering and model execution are not verified by this feed.'));
  target.append(box);
  const owner=node('div',null,'company-measure');
  owner.append(node('b','FINAL QUALITY CONTROL · CHRIS'),
    node('span','OWNER APPROVAL NOT CONNECTED'),
    node('small','Board completion and old automated receipts are not owner acceptance.'));
  target.append(owner);
}
