import test from "node:test";
import assert from "node:assert/strict";
import {createHmac,randomUUID} from "node:crypto";
import {createRuntimeHandler} from "../../netlify/runtime/gateway.mjs";

const origin="https://penny.example",owner=randomUUID(),id=randomUUID(),key=randomUUID();
const fence=randomUUID(),memberKey="ab".repeat(32),bridgeKey="cd".repeat(32);
const env={CONTEXT:"production",PENNY_GATEWAY_ENABLED:"true",
  PENNY_COMMUNITY_ENABLED:"true",PENNY_ORIGIN:origin,
  PENNY_MEMBER_DB_ROLE:"penny_member",PENNY_BRIDGE_DB_ROLE:"penny_bridge",
  PENNY_MEMBER_DB_URL:"postgres://penny_member:synthetic@db.example/penny",
  PENNY_BRIDGE_DB_URL:"postgres://penny_bridge:synthetic@db.example/penny",
  PENNY_MEMBER_KEY_HEX:memberKey,PENNY_BRIDGE_KEY_HEX:bridgeKey};

function request(path,body,scope="member"){
  const t=Math.floor(Date.now()/1000);
  const payload=Buffer.from(JSON.stringify({aud:scope,
    sub:scope==="member"?owner:"nucbox-bridge",iat:t,exp:t+300})).toString("base64url");
  const sig=createHmac("sha256",Buffer.from(scope==="member"?memberKey:bridgeKey,"hex"))
    .update("penny-beta-v1."+payload).digest("base64url");
  return new Request(origin+path,{method:"POST",headers:{
    Authorization:"Bearer v1."+payload+"."+sig,"Content-Type":"application/json"},
    body:JSON.stringify(body)});
}
function fixture(overrides={}){
  const calls=[],pools=[],config={...env,...overrides};
  class Pool{
    constructor(options){this.options=options;pools.push(this);}
    on(){}
    async connect(){
      const role=new URL(this.options.connectionString).username;
      return {release(){},query:async(s,a)=>{
        calls.push({role,s,a});
        if(s.includes("current_user"))return {rows:[{role,login:role,unsafe:false}]};
        if(s.includes("mailbox_allow_"))return {rows:[{ok:true}]};
        if(s.includes("community_mailbox_submit"))return {rows:[{status:"accepted",suggestion_id:id,replayed:false}]};
        if(s.includes("community_mailbox_claim")){
          const now=Date.now();
          return {rows:[{suggestion_id:id,owner_id:owner,request_key:key,fence,
            body:"Coding stickers",expires_at:new Date(now+600000),lease_until:new Date(now+300000)}]};
        }
        if(s.includes("community_mailbox_ack"))return {rows:[{ok:true}]};
        if(s.includes("mailbox_submit"))return {rows:[{status:"accepted",question_id:id,replayed:false}]};
        throw Error("Unexpected query");
      }};
    }
  }
  return {config,calls,pools,handler:createRuntimeHandler({env:config,Pool})};
}
const submit=()=>request("/api/v1/suggestions",{key,text:"Coding stickers"});
test("suggestions independently closed without opening pools",async()=>{
  for(const overrides of [{PENNY_COMMUNITY_ENABLED:undefined},
    {PENNY_GATEWAY_ENABLED:"false"},{CONTEXT:"deploy-preview"}]){
    const f=fixture(overrides);
    assert.equal((await f.handler(submit())).status,503);
    assert.equal(f.pools.length,0);
  }
});
test("community uses same scoped pools, shared throttle and separate route",async()=>{
  const f=fixture();
  const response=await f.handler(submit());
  assert.equal(response.status,202);
  assert.deepEqual(await response.json(),{status:"accepted",id,replayed:false});
  assert.equal(f.calls.length,4);
  assert.ok(f.calls.every(c=>c.role==="penny_member"));
  assert.deepEqual(f.calls[1].a,[owner,"submit"]);
  assert.deepEqual(f.calls[3].a,[owner,key,"Coding stickers"]);
  const path="/api/v1/bridge/community/";
  assert.equal((await f.handler(request(path+"claim",{}))).status,401);
  assert.equal(f.calls.length,4);
  const claim=await f.handler(request(path+"claim",{},"bridge"));
  assert.equal(claim.status,200);
  assert.equal((await claim.json()).fence,fence);
  assert.equal((await f.handler(request(path+"ack",{id,fence},"bridge"))).status,200);
  assert.ok(f.calls.slice(4).every(c=>c.role==="penny_bridge"));
  assert.deepEqual(f.calls[5].a,["claim"]);
  assert.deepEqual(f.calls[9].a,["ack"]);
  assert.equal(f.pools.length,2);
  assert.ok(f.pools.every(p=>p.options.ssl.rejectUnauthorized));
  f.config.PENNY_COMMUNITY_ENABLED="false";
  const before=f.calls.length;
  assert.equal((await f.handler(submit())).status,503);
  assert.equal(f.calls.length,before);
  // Community pause must not disable the independently reviewed question route.
  assert.equal((await f.handler(request("/api/v1/questions",{key,text:"Hello"}))).status,202);
  f.config.PENNY_COMMUNITY_ENABLED="true";
  f.config.PENNY_MEMBER_KEY_HEX="ef".repeat(32);
  assert.equal((await f.handler(submit())).status,503);
});
