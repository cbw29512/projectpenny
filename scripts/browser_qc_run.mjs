// Owner diagnostic, not native acceptance. Refuse candidate navigation until
// a fresh non-host network namespace and real Chromium process are verified.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {BrowserPipe} from './browser_qc_pipe.mjs';
import {runCases} from './browser_qc_dom.mjs';
import {runLayout} from './browser_qc_layout.mjs';

function networkProof(hostNamespace){
  if(process.platform!=='linux'||process.getuid()===0)
    throw Error('Nonroot Linux browser execution required');
  const current=fs.readlinkSync('/proc/self/ns/net');
  if(!/^net:\[\d+\]$/.test(hostNamespace)||hostNamespace===current)
    throw Error('Separate network namespace required');
  if(Object.keys(os.networkInterfaces()).some(name=>name!=='lo'))
    throw Error('Unexpected network interface');
  return current;
}

let browser,profile;
try{
  const raw=fs.readFileSync(0);
  if(raw.length>400000)throw Error('Oversized trial input');
  const request=JSON.parse(raw.toString('utf8'));
  const net=networkProof(request.host_netns);
  const html=Buffer.from(request.html,'base64');
  const hash=createHash('sha256').update(html).digest('hex');
  if(!html.length||html.length>256*1024||hash!==request.sha256)
    throw Error('Candidate hash differs');
  if(!Array.isArray(request.cases)||!request.cases.length||request.cases.length>16)
    throw Error('Invalid trial cases');
  // Dedicated fresh profile in the service's private temporary filesystem.
  const parent='/tmp';
  const executable='/opt/google/chrome/chrome';
  for(let item=executable;;item=path.dirname(item)){
    const info=fs.lstatSync(item);
    if(info.isSymbolicLink()||info.uid!==0||(info.mode&0o022))
      throw Error('Unprotected Chrome executable or ancestry');
    if(item==='/')break;
  }
  fs.accessSync(executable,fs.constants.X_OK);
  if(fs.realpathSync(parent)!==parent)throw Error('Noncanonical profile parent');
  profile=fs.mkdtempSync(path.join(parent,'penny-qc-case-'));
  browser=new BrowserPipe(executable,profile);
  const version=await browser.call('Browser.getVersion');
  const info=await browser.call('SystemInfo.getProcessInfo');
  const processes=info.processInfo.filter(p=>p.type==='browser');
  if(processes.length!==1||!Number.isSafeInteger(processes[0].id)||
      fs.readlinkSync('/proc/'+processes[0].id+'/ns/net')!==net)
    throw Error('Browser network isolation not established');
  const mode=request.mode??'functional';
  if(!['functional','layout'].includes(mode))throw Error('Unknown trial mode');
  const rows=mode==='layout'?await runLayout(browser,html,request.cases[0]):
    await runCases(browser,html,request.cases);
  console.log(JSON.stringify({schema:'penny.browser-trial/v1',
    sha256:hash,browser:version.product,network_namespace_verified:true,mode,rows}));
}catch(e){
  console.error('Browser trial refused:',e.message);
  process.exitCode=1;
}finally{
  if(browser)await browser.close();
  // Descendant shutdown can briefly outlive the browser parent.
  // Retry transient directory races; persistent failure still fails closed.
  if(profile)fs.rmSync(profile,{recursive:true,force:true,maxRetries:10,retryDelay:100});
}
