import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
// Qualified Python builds the exact replacement and passes it as stdin.
const code=fs.readFileSync(0,'utf8');
class Element{
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.style={};
    this.clientWidth=900;this.clientHeight=352;this.className='';this.textContent='';}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
}
function nodes(e,cls){return [...(e.className===cls?[e]:[]),...e.children.flatMap(c=>nodes(c,cls))];}
const now=1000;
function screen(width=900,height=352){
  const root=new Element('root');
  let seconds=now;
  const ctx=vm.createContext({Date:class extends Date{static now(){return seconds*1000;}},
    document:{getElementById:()=>root,createDocumentFragment:()=>new Element('fragment'),
      createElement(tag){const e=new Element(tag);e.clientWidth=width;e.clientHeight=height;return e;}}});
  vm.runInContext(code,ctx);
  return (cards,t=now,sampled=t)=>{
    seconds=t;
    ctx.renderPennyCards({schema:'penny-native-cards/v4',sampled_at:sampled,cards});
    return root;
  };
}
const held=(i)=>({id:'t_'+i,title:'Project '+i,status:'blocked',assignee:'penny',
  admission:'policy_missing',input_requested:false,receipt:'not_applicable'});
test('all 24 held cards fit at sufficient dimensions, exact count and no fabricated active status',()=>{
  const rows=Array.from({length:24},(_,i)=>held(i));
  rows.push({...held(25),status:'done',receipt:'pass',admission:'not_applicable'});
  const root=screen()(rows);
  assert.equal(nodes(root,'penny-live-queue-card').length,24);
  assert.match(nodes(root,'penny-flex-page')[0].textContent,/1–24 of 24/);
  const lanes=nodes(root,'penny-flex-lane');
  assert.equal(lanes.find(e=>e.dataset.lane==='pass').children[0].children[1].textContent,'1');
});
test('smaller floor rotates all queue cards and typed input remains attention',()=>{
  const rows=Array.from({length:24},(_,i)=>held(i));
  rows.push({...held(99),input_requested:true});
  const seen=new Set(),render=screen(400,176);
  // A slow poll must not skip a page; each actual repaint advances once.
  for(let t=1000;t<1060;t+=15){
    const root=render(rows,t);
    for(const e of nodes(root,'penny-live-queue-card'))seen.add(e.dataset.taskKey);
    assert.equal(nodes(root,'penny-flex-lane').find(e=>e.dataset.lane==='attention').children[0].children[1].textContent,'1');
  }
  assert.equal(seen.size,24);
});
test('stale feed renders no queue; delayed sample marked honestly',()=>{
  const stale=screen()([held(1)],1000,954);
  assert.equal(nodes(stale,'penny-live-queue-card').length,0);
  const delayed=screen()([held(1)],1000,980);
  assert.match(nodes(delayed,'penny-flex-header')[0].children[1].textContent,/DELAYED · 20s old/);
});
