// Chromium private pipe: fd 3 commands, fd 4 replies, NUL-delimited JSON.
import {spawn} from 'node:child_process';
export class BrowserPipe {
  constructor(browser, profile) {
    this.child=spawn(browser,[
      '--headless','--disable-gpu','--no-first-run','--no-default-browser-check',
      '--disable-background-networking','--disable-component-update','--disable-sync',
      '--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND',
      '--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'
    ],{stdio:['ignore','ignore','inherit','pipe','pipe']});
    // Register immediately, including failed spawn and early exit.
    this.closed=new Promise(resolve=>this.child.once('close',resolve));
    this.pending=new Map();
    this.id=0;
    this.buffer=Buffer.alloc(0);
    this.failure=null;
    this.child.on('error',e=>this.fail(e));
    this.child.on('exit',()=>this.fail(new Error('Chromium exited')));
    this.child.stdio[3].on('error',e=>this.fail(e));
    this.child.stdio[4].on('error',e=>this.fail(e));
    this.child.stdio[4].on('end',()=>this.fail(new Error('Chromium pipe closed')));
    this.child.stdio[4].on('data',chunk=>{
      try {
        this.buffer=Buffer.concat([this.buffer,chunk]);
        if(this.buffer.length>2*1024*1024) throw new Error('Oversized CDP frame');
        let end;
        while((end=this.buffer.indexOf(0))!==-1){
          const msg=JSON.parse(this.buffer.subarray(0,end).toString('utf8'));
          this.buffer=this.buffer.subarray(end+1);
          const item=this.pending.get(msg.id);
          if(!item) continue;
          clearTimeout(item.timer);
          this.pending.delete(msg.id);
          if(msg.error) item.reject(new Error('CDP command refused: '+item.method));
          else item.resolve(msg.result);
        }
      } catch(e){this.fail(e);}
    });
  }
  fail(error){
    if(!this.failure) this.failure=error;
    for(const item of this.pending.values()){
      clearTimeout(item.timer);item.reject(error);
    }
    this.pending.clear();
  }
  call(method,params={},sessionId){
    if(this.failure) return Promise.reject(this.failure);
    const id=++this.id;
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{
        this.fail(new Error('CDP timeout: '+method));
      },12000);
      this.pending.set(id,{resolve,reject,timer,method});
      this.child.stdio[3].write(JSON.stringify({id,method,params,
        ...(sessionId?{sessionId}:{})})+'\0');
    });
  }
  async close(){
    try {
      if(!this.failure) await this.call('Browser.close');
    } catch(e){
      console.error('Browser close:',e.message);
    } finally {
      this.child.stdio[3].destroy();
      this.child.stdio[4].destroy();
      // Allow graceful exit before escalating; never remove a live profile.
      const wait=async ms=>{
        let timer;
        try{return await Promise.race([this.closed.then(()=>true),
          new Promise(resolve=>{timer=setTimeout(()=>resolve(false),ms);})]);}
        finally{clearTimeout(timer);}
      };
      if(!await wait(2000)){
        this.child.kill('SIGTERM');
        if(!await wait(2000)){
          this.child.kill('SIGKILL');
          if(!await wait(2000))throw Error('Browser process did not close');
        }
      }
      this.fail(new Error('Browser closed'));
    }
  }
}
