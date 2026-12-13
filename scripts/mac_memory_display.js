// MacBook-only physical memory display. No model limits or scheduler controls.
function pennyMacMemoryValues(row,now){
  const keys=['schema','sampled_at','total_bytes','wired_bytes','compressed_bytes','free_indicator_percent'];
  const integer=x=>Number.isSafeInteger(x)&&x>=0;
  if(!row||Object.keys(row).length!==keys.length||keys.some(k=>!Object.hasOwn(row,k))||
     row.schema!=='penny-mac-memory/v1'||!keys.slice(1).every(k=>integer(row[k]))||
     now-row.sampled_at< -2||now-row.sampled_at>45||row.total_bytes<=0||
     row.wired_bytes+row.compressed_bytes>row.total_bytes||row.free_indicator_percent>100)return null;
  const gib=x=>(x/1073741824).toFixed(1);
  return {wired:gib(row.wired_bytes)+' / '+gib(row.total_bytes)+' GiB',
    compressed:gib(row.compressed_bytes)+' GiB · '+row.free_indicator_percent+'%'};
}

function pennyRenderMacMemory(row,now){
  const mac=[...document.querySelectorAll('.machine')].filter(e=>
    /MACBOOK/i.test(e.querySelector('h2')?.textContent??''));
  if(mac.length!==1)return false;
  const strip=mac[0].querySelector('.strip');
  if(!strip)return false;
  // Locate only the old RAM cell in the MacBook strip; NucBox is untouched.
  const labels=e=>[e,...e.querySelectorAll('*')].some(n=>
    /^RAM\s+USED\s*\/\s*TOTAL$/i.test(n.textContent.trim()));
  const children=[...strip.children];
  const old=children.filter(e=>e.dataset.pennyMacMemory==='wired'||labels(e));
  if(old.length!==1)return false;
  const priorCompressed=children.filter(e=>e.dataset.pennyMacMemory==='compressed');
  if(priorCompressed.length>1)return false;
  const v=pennyMacMemoryValues(row,now);
  // Explicit unavailable display, never fall back to the old misleading number.
  const wired=metric('WIRED / TOTAL',v?.wired??'—');
  const compressed=metric('COMPRESSED · MACOS FREE IND.',v?.compressed??'—');
  wired.dataset.pennyMacMemory='wired';
  compressed.dataset.pennyMacMemory='compressed';
  wired.title='Physical wired memory / installed memory (GiB)';
  compressed.title='Physical compressor allocation; macOS-reported free indicator, not unused physical RAM';
  old[0].replaceWith(wired);
  if(priorCompressed.length)priorCompressed[0].replaceWith(compressed);
  else wired.after(compressed);
  if(getComputedStyle(strip).display==='grid')
    strip.style.gridTemplateColumns='repeat('+strip.children.length+',minmax(0,1fr))';
  return true;
}
