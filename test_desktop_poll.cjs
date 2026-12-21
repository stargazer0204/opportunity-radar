const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const file=fs.readFileSync("ui/app.js","utf8");
const request=file.slice(file.indexOf("async function request("),file.indexOf("let to;"));
const load=file.slice(file.indexOf("const READ_TIMEOUT_MS="),file.indexOf("function fieldText("));
let fakeNow=20000,calls=[],handler,paint=0,replaced=0;
class TestDate extends Date {static now(){return fakeNow;}}
const widgets={
 sync:{textContent:"",title:""},
 results:{replaceChildren(){replaced++;}},
 role:{options:[],append(){}}
};
const initial=Object.freeze({items:[{id:"saved"}],roles:[],profile:{},feeds:{}});
const ctx=vm.createContext({
 AbortController,Date:TestDate,Error,Object,Array,setTimeout,clearTimeout,
 s:{refreshPromise:null,revision:"same",data:initial},
 $:id=>widgets[id],el:()=>({}),button:()=>({}),render:()=>{paint++;},
 fetch:(path,cfg)=>{calls.push([path,cfg]);return handler(path,cfg);}
});
vm.runInContext(request+load,ctx);
const go=(cmd="load()")=>vm.runInContext(cmd,ctx);
const response=(body)=>Promise.resolve({ok:true,json:()=>Promise.resolve(body)});
(async()=>{
 handler=()=>Promise.reject(Error("offline"));
 await go();
 assert.equal(ctx.s.data,initial);
 assert.equal(replaced,0);
 assert.match(widgets.sync.textContent,/showing last view/i);
 handler=()=>response({revision:"same"});
 await go("load({resume:true})");
 assert.equal(paint,1);
 let oldSignal;
 handler=(_path,{signal})=>new Promise((_,rej)=>{
   oldSignal=signal; signal.addEventListener("abort",()=>rej(Error("timed out")));
 });
 const stale=go();
 fakeNow+=13000;
 handler=path=>response(path.endsWith("revision")?{revision:"new"}:initial);
 await go("load({resume:true})");
 await stale;
 assert.equal(oldSignal.aborted,true);
 assert.equal(ctx.s.revision,"new");
 assert.equal(ctx.s.refreshPromise,null);
 assert.equal(paint,2);

 ctx.s.data=null;
 handler=()=>Promise.reject(Error("offline from start"));
 await go();
 assert.equal(replaced,1);
 assert.match(widgets.sync.textContent,/could not reconnect/i);
 for(const event of ["visibilitychange","resume","pageshow","focus","online"]){
   assert.match(file,new RegExp('addEventListener\\("'+event+'",resumeDashboard\\)'));
 }
 console.log("Polling: cached view survives failure, same revision reinstates live status, stale poll aborts after resume, first-load reconnect has a recovery affordance.");
})().catch(error=>{console.error(error);process.exitCode=1;});
