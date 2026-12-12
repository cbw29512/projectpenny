import test from 'node:test';
import assert from 'node:assert/strict';
import {assess,controls,VIEWPORTS,runLayout} from '../scripts/browser_qc_layout.mjs';
const spec={inputs:[{id:'price'}],button:'go',outputs:['total']};
const mapping=controls(spec);
function fixture(width){
  return {width,innerWidth:width,scrollWidth:width,visualWidth:width,
    rows:mapping.ids.map(id=>({id,left:10,right:100,width:90,height:20,visible:true}))};
}
const names={price:{name:'Price',role:'spinbutton'},go:{name:'Calculate',role:'button'}};
test('responsive widths, accessible names and keyboard reachability',()=>{
  assert.equal(assess(VIEWPORTS[0],mapping,fixture(360),names,['price','go']).status,'passed');
  const g=fixture(360);g.scrollWidth=400;g.rows[2].right=390;
  const bad=assess(VIEWPORTS[0],mapping,g,{price:{name:''}},['price']);
  assert.deepEqual(bad.findings.map(f=>f.code),['horizontal-overflow','control-outside-width',
    'missing-accessible-name','missing-accessible-name','not-keyboard-reached']);
  const desktop=fixture(1265);desktop.innerWidth=1280;
  assert.equal(assess(VIEWPORTS[1],mapping,desktop,names,['price','go']).status,'passed');
  const zoomed=fixture(980);assert.ok(assess(VIEWPORTS[0],mapping,zoomed,names,['price','go'])
    .findings.some(f=>f.code==='viewport-width-mismatch'));
  assert.throws(()=>controls({...spec,button:'price'}));
});
test('real protocol route requests emulation, AX nodes and tab events',async()=>{
  const html=Buffer.from('<html>fixture</html>'),url='data:text/html;base64,'+html.toString('base64');
  let width=360,tab=0;
  const calls=[];
  const pipe={async call(method,p={}){
    calls.push(method);
    switch(method){
      case 'Target.createTarget':tab=0;return {targetId:'t'};
      case 'Target.attachToTarget':return {sessionId:'s'};
      case 'Emulation.setDeviceMetricsOverride':width=p.width;return {};
      case 'Page.navigate':return {};
      case 'Page.getFrameTree':return {frameTree:{frame:{id:'f',url}}};
      case 'Page.createIsolatedWorld':return {executionContextId:7};
      case 'DOM.getDocument':return {root:{nodeId:1}};
      case 'DOM.querySelector':return {nodeId:p.selector==='#price'?2:3};
      case 'Accessibility.getPartialAXTree':return {nodes:[{name:{value:p.nodeId===2?'Price':'Calculate'}}]};
      case 'Input.dispatchKeyEvent':if(p.type==='rawKeyDown')tab++;return {};
      case 'Runtime.evaluate':return {result:{value:p.expression==='document.readyState'?'complete':
        p.expression.includes('activeElement')?(tab===1?'price':'go'):fixture(width)}};
      case 'Page.bringToFront':case 'Target.closeTarget':return {};
      default:throw Error(method);
    }
  }};
  const result=await runLayout(pipe,html,spec);
  assert.equal(result.length,2);
  assert.ok(result.every(r=>r.status==='passed'));
  assert.equal(calls.filter(x=>x==='Input.dispatchKeyEvent').length,8);
});
