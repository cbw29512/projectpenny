// Scoped real-browser checks. Not a complete WCAG or visual quality audit.
import {withPage} from './browser_qc_dom.mjs';
export const VIEWPORTS=Object.freeze([
  Object.freeze({width:360,height:800,mobile:true,deviceScaleFactor:1}),
  Object.freeze({width:1280,height:800,mobile:false,deviceScaleFactor:1})
]);
export function controls(spec){
  if(!spec||!Array.isArray(spec.inputs)||!Array.isArray(spec.outputs)
     ||spec.inputs.length<1||spec.inputs.length>32||spec.outputs.length>32)
    throw Error('Missing bounded control mapping');
  const interactive=[...spec.inputs.map(r=>r.id),spec.button];
  const ids=[...interactive,...spec.outputs];
  if(ids.some(x=>typeof x!=='string'||!/^[A-Za-z][A-Za-z0-9_-]{0,79}$/.test(x))
      ||new Set(ids).size!==ids.length)throw Error('Invalid layout control identity');
  return {interactive,ids};
}

export function geometryExpression(ids){
  return '(() => {const ids='+JSON.stringify(ids)+';'+
    'const root=document.documentElement;return {width:root.clientWidth,innerWidth:window.innerWidth,'+
    'scrollWidth:root.scrollWidth,visualWidth:window.visualViewport.width,'+
    'rows:ids.map(id=>{const all=document.querySelectorAll("#"+CSS.escape(id));'+
    'if(all.length!==1)throw Error("Control identity differs");const el=all[0];'+
    'const r=el.getBoundingClientRect();const s=getComputedStyle(el);'+
    'return {id,left:r.left,right:r.right,width:r.width,height:r.height,'+
    'visible:el.getClientRects().length>0&&s.visibility==="visible"&&s.display!=="none"};})};})()';
}

export function assess(viewport,mapping,geometry,names,focus){
  const findings=[];
  if(!geometry||!Number.isFinite(geometry.width)||!Number.isFinite(geometry.innerWidth)||!Number.isFinite(geometry.scrollWidth)
    ||!Number.isFinite(geometry.visualWidth)||!Array.isArray(geometry.rows)
    ||geometry.rows.length!==mapping.ids.length)
    throw Error('Malformed geometry observation');
  // Desktop classic scrollbars consume client width, not layout viewport width.
  const scrollbar=viewport.mobile?2:24;
  if(Math.abs(geometry.innerWidth-viewport.width)>2||geometry.width>viewport.width+2
     ||geometry.width<viewport.width-scrollbar
     ||Math.abs(geometry.visualWidth-geometry.width)>2)
    findings.push({code:'viewport-width-mismatch'});
  if(geometry.scrollWidth>geometry.width+1)findings.push({code:'horizontal-overflow'});
  for(const [i,row] of geometry.rows.entries()){
    if(row.id!==mapping.ids[i]||![row.left,row.right,row.width,row.height].every(Number.isFinite)
       ||typeof row.visible!=='boolean')throw Error('Foreign geometry observation');
    if(!row.visible||row.width<=0||row.height<=0)
      findings.push({id:row.id,code:'invisible-control'});
    else if(row.left< -1||row.right>geometry.width+1)
      findings.push({id:row.id,code:'control-outside-width'});
  }
  for(const id of mapping.interactive){
    const ax=names[id];
    if(!ax||typeof ax.name!=='string'||!ax.name.trim())
      findings.push({id,code:'missing-accessible-name'});
    if(!focus.includes(id))findings.push({id,code:'not-keyboard-reached'});
  }
  return {viewport,geometry,names,focus,findings,status:findings.length?'failed':'passed'};
}

async function accessibleNames(call,interactive){
  const names={};
  const {root}=await call('DOM.getDocument',{depth:0});
  for(const id of interactive){
    const {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'#'+id});
    if(!nodeId)throw Error('Missing mapped accessibility control');
    const {nodes}=await call('Accessibility.getPartialAXTree',{nodeId,fetchRelatives:false});
    const node=nodes[0];
    names[id]={name:node?.ignored?'':String(node?.name?.value??'').slice(0,200),
      role:String(node?.role?.value??'').slice(0,80)};
  }
  return names;
}

export async function runLayout(pipe,html,spec){
  try{
    const mapping=controls(spec);
    const reports=[];
    for(const viewport of VIEWPORTS){
      reports.push(await withPage(pipe,html,async(call,evaluate)=>{
        // Measure initial layout without altering the candidate DOM.
        const geometry=await evaluate(geometryExpression(mapping.ids));
        const names=await accessibleNames(call,mapping.interactive);
        await call('Page.bringToFront');
        const focus=[];
        for(let i=0;i<Math.min(64,mapping.interactive.length*3+6);i++){
          const key={key:'Tab',code:'Tab',windowsVirtualKeyCode:9,nativeVirtualKeyCode:9};
          await call('Input.dispatchKeyEvent',{...key,type:'rawKeyDown'});
          await call('Input.dispatchKeyEvent',{...key,type:'keyUp'});
          focus.push(await evaluate('document.activeElement?.id || ""'));
          if(mapping.interactive.every(id=>focus.includes(id)))break;
        }
        return assess(viewport,mapping,geometry,names,focus);
      },{viewport}));
    }
    return reports;
  }catch(e){console.error('Browser layout inspection:',e.message);throw e;}
}
