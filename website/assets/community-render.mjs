import {createSuggestionClient} from "./community-suggestions.mjs";
const ORIGIN="https://projectpenny.netlify.app";

export function bindCommunity({document,window,origin,secure,fetcher,uuid}){
  const get=id=>document.getElementById(id);
  const root=get("community-intake");
  if(root?.dataset.live!=="true")return null;
  if(origin!==ORIGIN||secure!==true)throw Error("Approved HTTPS origin required");
  const auth=get("community-auth"),token=get("community-token"),
    signIn=get("community-sign-in"),signOut=get("community-sign-out"),
    idea=get("community-idea"),send=get("community-submit"),
    next=get("community-next"),notice=get("idea-notice");
  if(![auth,token,signIn,signOut,idea,send,next,notice].every(Boolean))
    throw Error("Missing community controls");
  const client=createSuggestionClient({enabled:true,fetcher,uuid});
  function render(){
    const s=client.snapshot();
    token.disabled=s.signedIn||s.busy;signIn.disabled=token.disabled;
    signOut.disabled=!s.signedIn;
    idea.disabled=!s.signedIn||s.busy||s.hasDraft;
    send.disabled=!s.signedIn||s.busy||s.status==="accepted"||
      !idea.value.trim()||!/^[ -~]+$/.test(idea.value)||idea.value.length>500;
    next.disabled=s.busy||s.status!=="accepted";
    notice.textContent=s.status==="accepted"?
      "Suggestion received by the mailbox. Review and scheduling are separate.":
      s.status==="uncertain"?"Receipt unavailable. Retry the exact suggestion.":
      s.busy?"Submitting suggestion…":
      s.signedIn?"Submit a suggestion for review (plain ASCII, up to 500 characters).":
      "Use an invitation credential to submit a suggestion.";
  }
  function clear(){client.signOut();token.value="";idea.value="";render();}
  signIn.addEventListener("click",()=>{client.signIn(token.value);token.value="";render();});
  signOut.addEventListener("click",clear);
  idea.addEventListener("input",render);
  send.addEventListener("click",async()=>{const pending=client.submit(idea.value);render();
    await pending;render();});
  next.addEventListener("click",()=>{if(client.next())idea.value="";render();});
  window.addEventListener("pagehide",clear);
  auth.hidden=false;next.hidden=false;render();
  return client;
}
try{
  if(typeof document!=="undefined")bindCommunity({document,window,origin:location.origin,
    secure:globalThis.isSecureContext,fetcher:(path,opts)=>fetch(path,opts),
    uuid:()=>crypto.randomUUID()});
}catch{console.error("Community submission unavailable.");}
