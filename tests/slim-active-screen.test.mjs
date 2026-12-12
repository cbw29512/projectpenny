import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const code=fs.readFileSync(new URL('../scripts/slim_active_company_screen.js',import.meta.url),'utf8');
const ctx=vm.createContext({});
vm.runInContext(code,ctx);
const now=1000;
const card=(id,title,status,assignee='penny')=>({id,title,status,assignee,admission:'not_applicable',receipt:'not_applicable',input_requested:false});
const data=()=>({schema:1,production_cards:{schema:'penny-native-cards/v3',sampled_at:now,cards:[
  card('p01','P01','running'),card('t_7ebe22d4','Owner live containment qualification','blocked'),
  card('t_c25152fe','Owner file-tool containment qualification','blocked'),card('other','Other','blocked')
]},usage:{research:{schema:'penny-agent-usage/v1',role:'research',model:'penny-research:9b-64k',
  source:'hermes-session-route',sampled_at:now,observed_at:now,input_tokens:1,output_tokens:2,api_calls:1}}});
test('only exact held canaries are excluded; no legacy research model',()=>{
  const v=ctx.pennyOpsProject(data(),now);
  assert.equal(v.maintenance,2);assert.equal(v.feed.cards.length,2);
  assert.equal(v.roles.penny.state,'ACTIVE');assert.equal(v.roles.research.usage,null);
  assert.equal(v.roles.qc.state,'NO ACTIVE BOARD TASK');assert.equal(v.reviews,null);
  const changed=data();changed.production_cards.cards[1].status='running';
  assert.equal(ctx.pennyOpsProject(changed,now).maintenance,1);
});
test('stale and duplicate task feeds never claim active',()=>{
  const d=data();d.production_cards.sampled_at=now-46;
  assert.equal(ctx.pennyOpsProject(d,now).roles.penny.state,'UNKNOWN');
  d.production_cards.sampled_at=now;d.production_cards.cards.push(d.production_cards.cards[0]);
  assert.equal(ctx.pennyOpsProject(d,now).feed,null);
});
test('verified product review counts and only local inspector usage',()=>{
  const d=data();d.product_reviews={schema:'penny-product-review-metrics/v2',
    scope:'protected-product-policy-records',sampled_at:now,tasks:2,validated_policies:1,
    unavailable_policies:1,candidate_attempts:2,verified_attempts:1,unverified_attempts:1,
    verdicts:{pass:1,fail:0,blocked:0},inspection_usage:{qc:{observations:1,input_tokens:11,output_tokens:12},
    'nucbox-qc':{observations:1,input_tokens:100,output_tokens:100}}};
  let v=ctx.pennyOpsProject(d,now);assert.equal(v.reviews.pass,1);assert.equal(v.reviews.usage.input_tokens,11);
  d.product_reviews.validated_policies=0;d.product_reviews.unavailable_policies=2;
  assert.equal(ctx.pennyOpsProject(d,now).reviews,null);
});

test('typed input requests exclude ordinary holds',()=>{
  const d=data();d.production_cards.cards[3].input_requested=true;
  let v=ctx.pennyOpsProject(d,now);assert.equal(v.inputRequests.length,1);
  assert.equal(v.inputRequests[0].id,'other');
  d.production_cards.cards[3].status='running';assert.equal(ctx.pennyOpsProject(d,now).feed,null);
});
