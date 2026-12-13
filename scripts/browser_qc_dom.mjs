// Bounded DOM interaction using an isolated JavaScript world.
// No product-side test scripts, arbitrary model commands or public debug port.
export function expression(spec){
  if(!spec || !Array.isArray(spec.inputs)||!Array.isArray(spec.outputs)
    ||spec.inputs.length>32||spec.outputs.length>32) throw new Error('Invalid case');
  const id=x=>typeof x==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,79}$/.test(x);
  if(!id(spec.button)||!id(spec.error)||!spec.inputs.every(r=>id(r.id)&&
      typeof r.value==='string'&&r.value.length<=80)
    ||!spec.outputs.every(id)) throw new Error('Invalid DOM mapping');
  const ids=[...spec.inputs.map(r=>r.id),...spec.outputs,spec.button,spec.error];
  if(new Set(ids).size!==ids.length) throw new Error('Duplicate control');
  return '(() => {'+
    'const spec='+JSON.stringify(spec)+';'+
    'const get=id=>{const nodes=document.querySelectorAll("#"+CSS.escape(id));'+
    'if(nodes.length!==1)throw Error("Missing/duplicate control");return nodes[0];};'+
    'for(const row of spec.inputs){const el=get(row.id);'+
    'if(!(el instanceof HTMLInputElement)||el.disabled)throw Error("Input unavailable");'+
    'el.value=row.value;el.dispatchEvent(new Event("input",{bubbles:true}));'+
    'el.dispatchEvent(new Event("change",{bubbles:true}));}'+
    'const btn=get(spec.button);if(btn.disabled||!btn.getClientRects().length)throw Error("Button unavailable");'+
    'btn.click();'+
    'const read=id=>{const el=get(id);const st=getComputedStyle(el);'+
    'const visible=!!el.getClientRects().length&&st.visibility==="visible"&&st.display!=="none";'+
    'const text=el.innerText.trim();if(text.length>200)throw Error("Output too long");'+
    'return {visible,text};};'+
    'return {outputs:Object.fromEntries(spec.outputs.map(id=>[id,read(id)])),error:read(spec.error)};'+
    '})()';
}

// Both numeric and layout checks use the same exact document and isolated world.
export async function withPage(pipe,html,check,{viewport}={}){
  const {targetId}=await pipe.call('Target.createTarget',{url:'about:blank'});
  try{
    const {sessionId}=await pipe.call('Target.attachToTarget',{targetId,flatten:true});
    const call=(method,params={})=>pipe.call(method,params,sessionId);
    if(viewport)await call('Emulation.setDeviceMetricsOverride',viewport);
    const url='data:text/html;base64,'+html.toString('base64');
    const nav=await call('Page.navigate',{url});
    if(nav.errorText)throw new Error('Navigation failed');
    let contextId;
    for(let attempt=0;attempt<60;attempt++){
      const frame=(await call('Page.getFrameTree')).frameTree.frame;
      if(frame.url===url){
        const world=await call('Page.createIsolatedWorld',{frameId:frame.id,worldName:'penny-qc'});
        const ready=await call('Runtime.evaluate',{contextId:world.executionContextId,
          expression:'document.readyState',returnByValue:true});
        if(ready.result?.value==='complete'){contextId=world.executionContextId;break;}
      }
      await new Promise(r=>setTimeout(r,100));
    }
    if(contextId===undefined)throw new Error('Candidate document did not finish loading');
    const evaluate=async expression=>{
      const answer=await call('Runtime.evaluate',{contextId,expression,returnByValue:true});
      if(answer.exceptionDetails||!Object.hasOwn(answer.result??{},'value'))
        throw new Error('DOM interaction failed');
      return answer.result.value;
    };
    const result=await check(call,evaluate);
    if((await call('Page.getFrameTree')).frameTree.frame.url!==url)
      throw new Error('Unexpected navigation');
    return result;
  }finally{await pipe.call('Target.closeTarget',{targetId});}
}

export async function runCases(pipe,html,cases){
  try {
    const results=[];
    for(const spec of cases){
      const observed=await withPage(pipe,html,(_,evaluate)=>evaluate(expression(spec)));
      results.push({case:spec.case,...observed});
    }
    return results;
  }catch(e){console.error('Browser interaction:',e.message);throw e;}
}
