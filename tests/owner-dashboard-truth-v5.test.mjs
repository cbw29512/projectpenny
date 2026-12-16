import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const target={items:[],replaceChildren(){this.items=[]},append(...items){this.items.push(...items)}};
const memoryCalls=[];
const ctx=vm.createContext({console,document:{getElementById:()=>null},
  el:()=>target,node:(tag,value)=>({tag,value,items:[],append(...items){this.items.push(...items)}}),
  pennyRenderMacMemory:(memory,now)=>memoryCalls.push({memory,now})});
vm.runInContext(fs.readFileSync(new URL('../scripts/owner_dashboard_truth_v5.js',import.meta.url),'utf8'),ctx);
const now=Math.floor(Date.now()/1000);
const memory={schema:'penny-mac-memory/v1',sampled_at:now,total_bytes:64*1024**3};
const card={id:'garden',title:'Garden film',status:'blocked',assignee:'penny',
  admission:'not_applicable',input_requested:false,receipt:'not_applicable',
  claim:'none',last_run:{id:1,ended_at:now-20,outcome:'timed_out',source:'outcome'}};
const feed={schema:'penny-native-cards/v5',sampled_at:now,cards:[card],mac_memory:memory};
test('v5 board timeout is explicit and retains memory data',()=>{
  assert.ok(ctx.pennyTruthV5Project(feed,now));
  assert.equal(ctx.pennyTruthV5Lane(card),'attention');
  assert.match(ctx.pennyTruthV5Detail(card).join(' '),/timed out/);
  assert.equal(ctx.pennyTruthV5Project(feed,now).mac_memory,memory);
});
test('new claim does not turn earlier failure into active rendering',()=>{
  const c={...card,status:'running',claim:'recorded'};
  assert.equal(ctx.pennyTruthV5Lane(c),'building');
  assert.match(ctx.pennyTruthV5Detail(c).join(' '),/worker unverified/);
  assert.match(ctx.pennyTruthV5Detail(c).join(' '),/timed out/);
});
test('stale and untrusted evidence refuses board claims',()=>{
  assert.equal(ctx.pennyTruthV5Project(feed,now+46),null);
  assert.equal(ctx.pennyTruthV5Project({...feed,cards:[card,card]},now),null);
  assert.equal(ctx.pennyTruthV5Project({...feed,cards:[{...card,receipt:'pass'}]},now),null);
});
test('metrics calls existing memory renderer and highlights latest ended run',()=>{
  ctx.renderCompanyMetrics({production_cards:feed});
  assert.equal(memoryCalls.at(-1).memory,memory);
  const serialized=JSON.stringify(target.items);
  assert.match(serialized,/Garden film/);
  assert.match(serialized,/timed out/);
  assert.match(serialized,/FINAL QC · CHRIS/);
  assert.doesNotMatch(serialized,/QC · MACBOOK|RESEARCH · NUCBOX/);
  ctx.renderCompanyMetrics({production_cards:{...feed,sampled_at:now-60}});
  assert.equal(memoryCalls.at(-1).memory,undefined);
  assert.match(JSON.stringify(target.items),/BOARD UNAVAILABLE/);
});
