// Real browser state, gateway authentication, and disposable scoped SQL.
import {spawnSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {createHmac} from "node:crypto";
import {createCommunityHandler} from "../../netlify/community/handler.mjs";
import {createCommunityRepository} from "../../netlify/community/repository.mjs";
import {createVerifier} from "../../netlify/gateway/auth.mjs";
import {createLimiter} from "../../netlify/gateway/limiter.mjs";
import {createSuggestionClient} from "../../website/assets/community-suggestions.mjs";
const origin="https://fixture.netlify.app",memberKey=Buffer.alloc(32,109),bridgeKey=Buffer.alloc(32,98);
const statements=new Map([
  ["SELECT penny_mailbox.mailbox_allow_member($1::uuid,$2::text) AS ok",["member","member_limit"]],
  ["SELECT penny_mailbox.mailbox_allow_bridge($1::text) AS ok",["bridge","bridge_limit"]],
  ["SELECT * FROM penny_mailbox.community_mailbox_submit($1::uuid,$2::uuid,$3::text)",["member","community_submit"]],
  ["SELECT * FROM penny_mailbox.community_mailbox_claim()",["bridge","community_claim"]],
  ["SELECT penny_mailbox.community_mailbox_ack($1::uuid,$2::uuid) AS ok",["bridge","community_ack"]]
]);
function query(scope){
  return async(statement,args)=>{
    const entry=statements.get(statement);
    if(!entry||entry[0]!==scope)throw Error("Unexpected fixture statement");
    const result=spawnSync(process.env.PENNY_REHEARSAL_PYTHON,
      [fileURLToPath(new URL("./workshop_rehearsal_sql.py",import.meta.url))],
      {input:JSON.stringify({operation:entry[1],args}),encoding:"utf8",timeout:5000,maxBuffer:100000});
    if(result.status!==0||result.error)throw Error("Disposable SQL failed");
    return JSON.parse(result.stdout);
  };
}
function token(owner){
  const now=Math.floor(Date.now()/1000);
  const payload=Buffer.from(JSON.stringify({aud:"member",sub:owner,iat:now,exp:now+300})).toString("base64url");
  return "v1."+payload+"."+createHmac("sha256",memberKey).update("penny-beta-v1."+payload).digest("base64url");
}
try{
  const input=JSON.parse(readFileSync(0,"utf8"));
  const queries={memberQuery:query("member"),bridgeQuery:query("bridge")};
  const handler=createCommunityHandler({origin,enabled:true,verify:createVerifier({memberKey,bridgeKey}),
    limiter:createLimiter(queries),repository:createCommunityRepository(queries)});
  if(input.action==="browser"){
    const client=createSuggestionClient({enabled:true,uuid:()=>input.key,
      fetcher:(path,opts)=>handler(new Request(origin+path,opts))});
    if(!client.signIn(token(input.owner)))throw Error("Fixture sign-in refused");
    const submitted=await client.submit(input.text);
    client.signOut();
    process.stdout.write(JSON.stringify({submitted,cleared:client.snapshot()}));
  }else if(input.action==="bridge"){
    const response=await handler(new Request(origin+input.path,{method:"POST",
      headers:input.headers,body:input.body}));
    process.stdout.write(JSON.stringify({status:response.status,
      headers:Object.fromEntries(response.headers),body:await response.text()}));
  }else throw Error("Unknown fixture action");
}catch(e){
  console.error("Community rehearsal failed:",e.name);process.exitCode=1;
}
