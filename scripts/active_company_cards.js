// Existing Operations dashboard: one native task identity across six lanes.
// A native completion is not an independent QC PASS; receipts are a separate feed.
function renderPennyCards(feed){
  const root=document.getElementById('penny-flex-floor');
  if(!root)return;
  const make=(tag,cls,text)=>{
    const e=document.createElement(tag);
    e.className=cls;
    if(text!==undefined)e.textContent=String(text);
    return e;
  };
  const lanes=[
    ['queue','QUEUE'],['building','IN PROGRESS'],['review','QC REVIEW'],
    ['rework','FAIL / REWORK'],['pass','PASS'],['attention','BLOCKED / ATTENTION']
  ];
  const now=Math.floor(Date.now()/1000);
  const valid=feed?.schema==='penny-native-cards/v1'&&
    Number.isSafeInteger(feed.sampled_at)&&now-feed.sampled_at>=-2&&now-feed.sampled_at<=45&&
    Array.isArray(feed.cards)&&feed.cards.length<=200;
  const buckets=Object.fromEntries(lanes.map(([key])=>[key,[]]));
  const seen=new Set();
  let live=Boolean(valid);
  if(live)for(const row of feed.cards){
    if(!row||typeof row.id!=='string'||typeof row.title!=='string'||
       typeof row.status!=='string'||seen.has(row.id)){
      live=false;break;
    }
    seen.add(row.id);
    const status=row.status;
    let lane='attention';
    if(['todo','triage','ready','scheduled'].includes(status))lane='queue';
    if(status==='running')lane=row.assignee==='qc'?'review':'building';
    if(status==='review')lane='review';
    if(['changes_requested','rework'].includes(status))lane='rework';
    // "done" is intentionally attention until the exact receipt is connected.
    buckets[lane].push(row);
  }
  const fragment=document.createDocumentFragment();
  const title=make('header','penny-flex-header');
  title.append(make('strong','','PRODUCTION FLOOR'),
    make('small','',live?feed.cards.length+' native cards · '+new Date(feed.sampled_at*1000).toLocaleTimeString():'Native task feed unavailable'));
  fragment.append(title);
  const grid=make('div','penny-flex-grid');
  for(const [key,label] of lanes){
    const lane=make('section','penny-flex-lane');
    lane.dataset.lane=key;
    const rows=buckets[key];
    const head=make('header','penny-flex-heading');
    head.append(make('strong','',label),make('span','',live?(key==='pass'?'—':rows.length):'—'));
    lane.append(head);
    if(!live)lane.append(make('small','penny-flex-empty','Unavailable'));
    else if(key==='pass')lane.append(make('small','penny-flex-empty','Verified per-card receipts not connected'));
    else if(!rows.length)lane.append(make('small','penny-flex-empty','No assignments'));
    else{
      // Rotate overflow in fixed-size columns; never hide a card permanently.
      const capacity=2,pages=Math.ceil(rows.length/capacity),page=Math.floor(now/8)%pages;
      for(const row of rows.slice(page*capacity,(page+1)*capacity)){
        const item=make('article','penny-flex-card');
        item.dataset.taskKey=JSON.stringify(['penny-business',row.id]);
        const detail=['done','completed'].includes(row.status)?'Done · QC not verified':
          ['rework','changes_requested'].includes(row.status)?'Rework · verdict not verified':
          (row.assignee??'Unassigned')+' · '+row.status;
        item.append(make('strong','penny-flex-name',row.title),
          make('small','',detail),make('small','',row.id));
        lane.append(item);
      }
      if(pages>1)lane.append(make('small','penny-flex-page','Page '+(page+1)+' / '+pages));
    }
    grid.append(lane);
  }
  fragment.append(grid);
  root.replaceChildren(fragment);
}
