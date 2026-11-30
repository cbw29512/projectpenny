import {runtimeFingerprint} from "./config-pin.mjs";
// Candidate function composition; not in the deployed functions directory.
import {loadRuntime} from "./config.mjs";
import {createScopedQuery} from "./scoped-query.mjs";
import {createGateway} from "../gateway/handler.mjs";
import {createVerifier} from "../gateway/auth.mjs";
import {createRepository} from "../gateway/repository.mjs";
import {createLimiter} from "../gateway/limiter.mjs";
import {reply} from "../gateway/response.mjs";
import {createCommunityHandler} from "../community/handler.mjs";
import {createCommunityRepository} from "../community/repository.mjs";

const COMMUNITY_ROUTES=new Set(["/api/v1/suggestions",
  "/api/v1/bridge/community/claim","/api/v1/bridge/community/ack"]);

export function createRuntimeHandler({env,Pool}) {
  let handler, community, pinnedConfig;
  return async request=>{
    try {
      const c=loadRuntime(env);
      if(c===null) return reply(503,{status:"paused"},60);
      const isCommunity=COMMUNITY_ROUTES.has(new URL(request.url).pathname);
      // Independent feature gate, checked on every request including warm runtimes.
      if(isCommunity&&env.PENNY_COMMUNITY_ENABLED!=="true")
        return reply(503,{status:"paused"},60);
      const fingerprint=runtimeFingerprint(c);
      if(handler && fingerprint!==pinnedConfig) throw new Error("runtime configuration changed");
      if(!handler) {
        if(typeof Pool!=="function") throw new Error("database driver unavailable");
        const options=scope=>({connectionString:c.urls[scope],
          ssl:{rejectUnauthorized:true},max:1,
          connectionTimeoutMillis:5000,idleTimeoutMillis:5000,
          statement_timeout:5000,query_timeout:6000});
        const member=new Pool(options("member")),bridge=new Pool(options("bridge"));
        for(const pool of [member,bridge])
          pool.on("error",()=>console.error("Scoped pool idle connection failed"));
        const queries={memberQuery:createScopedQuery(member,c.roles.member),
          bridgeQuery:createScopedQuery(bridge,c.roles.bridge)};
        const verify=createVerifier(c),limiter=createLimiter(queries);
        handler=createGateway({origin:c.origin,enabled:true,
          verify,repository:createRepository(queries),limiter});
        community=createCommunityHandler({origin:c.origin,enabled:true,
          verify,repository:createCommunityRepository(queries),limiter});
        pinnedConfig=fingerprint;
      }
      return await (isCommunity?community:handler)(request);
    } catch {
      console.error("Private beta runtime unavailable");
      return reply(503,{status:"unavailable"},60);
    }
  };
}
