import test from "node:test";
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {createSuggestionClient} from "../../website/assets/community-suggestions.mjs";
const token="v1.abc.def";
test("closed by default; lost receipt retries exact suggestion",async()=>{
  const calls=[],id=randomUUID();
  const fetcher=async(path,opts)=>{
    calls.push([path,opts]);
    if(calls.length===1)throw Error("lost response");
    return new Response(JSON.stringify({status:"accepted",id,replayed:true}),
      {status:202,headers:{"Content-Type":"application/json"}});
  };
  assert.throws(()=>createSuggestionClient({fetcher,uuid:randomUUID}));
  const c=createSuggestionClient({enabled:true,fetcher,uuid:randomUUID});
  assert.equal(c.signIn(token),true);
  assert.equal((await c.submit("Make coding stickers")).status,"uncertain");
  await c.submit("Different idea");
  assert.equal(calls.length,1);
  assert.equal((await c.submit("Make coding stickers")).id,id);
  assert.equal(calls[0][1].body,calls[1][1].body);
  assert.equal(calls[0][0],"/api/v1/suggestions");
  assert.equal(calls[0][1].headers.Authorization,"Bearer "+token);
  assert.equal(calls[0][1].redirect,"error");
  assert.equal(c.next(),true);
  c.signOut();assert.equal(c.snapshot().signedIn,false);
});
test("invalid text and untrusted receipts cannot become accepted",async()=>{
  let calls=0;
  const c=createSuggestionClient({enabled:true,uuid:randomUUID,
    fetcher:async()=>{calls++;return new Response(JSON.stringify({
      status:"accepted",id:randomUUID(),replayed:false,extra:"private"}),
      {status:202,headers:{"Content-Type":"application/json"}});}});
  c.signIn(token);
  await c.submit("Café");await c.submit(" ");await c.submit("a".repeat(501));
  assert.equal(calls,0);
  assert.equal((await c.submit("Valid idea")).status,"uncertain");
  assert.equal(c.next(),false);
});
