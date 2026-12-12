import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const code=fs.readFileSync(new URL('../scripts/mac_memory_display.js',import.meta.url),'utf8');
const row={schema:'penny-mac-memory/v1',sampled_at:100,total_bytes:64*2**30,
  wired_bytes:2438163*16384,compressed_bytes:819442*16384,free_indicator_percent:21};

function fixture(){
  const strip={children:[],style:{}},nucStrip={children:[],style:{}};
  const metric=(label,value)=>({label,value,textContent:label,dataset:{},
    querySelectorAll:()=>[],replaceWith(newNode){
      const host=strip.children.includes(this)?strip:nucStrip;
      host.children.splice(host.children.indexOf(this),1,newNode);
    },after(newNode){strip.children.splice(strip.children.indexOf(this)+1,0,newNode);}});
  strip.children=[metric('MEM PRESSURE','NORMAL'),metric('RAM USED / TOTAL','63.9 / 64.0G'),metric('SWAP USED','1.2G')];
  const nucRam=metric('RAM USED / TOTAL','3.1 / 30.6G');nucStrip.children=[nucRam];
  const host=(name,s)=>({querySelector:key=>key==='h2'?{textContent:name}:s});
  const ctx=vm.createContext({document:{querySelectorAll:()=>[host('MACBOOK AI',strip),host('NUCBOX',nucStrip)]},
    getComputedStyle:()=>({display:'grid'}),metric});
  vm.runInContext(code,ctx);
  return {ctx,strip,nucStrip,nucRam};
}
test('direct native counters and exact MacBook cell replacement',()=>{
  const {ctx,strip,nucStrip,nucRam}=fixture();
  assert.equal(ctx.pennyRenderMacMemory(row,100),true);
  assert.equal(strip.children[1].value,'37.2 / 64.0 GiB');
  assert.equal(strip.children[2].value,'12.5 GiB · 21%');
  assert.equal(nucStrip.children[0],nucRam);
  assert.equal(ctx.pennyRenderMacMemory(row,146),true);
  assert.equal(strip.children[1].value,'—');
  assert.equal(strip.children[2].value,'—');
  assert.equal(strip.children.length,4);
});
test('invalid data does not masquerade as RAM availability',()=>{
  const {ctx}=fixture();
  assert.equal(ctx.pennyMacMemoryValues({...row,free_indicator_percent:101},100),null);
  assert.equal(ctx.pennyMacMemoryValues({...row,wired_bytes:row.total_bytes},100),null);
});
