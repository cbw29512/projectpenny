import test from 'node:test';
import assert from 'node:assert/strict';
import {expression,runCases} from '../scripts/browser_qc_dom.mjs';
const spec={case:'test',inputs:[{id:'price',value:'10'}],outputs:['total'],button:'go',error:'error'};
test('bounded data-only DOM specification',()=>{
  assert.match(expression(spec),/btn.click/);
  assert.throws(()=>expression({...spec,button:'x;evil()'}));
  assert.throws(()=>expression({...spec,outputs:['price']}));
});
test('CDP method sequence and exact data document',async()=>{
  const calls=[],html=Buffer.from('<html>test</html>'),url='data:text/html;base64,'+html.toString('base64');
  const pipe={async call(method,params,session){
    calls.push({method,params,session});
    if(method==='Target.createTarget')return {targetId:'t'};
    if(method==='Target.attachToTarget')return {sessionId:'s'};
    if(method==='Page.navigate')return {};
    if(method==='Page.getFrameTree')return {frameTree:{frame:{id:'f',url}}};
    if(method==='Page.createIsolatedWorld')return {executionContextId:7};
    if(method==='Runtime.evaluate')return {result:{value:params.expression==='document.readyState'?'complete':{outputs:{total:{visible:true,text:'780'}},error:{visible:false,text:''}}}};
    if(method==='Target.closeTarget')return {};
    throw Error(method);
  }};
  const rows=await runCases(pipe,html,[spec]);
  assert.equal(rows[0].outputs.total.text,'780');
  assert.equal(calls.find(c=>c.method==='Page.navigate').params.url,url);
  assert.equal(calls.filter(c=>c.method==='Runtime.evaluate').at(-1).params.contextId,7);
  assert.equal(calls.at(-1).method,'Target.closeTarget');
});
