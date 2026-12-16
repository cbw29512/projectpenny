import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const ctx=vm.createContext({console});
vm.runInContext(fs.readFileSync(new URL('../scripts/owner_dashboard_truth.js',import.meta.url),'utf8'),ctx);
const card={id:'garden',title:'Garden film',status:'blocked',assignee:'penny',
  claim:'none',receipt:'not_applicable',last_run:{id:1,ended_at:980,outcome:'timed_out',source:'outcome'}};
const feed={schema:'penny-native-cards/v4',sampled_at:1000,cards:[card]};
test('blocked timeout is attention, not progress',()=>{
  assert.ok(ctx.pennyTruthProject(feed,1000));
  assert.equal(ctx.pennyTruthLane(card),'attention');
  assert.match(ctx.pennyTruthDetail(card)[1],/timed out/);
});
test('running board claim is not verified active rendering',()=>{
  const c={...card,status:'running',claim:'recorded'};
  assert.equal(ctx.pennyTruthLane(c),'building');
  assert.match(ctx.pennyTruthDetail(c)[0],/worker unverified/);
  assert.match(ctx.pennyTruthDetail(c)[1],/timed out/);
});
test('stale, malformed, and duplicate feeds fail closed',()=>{
  assert.equal(ctx.pennyTruthProject(feed,1046),null);
  assert.equal(ctx.pennyTruthProject({...feed,cards:[card,card]},1000),null);
  assert.equal(ctx.pennyTruthProject({...feed,cards:[{...card,last_run:{...card.last_run,outcome:'raw secret'}}]},1000),null);
});
test('historical QC receipt is not owner approval',()=>{
  const c={...card,receipt:'pass',status:'done'};
  assert.equal(ctx.pennyTruthLane(c),'pass');
  assert.match(ctx.pennyTruthDetail(c)[2],/not current owner approval/);
});
