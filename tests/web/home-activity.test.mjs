import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {bindHomeActivity} from "../../website/assets/home-activity.mjs";

function fixture(live="true"){
  let now=1000000,calls=0,callback=null;
  const node=()=>({textContent:"",events:{},addEventListener(k,f){this.events[k]=f;},
    removeEventListener(k){delete this.events[k];}});
  const nodes={"public-work-observation":{dataset:{live}},
    "public-work-label":node(),"public-work-stamp":node(),"public-work-refresh":node()};
  const document={...node(),visibilityState:"visible",getElementById:k=>nodes[k]};
  const window=node();
  const args={document,window,origin:"https://projectpenny.netlify.app",secure:true,
    clock:()=>now,schedule:f=>{callback=f;return 1;},unschedule:()=>{callback=null;},
    fetcher:async()=>{calls++;return new Response(JSON.stringify({
      sampled_at:Math.floor(now/1000),activity:"working"}),
      {status:200,headers:{"Content-Type":"application/json"}});}};
  return {args,nodes,document,window,calls:()=>calls,advance:ms=>{now+=ms;callback?.();}};
}
test("homepage defaults off and refuses unapproved origins",()=>{
  const f=fixture("false");assert.equal(bindHomeActivity(f.args),null);
  const g=fixture();assert.throws(()=>bindHomeActivity({...g.args,origin:"https://other.invalid"}));
  const html=readFileSync(new URL("../../website/index.html",import.meta.url),"utf8");
  assert.match(html,/id="public-work-observation" data-live="false"/);
  assert.equal(g.calls(),0);
});
test("manual observation expires without network polling and survives navigation",async()=>{
  const f=fixture();bindHomeActivity(f.args);
  const label=f.nodes["public-work-label"],button=f.nodes["public-work-refresh"];
  assert.equal(f.calls(),0);
  await button.events.click();
  assert.equal(label.textContent,"Last observed: Working");
  assert.equal(button.disabled,true);
  f.advance(60000);assert.equal(button.disabled,false);
  f.advance(60000);assert.equal(label.textContent,"No recent activity observation.");
  assert.equal(f.calls(),1);
  f.window.events.pagehide();assert.equal(button.events.click,undefined);
  f.window.events.pageshow();assert.equal(typeof button.events.click,"function");
  assert.equal(f.calls(),1);
});
