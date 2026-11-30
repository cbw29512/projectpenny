// Invitation-only suggestion client. Existing server owns identity and quotas.
// No local storage, model call, automatic retry, or arbitrary route.
import {isId} from "./beta-mailbox-state.mjs";
const PATH="/api/v1/suggestions";
const TOKEN=/^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;
export function createSuggestionClient({enabled=false,fetcher,uuid}={}){
  if(enabled!==true||typeof fetcher!=="function"||typeof uuid!=="function")
    throw Error("Suggestions disabled");
  let token=null,pending=null,busy=false,epoch=0,controller=null;
  const snapshot=()=>({signedIn:token!==null,busy,status:pending?.status??"idle",
    id:pending?.id??null,hasDraft:pending!==null});
  function clear(){
    epoch++;controller?.abort();token=null;pending=null;
  }
  function signIn(value){
    if(busy||pending||typeof value!=="string"||value.length>1017||!TOKEN.test(value))
      return false;
    clear();token=value;return true;
  }
  async function submit(text){
    if(!token||busy||typeof text!=="string"||text.length>500||
       !/^[ -~]+$/.test(text)||!text.trim())return snapshot();
    if(pending&&(pending.status==="accepted"||pending.text!==text))return snapshot();
    if(!pending){
      const key=uuid();
      if(!isId(key))return snapshot();
      pending={key,text,status:"draft",id:null};
    }
    busy=true;const generation=epoch;
    controller=new AbortController();
    const signal=controller.signal;
    const timer=setTimeout(()=>controller?.abort(),10000);
    try{
      const r=await fetcher(PATH,{method:"POST",credentials:"omit",
        cache:"no-store",redirect:"error",referrerPolicy:"no-referrer",
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json",
          Accept:"application/json"},body:JSON.stringify({key:pending.key,text}),signal});
      if(generation!==epoch||signal.aborted)return snapshot();
      if(!r.body||!/^application\/json(?:;|$)/i.test(r.headers.get("content-type")??""))
        throw Error("Invalid receipt");
      const reader=r.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});
      let size=0,raw="";
      try{
        while(true){
          const {done,value}=await reader.read();
          if(done)break;
          size+=value.byteLength;
          if(size>1024){void reader.cancel().catch(()=>{});throw Error("Receipt too large");}
          raw+=decoder.decode(value,{stream:true});
        }
        raw+=decoder.decode();
      }finally{reader.releaseLock();}
      if(generation!==epoch||signal.aborted)return snapshot();
      const data=JSON.parse(raw);
      if(r.status===202&&data?.status==="accepted"&&isId(data.id)&&
         typeof data.replayed==="boolean"&&Object.keys(data).length===3){
        pending={key:pending.key,text:null,status:"accepted",id:data.id};
      }else{
        // Even a subsequent refusal cannot resolve an earlier lost receipt.
        pending.status="uncertain";
      }
    }catch{
      if(generation===epoch&&pending)pending.status="uncertain";
    }finally{clearTimeout(timer);controller=null;busy=false;}
    return snapshot();
  }
  function next(){
    if(busy||pending?.status!=="accepted")return false;
    pending=null;return true;
  }
  return Object.freeze({signIn,signOut:clear,snapshot,submit,next});
}
