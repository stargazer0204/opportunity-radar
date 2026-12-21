"use strict";
const $=id=>document.getElementById(id);
const s={data:null,view:"Explore",jobsOnly:false,selected:null,max:24,draftId:null,draftRequest:0,contactId:0,refreshPromise:null,queue:"unseen",preset:"",tracker:null};
const fitNames={potential:"Potential match",check:"Check eligibility",not_fit:"Doesn't fit"};
const stages=["Saved","Applied","Proposed","Registered","Interview","Passed","Rejected","Closed","Withdrawn"];
const workNames={remote:"Remote",hybrid:"Hybrid",onsite:"On-site",unknown:"Mode not stated"};
const geoNames={india:"India listed",worldwide:"Worldwide stated",international:"Outside India",restricted:"Location restricted",unknown:"Scope not stated"};
const jobs=["Internship","Full-time","Part-time","Contract","Unspecified"];
const kindLabel=r=>r.kind==="Unspecified"?"Job type not stated":r.kind==="Freelance"&&r.employment==="Freelance project"?"Freelance project":r.kind;
const remoteIndia=r=>r.work_mode==="remote"&&["india","worldwide"].includes(r.geo_scope);
const views={Explore:["Find your next move.","Find internships, graduate jobs, freelance projects and competitions across India and abroad.","Browse opportunities"],
Today:["Your next actions, together.","Review up to 14 days of unseen listings, deadlines on your shortlist, and follow-ups you set.","Today"],
Insights:["Know where to focus.","See your application pipeline, due work, and the gaps in source data.","Analytics"],
Watchlist:["Find more than the feed.","Official programs and freelance marketplaces worth checking directly, even when there is no feed.","Program watchlist"],
Internship:["Find your next internship.","Explore listed internships worldwide. Check which ones actually accept applicants in India.","Internships"],
Freelance:["Find paid project work.","Browse project-based gigs and roles explicitly described as freelance. Check budgets and payment terms at the source.","Freelance"],
"Other jobs":["Find flexible and unclassified roles.","Explore contracts, part-time roles, and jobs whose employer did not state the employment type in the feed.","Other jobs"],
"Full-time":["Plan your first full-time move.","See what graduation and experience requirements the employer actually states.","Full-time roles"],
Competition:["Build something worth showing.","Browse hackathons, case competitions and coding contests, with source links and deadlines.","Competitions"],
Funding:["Find research funding.","Check the host, student and discipline rules before applying.","Funding"],
Saved:["Keep track of your next steps.","Manage saved, applied, registered and interview statuses in one place.","Your shortlist"],
Drafts:["Make outreach personal.","Review your drafts and use source-backed contact details when the posting lists them.","Outreach drafts"]};
const IST="Asia/Kolkata";
const dateFmt=new Intl.DateTimeFormat("en-IN",{day:"numeric",month:"short",year:"numeric",timeZone:IST});
const timeFmt=new Intl.DateTimeFormat("en-IN",{hour:"numeric",minute:"2-digit",timeZone:IST});
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function button(text,fn,cls="button subtle"){const n=el("button",text,cls);n.type="button";n.addEventListener("click",fn);return n}
function safeLink(v){try{const u=new URL(v);return u.protocol==="https:"&&!u.username&&!u.password?u.href:null}catch{return null}}
function link(text,v,cls="button subtle"){const h=safeLink(v);if(!h)return null;const a=el("a",text,cls);a.href=h;a.target="_blank";a.rel="noopener noreferrer";return a}
function attach(parent,...children){for(const x of children)if(x)parent.append(x);return parent}
function badge(value,cls="soft"){return el("span",value,"badge "+cls)}
function date(v){const t=typeof v==="string"?Date.parse(v.length===10?v+"T23:59:59+05:30":v):NaN;return Number.isFinite(t)?t:Infinity}
function dateLabel(v){const t=date(v);if(!Number.isFinite(t))return "Not listed";return dateFmt.format(t)+(v.length===10?" · time not listed":", "+timeFmt.format(t)+" IST")}
async function request(route,body,signal){
 const config=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Radar-Client":"desktop"},body:JSON.stringify(body)};
 if(signal)config.signal=signal;
 const r=await fetch("./api/"+route,config);const data=await r.json();
 if(!r.ok)throw Error(data.error||"Request failed.");
 return data;
}
let to;
function toast(text){$("toast").textContent=text;$("toast").classList.add("shown");clearTimeout(to);to=setTimeout(()=>$("toast").classList.remove("shown"),3500)}
function dlg(id){const d=$(id);if(!d.open)d.showModal()}
function close(id){if($(id).open)$(id).close()}
const READ_TIMEOUT_MS=12000;
let loadAttempt=null,syncLost=false,localStopped=false;
async function load({resume=false}={}){
 if(localStopped)return;
 if(s.refreshPromise){
   if(!resume||!loadAttempt||Date.now()-loadAttempt.started<READ_TIMEOUT_MS)return s.refreshPromise;
   loadAttempt.controller.abort();
 }
 const attempt={started:Date.now(),controller:new AbortController()};
 loadAttempt=attempt;
 const timeout=setTimeout(()=>attempt.controller.abort(),READ_TIMEOUT_MS);
 s.refreshPromise=(async()=>{
  try{
   const {revision}=await request("revision",undefined,attempt.controller.signal);
   if(loadAttempt!==attempt||localStopped)return;
   if(typeof revision!=="string"||!revision)throw Error("Local app returned an invalid revision.");
   if(revision===s.revision&&s.data){
     if(syncLost){syncLost=false;render();}
     return;
   }
   const data=await request("data",undefined,attempt.controller.signal);
   if(loadAttempt!==attempt||localStopped)return;
   if(!Array.isArray(data.items)||!Array.isArray(data.roles)||!data.profile||!data.feeds)throw Error("Local dashboard data was incomplete.");
   s.revision=revision;s.data=data;s.relevanceModel=null;s.lastSkill=null;syncLost=false;
   if($("role").options.length===1) for(const role of [...data.roles,"Other roles"]){const o=el("option",role);o.value=role;$("role").append(o)}
   render();
  }catch{
   if(loadAttempt!==attempt||localStopped)return;
   syncLost=true;
   $("sync").textContent=s.data?"Local app offline · showing last view":"Could not reconnect to local app";
   $("sync").title="If it does not reconnect, relaunch Opportunity Radar.exe. Saved listings and saved drafts are kept.";
   if(!s.data){
     const results=$("results");
     results.replaceChildren(el("p","The local app isn’t responding. Try reconnecting, or reopen Opportunity Radar.exe. Saved listings and saved drafts are kept.","empty"),
                             button("Reconnect",()=>load({resume:true}),"button subtle"));
   }
  }finally{
   clearTimeout(timeout);
   if(loadAttempt===attempt){s.refreshPromise=null;loadAttempt=null;}
  }
 })();
 return s.refreshPromise;
}
function fieldText(p){return [p.degree,p.graduation?p.graduation+(p.graduation_confirmed?"":" (unconfirmed)"):""].filter(Boolean).join(" · ")}
function render(){
 if(!s.data)return;
 const d=s.data,v=views[s.view];
 for(const b of document.querySelectorAll("[data-view]")){if(b.dataset.view===s.view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");b.setAttribute("aria-label",b.innerText.trim().replace(/^[^A-Za-z]+/,""))}
 $("profileOpen").setAttribute("aria-label","Profile and refresh");
 $("crumb").textContent=s.view==="Explore"?"Explore":v[2];$("heroTitle").textContent=v[0];$("heroDesc").textContent=v[1];
 $("heroAction").textContent=d.profile.graduation_confirmed?"Edit profile":"Confirm graduation & degree";
 $("heroTag").lastChild.textContent=" GLOBAL DISCOVERY · EARLY CAREERS";
 $("heroAction").title=fieldText(d.profile);
 $("resultsTitle").textContent=s.jobsOnly?"Potential job matches":v[2];
 $("mActive").textContent=d.stat.active;$("mMatching").textContent=d.stat.matching;
 $("mNew").textContent=d.stat.new;$("mSaved").textContent=d.stat.saved;$("savedCount").textContent=d.stat.saved;
 const f=d.feeds;
 $("todayCount").textContent=d.today.deadlines+d.today.followups;
 $("countUnseen").textContent=d.today.unseen;
 $("countDeadlines").textContent=d.today.deadlines;
 $("countFollowups").textContent=d.today.followups;
 $("todayControls").hidden=s.view!=="Today";
 for(const b of document.querySelectorAll("[data-queue]"))b.setAttribute("aria-pressed",String(b.dataset.queue===s.queue));
 const watching=s.view==="Watchlist", insights=s.view==="Insights";
 $("insightsPanel").hidden=!insights;
 $("watchPanel").hidden=!watching;
 $("filters").hidden=watching||insights||s.view==="Today"&&s.queue!=="unseen";
 $("presetBar").hidden=s.view==="Today";
 $("resultHead").hidden=$("resultLayout").hidden=watching||insights;
 $("shortlistStageField").hidden=s.view!=="Saved";

 $("refresh").disabled=f.refreshing;$("refresh").textContent=f.refreshing?"Refreshing…":"Refresh sources";
 $("sync").textContent=f.refreshing?"Checking public sources…":f.code==="error"?"Refresh couldn't finish":f.last_attempt?(f.job.length+f.global.length+f.competition.length)+"/"+(f.job_total+Object.keys(f.global_sources).length+2)+" sources reached":"Showing bundled listings";
 $("sync").title=f.last_attempt?dateLabel(f.last_attempt):"Not refreshed yet";
 for(const b of document.querySelectorAll("[data-preset]"))b.setAttribute("aria-pressed",String(
     b.dataset.preset==="indiaRemote"?$("geoScope").value==="from_india":
     b.dataset.preset==="internships"?s.view==="Internship":s.view==="Freelance"));
 $("early").disabled=["Internship","Freelance","Competition","Funding","Saved","Drafts"].includes(s.view);
 if(watching){renderWatchlist();return}
 if(insights){renderInsights();return}
 showPresets();
 const skill=$("skillQuery").value.trim();
 if(skill&&$("sort").value==="similarity"){
   if(!s.relevanceModel)s.relevanceModel=RadarRelevance.fit(d.items);
   if(s.lastSkill!==skill){s.scores=s.relevanceModel.rank(skill);s.lastSkill=skill;}
   $("skillInfo").textContent=s.scores.size?"Matches are ranked by shared terms, not eligibility or hiring odds.":"No supported titles or tags matched these terms. Showing the usual order.";
 } else $("skillInfo").textContent="Optional. Ranks titles and role tags on this PC, not your hiring chances.";
 const filtered=rows();
 $("resultCount").textContent=filtered.length+" "+(filtered.length===1?"listing":"listings");
 if(!filtered.some(r=>r.id===s.selected))s.selected=filtered[0]?.id||null;
 const result=$("results"),selected=filtered.find(r=>r.id===s.selected);
 const focused=document.activeElement?.dataset?.listing;
 const limit=Math.max(s.max,filtered.findIndex(r=>r.id===s.selected)+1);
 result.replaceChildren(...filtered.slice(0,limit).map(card));
 if(filtered.length>limit)result.append(button("Show more ("+Math.min(24,filtered.length-limit)+")",()=>{s.max=limit+24;render()},"button subtle more"));
 if(!filtered.length)result.append(el("p",s.view==="Drafts"?"No drafts yet. Select a job and choose Draft cold email.":s.view==="Saved"?"No matching saved listings. Try clearing the filters.":s.view==="Today"?"Nothing in this queue. Save a listing with a deadline or set a next action date.":"No results with these filters. Try a broader location or clear a filter.","empty"));
 showDetail(selected);
 if(focused){const next=[...result.children].find(n=>n.dataset.listing===focused);if(next)next.focus({preventScroll:true})}
}
function rows(){
 const q=$("query").value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean),ft=$("fit").value,role=$("role").value,
       pay=Number($("minPay").value)||0, now=Date.now(), soon=$("soon").checked, mode=$("workMode").value, geo=$("geoScope").value;
 const stage=s.view==="Saved"?$("shortlistStage").value:"";
 return s.data.items.filter(r=>{
   if(s.view==="Today"){
     if(s.queue==="deadlines")return r.deadline_soon;
     if(s.queue==="followups")return r.followup_due;
     if(!r.unseen||!r.active)return false;
   }
   if(s.view==="Saved"&&(!r.stage||(stage&&r.stage!==stage)))return false;
   if(s.view==="Drafts"&&!r.draft)return false;
   if(s.view==="Other jobs"){if(!["Part-time","Contract","Unspecified"].includes(r.kind))return false}
   else if(!["Explore","Saved","Drafts","Today"].includes(s.view)&&r.kind!==s.view)return false;
   if(!["Saved","Drafts"].includes(s.view)&&!r.active)return false;
   if($("early").checked&&!$("early").disabled&&jobs.includes(r.kind)&&r.live&&!r.early)return false;
   if(mode&&r.work_mode!==mode)return false;
   if(geo==="from_india"&&!remoteIndia(r))return false;
   if(geo==="international"&&!["international","restricted"].includes(r.geo_scope))return false;
   if(geo&&!["from_india","international"].includes(geo)&&r.geo_scope!==geo)return false;
   if(s.jobsOnly&&!jobs.includes(r.kind))return false;
   if(ft&&r.fit.status!==ft||role&&!(role==="Other roles"?!r.role_tags.length:r.role_tags.includes(role)))return false;
   if(pay&&(r.unit!=="monthly"||r.kind!=="Internship"||!(Number(r.amount)>=pay)||(r.currency&&r.currency!=="INR")))return false;
   if(soon&&!(date(r.end)>=now&&date(r.end)<=now+7*86400000))return false;
   if($("newOnly").checked&&!r.new)return false;
   const hay=[r.title,r.company,r.location,r.domain,r.eligibility,workNames[r.work_mode],geoNames[r.geo_scope],...r.role_tags].join(" ").toLocaleLowerCase();
   return q.every(w=>hay.includes(w));
 }).sort((a,b)=>{
   if(s.view==="Today"&&s.queue==="followups")return a.next_action_on.localeCompare(b.next_action_on)||a.title.localeCompare(b.title);
   if(s.view==="Today"&&s.queue==="deadlines")return date(a.end)-date(b.end);
   const how=$("sort").value;
   const order=(x,y)=>date(x.end||x.event_start)-date(y.end||y.event_start)||x.company.localeCompare(y.company);
   if(how==="similarity"&&$("skillQuery").value.trim()){
     const delta=(s.scores?.get(b.id)?.score||0)-(s.scores?.get(a.id)?.score||0);
     if(delta!==0)return delta;
   }
   if(how==="alpha")return a.company.localeCompare(b.company)||a.title.localeCompare(b.title);
   if(how==="deadline")return order(a,b);
   if(how==="newest"){
     const posted=r=>typeof r.posted==="number"?r.posted:Number.isFinite(date(r.posted))?date(r.posted):0;
     return posted(b)-posted(a)||order(a,b);
   }
   if(how==="pay")return Number(Boolean(b.pay))-Number(Boolean(a.pay))||order(a,b);
   const score=r=>(r.fit.status==="potential"?6:r.fit.status==="check"?3:-6)+(r.new?2:0)+(!r.live?1:0)+(r.early?1:0)
     +(r.kind==="Internship"?2:0)+(r.kind==="Competition"?1:0);
   return score(b)-score(a)||order(a,b);
 });
}
function card(r){
 const b=button("",()=>selectRow(r.id),"job");
 b.setAttribute("aria-pressed",String(r.id===s.selected));b.dataset.listing=r.id;
 const badges=el("span",undefined,"badges");
 attach(badges,badge(kindLabel(r),"kind"));
 if(!["Competition","Freelance"].includes(r.kind)||r.fit.status!=="check")badges.append(badge(fitNames[r.fit.status]||"Check eligibility","fit-"+r.fit.status));
 if(workNames[r.work_mode]&&r.work_mode!=="unknown")badges.append(badge(workNames[r.work_mode],"mode"));
 if(remoteIndia(r))badges.append(badge(geoNames[r.geo_scope],"positive"));
 if(s.view==="Today"&&r.unseen)badges.append(badge("Unseen","positive"));
 else if(r.new)badges.append(badge("New","positive"));
 if(s.view==="Today"&&r.followup_due)badges.append(badge("Follow-up due","caution"));
 if(r.stale)badges.append(badge("Cached","caution"));
 if(r.stage)badges.append(badge(r.stage));
 attach(b,badges,el("h3",r.title),el("p",r.company+" · "+r.location));
 const evidence=$("sort").value==="similarity"&&$("skillQuery").value.trim()?s.scores?.get(r.id):null;
 if(evidence)b.append(el("p","Matched terms: "+evidence.terms.join(", "),"skill-evidence"));
 if(s.view==="Today"&&r.next_action_on)b.append(el("p","Next action: "+dateLabel(r.next_action_on).split(" ·")[0]));
 if(r.end||r.event_start||r.pay)b.append(el("p",[r.end?"Due "+dateLabel(r.end):r.event_start?"Starts "+dateLabel(r.event_start):"",r.pay].filter(Boolean).join(" · ")));
 return b;
}
function selectRow(id){
 s.selected=id;
 const layout=document.querySelector(".results-layout");layout.classList.add("mobile-detail");
 render();
 if(matchMedia("(max-width:650px)").matches){$("detail").focus();$("detail").scrollIntoView({block:"start"})}
}
function block(parent,heading,text,cls){parent.append(el("h3",heading),el("p",text,cls))}
function showDetail(r){
 const p=$("detail");
 if(!r){p.replaceChildren(el("p","Choose a listing to see its details.","empty"));return}
 const badges=attach(el("div",undefined,"badges"),badge(kindLabel(r),"kind"),badge(fitNames[r.fit.status]||"Check eligibility","fit-"+r.fit.status));
 if(!r.active)badges.append(badge("Not in current listings","caution"));
 if(r.stale)badges.append(badge("Source unavailable · cached","caution"));
 if(workNames[r.work_mode])badges.append(badge(workNames[r.work_mode],"mode"));
 if(r.live)badges.append(badge(r.source||"Employer feed"));else badges.append(badge("Curated source"));
 const back=button("Back to results",()=>{document.querySelector(".results-layout").classList.remove("mobile-detail");$("resultsTitle").scrollIntoView()},"button subtle mobile-back");
 const heading=attach(el("div"),badges,el("h2",r.title),el("p",r.company+" · "+r.location,"meta"));
 const actions=el("div",undefined,"line");
 attach(actions,link("Open posting",r.url,"button primary"),button(r.stage?"Remove from shortlist":"Save to shortlist",()=>updateStage(r,r.stage?"":"Saved")));
 if(r.unseen)actions.append(button("Mark as seen",()=>markSeen(r),"button quiet"));
 if(r.stage)actions.append(button("Application details",()=>openTracker(r),"button quiet"));
 if(jobs.includes(r.kind)&&r.source!=="Jobicy"&&r.source!=="We Work Remotely"&&r.source!=="Remotive")actions.append(button(r.draft?"Edit cold email":"Draft cold email",()=>openMail(r),"button quiet"));
 const stage=el("select",undefined,"stage-select");stage.setAttribute("aria-label","Shortlist status");
 const opt=el("option","Not saved");opt.value="";stage.append(opt);
 for(const v of stages){const o=el("option",v);o.value=v;stage.append(o)}
 stage.value=r.stage||"";stage.addEventListener("change",()=>updateStage(r,stage.value));actions.append(stage);
 p.replaceChildren(back,heading,actions);
 if(r.stage&&(r.next_action_on||r.notes)){
   block(p,"Next action",r.next_action_on?dateLabel(r.next_action_on).split(" ·")[0]:"No date set");
   if(r.notes)p.append(el("p",r.notes,"tracker-note"));
 }
 if(r.source_checked)p.append(el("p","Source reached "+dateLabel(r.source_checked),"meta"));
 if(r.work_mode!=="na"&&workNames[r.work_mode]){
   block(p,"Work mode & location scope",[workNames[r.work_mode],geoNames[r.geo_scope],r.work_evidence].filter(Boolean).join(" · "));
   if(r.work_mode==="remote")p.append(el("p","This is the stated location scope, not confirmation of hiring, payroll or visa eligibility.","meta"));
 }
 block(p,r.kind==="Freelance"?"Before you propose":"Why this status",r.fit.reason);
 if(r.fit.signals?.length)p.append(attach(el("ul"),...r.fit.signals.slice(0,4).map(x=>el("li",x))));
 if(r.check_status==="checking") p.append(el("p","Checking the official description…","meta"));
 if(["ready","unavailable"].includes(r.check_status))p.append(button("Check official description",async()=>{try{const d=await request("check",{id:r.id});toast(d.code==="busy"?"Several postings are being checked. Try again in a moment.":"Checking the official description.");await load()}catch(e){toast(e.message)}},"button subtle"));
 if(r.requirements_excerpt){p.append(el("h3","Source: degree and experience"),el("blockquote",r.requirements_excerpt))}
 if(r.location_excerpt){p.append(el("h3","Source: work arrangement or authorization"),el("blockquote",r.location_excerpt))}
 block(p,"Deadline",r.end?dateLabel(r.end):r.event_start?"Registration deadline not listed. Event starts "+dateLabel(r.event_start):"Not published in the listing.");
 block(p,"Pay or prize",r.pay||"Not disclosed",r.pay?"pay":"meta");
 block(p,r.live&&!r.source?"Posting eligibility":"Organizer or employer notes",r.eligibility||"Not specified.");
 if(r.note)p.append(el("p",r.note,"meta"));
 if(r.source_url)attach(p,link("Source: "+(r.source||"listing feed"),r.source_url,"text-button"));
}
async function updateStage(r,stage){
 try{await request("stage",{id:r.id,stage});toast(stage?"Shortlist: "+stage:"Removed from shortlist");await load()}catch(e){toast(e.message)}
}
async function markSeen(r){
 try{await request("seen",{id:r.id});await load();toast("Marked as seen.")}catch(e){toast(e.message)}
}
function openTracker(r){
 s.tracker=r.id;
 $("trackerFor").textContent=r.title+" · "+r.company;
 const select=$("trackerStage");
 select.replaceChildren(...stages.map(v=>{const o=el("option",v);o.value=v;return o}));
 select.value=r.stage||"Saved";
 $("appliedOn").value=r.applied_on||"";
 $("followupOn").value=r.next_action_on||"";
 $("trackerNotes").value=r.notes||"";
 $("trackerStatus").textContent="";dlg("trackerDialog");
}
async function saveTracker(e){
 e.preventDefault();
 try{
   await request("stage",{id:s.tracker,stage:$("trackerStage").value,tracker:{notes:$("trackerNotes").value,
     applied_on:$("appliedOn").value,next_action_on:$("followupOn").value}});
   close("trackerDialog");await load();toast("Application details saved.")
 }catch(e){$("trackerStatus").textContent=e.message}
}
const presetKeys=["query","role","fit","sort","workMode","geoScope","minPay","skillQuery"];
const presetFlags=["early","newOnly","soon"];
function showPresets(){
 const menu=$("presets"), names=Object.keys(s.data.presets||{}).sort((a,b)=>a.localeCompare(b));
 const first=el("option","Choose saved search…");first.value="";
 menu.replaceChildren(first,...names.map(v=>{const o=el("option",v);o.value=v;return o}));
 menu.value=s.preset;
 $("deletePreset").disabled=!menu.value;
}
function applyPreset(){
 const name=$("presets").value;
 s.preset=name;
 if(!name){showPresets();return}
 const p=s.data.presets[name];if(!p)return;
 resetFilters();
 for(const k of presetKeys)if(Object.hasOwn(p.filters,k))$(k).value=p.filters[k]|| (k==="sort"?"recommended":"");
 for(const k of presetFlags)$(k).checked=Boolean(p.filters[k]);
 goto(p.view);
}
async function savePreset(e){
 e.preventDefault();
 const name=$("presetName").value.trim();
 if(Object.hasOwn(s.data.presets||{},name)&&!confirm("Replace the saved search “"+name+"”?"))return;
 const filters={}; for(const k of presetKeys)filters[k]=$(k).value;
 for(const k of presetFlags)filters[k]=$(k).checked;
 try{
   await request("preset",{name,value:{view:s.view,filters}});s.preset=name;
   close("presetDialog");await load();toast("Search saved on this PC.")
 }catch(e){$("presetStatus").textContent=e.message}
}
function renderInsights(){
 const d=s.data.insights,root=$("insightsPanel");
 const tiles=el("div",undefined,"insight-tiles");
 for(const [label,value,definition,queue] of [
   ["Applications dated",d.applied_with_date,"Shortlisted records with an applied-on date."],
   ["Follow-ups due",d.followup_due,"Open records with an action date today or earlier.","followups"],
   ["Deadlines soon",d.deadline_soon,"Open shortlist deadlines in the next seven days.","deadlines"],
   ["Remote from India",d.india_remote,"Active jobs listing India or worldwide as remote scope."]
 ]){
   const tile=attach(el("article",undefined,"watch-card"),el("p",label,"meta"),el("strong",String(value),"kpi"),el("p",definition,"meta"));
   if(queue&&value)tile.append(button(queue==="followups"?"Review follow-ups":"Review deadlines",()=>openInsightQueue(queue),"text-button"));
   tiles.append(tile);
 }
 function bars(title,counts,empty,drillDown=false){
   const article=attach(el("article",undefined,"watch-card"),el("h3",title));
   const entries=Object.entries(counts);
   const max=Math.max(...entries.map(x=>x[1]),1);
   if(!entries.length)article.append(el("p",empty,"meta"));
   for(const [name,n] of entries){
     const label=drillDown?button(name,()=>openInsightStage(name),"text-button"):el("span",name);
     if(drillDown)label.setAttribute("aria-label","View "+name+" shortlist entries ("+n+")");
     const line=attach(el("div",undefined,"bar-line"),label,el("strong",String(n)));
     const bar=el("meter");bar.min=0;bar.max=max;bar.value=n;bar.setAttribute("aria-label",name);line.append(bar);article.append(line);
   }
   return article;
 }
 const charts=attach(el("div",undefined,"insight-charts"),
   bars("Current shortlist stages",d.pipeline,"Save a listing to start tracking your pipeline.",true),
   bars("Active inventory by type",d.by_kind,"Refresh a source to load listings."));
 const missing=d.active_work?Math.round(100*d.unknown_mode/d.active_work):0;
 const caption=d.active_work?d.unknown_mode+" of "+d.active_work+" active work listings ("+missing+"%) have no clear work mode. ":"No active work listings loaded. ";
 const health=attach(el("article",undefined,"watch-card"),el("h3","Coverage quality"),el("p",caption+d.cached_work+" active work listings are cached from unavailable sources.","meta"),
   el("p","Counts describe the current dashboard snapshot, not the whole market. Current stages are not conversion rates.","meta"));
 root.replaceChildren(el("h2","Analytics"),tiles,charts,health);
}
function renderWatchlist(){
 const cat=$("watchCategory"), previous=cat.value, items=s.data.watchlist||[];
 const groups=[...new Set(items.map(x=>x.category))];
 const first=el("option","All categories");first.value="";
 cat.replaceChildren(first,...groups.map(v=>{const o=el("option",v);o.value=v;return o}));
 cat.value=previous;
 $("watchResults").replaceChildren(...items.filter(x=>!cat.value||x.category===cat.value).map(x=>{
   const card=el("article",undefined,"watch-card");
   const badges=attach(el("div",undefined,"badges"),badge(x.category,"kind"),badge(x.region||"Check source"));
   const heading=el("h3",x.title);
   const state=el("p",x.checked_on?"You checked: "+dateLabel(x.checked_on).split(" ·")[0]:"Not checked yet","meta");
   const clear=Boolean(x.checked_on);
   const acts=attach(el("div",undefined,"line"),link("Visit official page",x.url,"button primary"),
     button(clear?"Clear checked date":"Mark checked",async()=>{try{await request("watch",{id:x.id,clear});await load()}catch(e){toast(e.message)}}));
   return attach(card,badges,heading,el("p",x.organization,"meta"),el("p",x.coverage),el("p",x.caveat,"meta"),state,acts);
 }));
}
function goto(view){
 s.view=view;s.max=24;s.selected=null;document.querySelector(".results-layout").classList.remove("mobile-detail");render();
}
function openInsightStage(stage){
 resetFilters();
 s.preset="";
 $("shortlistStage").value=stage;
 goto("Saved");
 $("resultsTitle").focus();
}
function openInsightQueue(queue){
 resetFilters();
 s.queue=queue;
 goto("Today");
 $("resultsTitle").focus();
}
function resetFilters(){
 for(const k of ["query","role","fit","minPay","workMode","geoScope","skillQuery","shortlistStage"])$(k).value="";
 s.jobsOnly=false;$("early").checked=true;$("newOnly").checked=false;$("soon").checked=false;$("sort").value="recommended";s.max=24;
}
function showProfile(){
 const p=s.data?.profile;if(!p)return;
 $("pDegree").value=p.degree||"";$("pLevel").value=p.degree_level||"other";$("pGrad").value=p.graduation||"";
 $("pConfirm").checked=p.graduation_confirmed;$("pExperience").value=p.experience_years??"";
 $("pEnrolled").checked=p.enrolled;$("pCompleted").checked=p.completed_degree;$("pStatus").textContent="";dlg("profileDialog");
}
async function saveProfile(e){
 e.preventDefault();$("pSave").disabled=true;
 try{await request("profile",{degree:$("pDegree").value.trim(),degree_level:$("pLevel").value,
     graduation:$("pGrad").value.trim(),graduation_confirmed:$("pConfirm").checked,enrolled:$("pEnrolled").checked,
     completed_degree:$("pCompleted").checked,experience_confirmed:$("pExperience").value!=="",
     experience_years:$("pExperience").value===""?null:Number($("pExperience").value)});
     await load();$("pStatus").textContent="Profile saved on this PC."}
 catch(e){$("pStatus").textContent=e.message}finally{$("pSave").disabled=false}
}
async function schedule(action){
 if(!confirm(action==="enable"?"Enable a local daily refresh at 9:00 a.m. on this Windows PC?":"Disable Opportunity Radar’s daily refresh?"))return;
 $("scheduleEnable").disabled=$("scheduleDisable").disabled=true;
 $("scheduleStatus").textContent="Waiting for Windows Task Scheduler…";
 try{const r=await request("schedule",{action});$("scheduleStatus").textContent=r.note}
 catch(e){$("scheduleStatus").textContent=e.message}finally{$("scheduleEnable").disabled=$("scheduleDisable").disabled=false}
}
function coverage(){
 if(!s.data)return;
 const f=s.data.feeds,b=$("coverageBody");
 b.replaceChildren(el("p",f.job_total+" direct employer boards, plus additional sources below. A live feed lists publicly posted openings; it does not confirm eligibility, a usable visa, or a still-open application."));
 b.append(el("h3","Last refresh"),el("p",f.last_attempt?dateLabel(f.last_attempt):"Not refreshed yet."));
 b.append(el("p","Responded: "+([...f.job,...f.global,...f.competition].join(", ")||"None yet")));
 if(f.failed.length+f.global_failed.length+f.competition_failed.length)b.append(el("p","Unavailable (previous results may be cached): "+[...f.failed,...f.global_failed,...f.competition_failed].join(", ")));
 const list=el("ul",undefined,"source-list");
 for(const [name,url] of Object.entries(f.global_sources)){
   const item=el("li");
   attach(item,link(name,url,"text-button"),el("span",f.global.includes(name)?" · reached":f.global_failed.includes(name)?" · unavailable":" · not checked yet","meta"));
   if(f.source_success[name])item.append(el("span"," · "+dateLabel(f.source_success[name]),"meta"));
   list.append(item);
 }
 b.append(el("h3","Additional sources"),el("p","These feeds refresh at most once an hour. "+(f.global_last_attempt?"Last checked "+dateLabel(f.global_last_attempt)+".":"Not checked yet."),"meta"),list);
 attach(b,link("Techsnap hackathons · CC BY 4.0","https://techsnap.in/hackathons","text-button"),link("Codeforces contests","https://codeforces.com/contests","text-button"));
 b.append(el("p","Coverage is global, not exhaustive. Private campus roles and closed marketplaces are not indexed. Check competition rules, dates and fees with the organizer."));dlg("coverageDialog");
}
async function openMail(r){
 const seq=++s.draftRequest; ++s.contactId;s.draftId=r.id;
 $("mailFor").textContent=r.title+" · "+r.company;
 $("mailTo").value="";$("mailSubject").value=r.title+" at "+r.company;
 $("mailBody").value="Hi,\n\nI’m interested in the "+r.title+" opening at "+r.company+". [Add one sentence on why this team or role.]\n\n[Add one relevant project, what you did, and a result or link.]\n\nWould you be the right person to ask about this opening, or is the application link the best route?\n\nThanks,\n[Your name]";
 $("mailStatus").textContent="";$("contactStatus").textContent="Reading the official job source…";$("contactResults").replaceChildren();
 dlg("mailDialog");
 try{const r=await request("draft",{id:s.draftId});if(seq!==s.draftRequest)return;
   if(Object.hasOwn(r.draft,"body")){$("mailTo").value=r.draft.recipient;$("mailSubject").value=r.draft.subject;$("mailBody").value=r.draft.body}
 }catch(e){$("mailStatus").textContent=e.message}
 if(seq===s.draftRequest)await contacts();
}
async function contacts(){
 const id=s.draftId,seq=++s.contactId,before=$("mailTo").value;
 if(!id)return;
 $("contactStatus").textContent="Checking the official posting…";$("contactRetry").disabled=true;$("contactResults").replaceChildren();
 try{
   const d=await request("contact",{id});if(seq!==s.contactId||id!==s.draftId)return;
   $("contactStatus").textContent=d.note||"No published hiring email found.";
   const results=$("contactResults");
   for(const c of d.contacts||[]){
     const card=el("div",undefined,"contact-card");const row=el("div",undefined,"line");
     attach(row,el("span",c.email,"contact-mail"),badge(c.kind==="application"?"Application contact":"Hiring questions"));
     row.append(button("Use address",()=>{$("mailTo").value=c.email},"button subtle"));card.append(row);
     if(c.excerpt)card.append(el("p",c.excerpt));
     attach(card,link("View evidence source",c.source,"text-button"));results.append(card);
   }
   if(d.status==="found"&&d.contacts?.length===1&&!before&&!$("mailTo").value)$("mailTo").value=d.contacts[0].email;
   if(d.status!=="found")attach(results,link("Use the official application route",d.official_url||s.data?.items.find(x=>x.id===id)?.url,"text-button"));
 }catch(e){if(seq===s.contactId)$("contactStatus").textContent="Could not check the posting. "+e.message}
 finally{if(seq===s.contactId)$("contactRetry").disabled=false}
}
const mailFields=()=>({recipient:$("mailTo").value.trim(),subject:$("mailSubject").value.trim(),body:$("mailBody").value});
async function saveMail(){
 try{await request("draft",{id:s.draftId,draft:mailFields()});$("mailStatus").textContent="Draft saved locally. Nothing sent.";await load()}
 catch(e){$("mailStatus").textContent=e.message}
}
function openInMail(){
 const d=mailFields();
 if(!/^[A-Z0-9._%+-]+@[A-Z0-9](?:[A-Z0-9.-]*[A-Z0-9])?\.[A-Z]{2,24}$/i.test(d.recipient)||d.recipient.includes("..")){
   $("mailStatus").textContent="No valid single recipient yet. Use the application route or copy the draft.";return;
 }
 if(!d.subject||!d.body.trim()||/\[(?:Add|Your name)/i.test(d.body)){$("mailStatus").textContent="Replace the template notes and check the subject and message first.";return}
 const uri="mailto:"+encodeURIComponent(d.recipient).replace(/%40/g,"@")+"?subject="+encodeURIComponent(d.subject)+"&body="+encodeURIComponent(d.body);
 if(uri.length>1850){$("mailStatus").textContent="The draft may be too long for an email-app link. Use Copy text instead.";return}
 location.href=uri;$("mailStatus").textContent="Opened the email-app handoff. Review and send there.";
}
async function copyMail(){
 const d=mailFields();
 try{await navigator.clipboard.writeText("To: "+d.recipient+"\nSubject: "+d.subject+"\n\n"+d.body);
      $("mailStatus").textContent="Draft copied. Nothing sent."}
 catch{$("mailStatus").textContent="Clipboard unavailable. Select and copy the text directly."; $("mailBody").select()}
}
function safeCSV(v){
 const t=String(v??"");const x=/^[\s]*[=+@-]|^[\t\r\n]/.test(t)?"'"+t:t;return '"'+x.replace(/"/g,'""')+'"';
}
function exportCsv(){
 const rows=s.data?.items.filter(r=>r.stage)||[];
 if(!rows.length){toast("Save a listing before exporting your shortlist.");return}
 const table=[["Title","Employer","Type","Location","Work mode","Location scope","Deadline","Pay","Status","Applied on","Next action due","Notes","Source"],
              ...rows.map(r=>[r.title,r.company,kindLabel(r),r.location,workNames[r.work_mode],geoNames[r.geo_scope],dateLabel(r.end),r.pay,r.stage,r.applied_on,r.next_action_on,r.notes,r.url])];
 const url=URL.createObjectURL(new Blob(["\uFEFF"+table.map(row=>row.map(safeCSV).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
 const a=el("a");a.href=url;a.download="Opportunity Radar Shortlist.csv";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);toast("Shortlist export prepared.");
}
for(const n of document.querySelectorAll("[data-view]"))n.addEventListener("click",()=>{s.jobsOnly=false;goto(n.dataset.view)});
for(const n of document.querySelectorAll("[data-queue]"))n.addEventListener("click",()=>{s.queue=n.dataset.queue;s.max=24;s.selected=null;render()});
$("presets").addEventListener("change",applyPreset);
$("savePreset").addEventListener("click",()=>{$("presetName").value="";$("presetStatus").textContent="";dlg("presetDialog")});
$("presetForm").addEventListener("submit",savePreset);
$("deletePreset").addEventListener("click",async()=>{const name=$("presets").value;if(!name||!confirm("Remove saved search “"+name+"”?"))return;try{await request("preset",{name,remove:true});s.preset="";await load();toast("Saved search removed.")}catch(e){toast(e.message)}});
$("trackerForm").addEventListener("submit",saveTracker);
const shortlistStages=$("shortlistStage");
for(const stage of stages){const option=el("option",stage);option.value=stage;shortlistStages.append(option)}
shortlistStages.addEventListener("change",()=>{s.max=24;s.selected=null;render()});
let skillTimer;
$("skillQuery").addEventListener("input",()=>{
 clearTimeout(skillTimer);
 skillTimer=setTimeout(()=>{
   $("sort").value=$("skillQuery").value.trim()?"similarity":"recommended";
   s.max=24;s.selected=null;render();
 },140);
});
$("watchCategory").addEventListener("change",renderWatchlist);

for(const n of document.querySelectorAll("[data-preset]"))n.addEventListener("click",()=>{
 resetFilters();const k=n.dataset.preset;
 if(k==="indiaRemote"){$("geoScope").value="from_india";$("workMode").value="remote";$("early").checked=false;}
 goto(k==="internships"?"Internship":k==="freelance"?"Freelance":"Explore");
});
for(const n of document.querySelectorAll("[data-metric]"))n.addEventListener("click",()=>{resetFilters();const k=n.dataset.metric;
 if(k==="potential"){$("fit").value="potential";s.jobsOnly=true;}if(k==="new")$("newOnly").checked=true;
 goto(k==="saved"?"Saved":"Explore");$("resultsTitle").scrollIntoView({block:"start"});});
for(const id of ["query","role","fit","sort","early","newOnly","soon","minPay","workMode","geoScope"])$(id).addEventListener(["query","minPay"].includes(id)?"input":"change",()=>{s.max=24;if(id==="fit")s.jobsOnly=false;if(id==="geoScope"&&$("geoScope").value==="from_india")$("workMode").value="remote";render()});
$("reset").addEventListener("click",()=>{resetFilters();render();$("query").focus()});
$("refresh").addEventListener("click",async()=>{try{await request("refresh",{});await load()}catch(e){toast(e.message)}});
$("profileOpen").addEventListener("click",showProfile);$("heroAction").addEventListener("click",showProfile);
$("profileForm").addEventListener("submit",saveProfile);
$("scheduleEnable").addEventListener("click",()=>schedule("enable"));$("scheduleDisable").addEventListener("click",()=>schedule("disable"));
$("coverageOpen").addEventListener("click",coverage);
$("contactRetry").addEventListener("click",contacts);
$("mailSave").addEventListener("click",saveMail);$("mailCopy").addEventListener("click",copyMail);$("mailSend").addEventListener("click",openInMail);
$("mailDialog").addEventListener("close",()=>{++s.draftRequest;++s.contactId;s.draftId=null;$("contactRetry").disabled=false});
$("export").addEventListener("click",exportCsv);
for(const n of document.querySelectorAll("[data-close]"))n.addEventListener("click",()=>close(n.dataset.close));
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key==="f"&&!document.querySelector("dialog[open]")){e.preventDefault();$("query").focus();$("query").select()}});
const localSettings=el("div",undefined,"line");
const quitStatus=el("span");
quitStatus.setAttribute("role","status");
const quitLocal=button("Quit local app",async()=>{
 if(localStopped)return;
 quitLocal.disabled=true;
 try{
   await request("close",{},AbortSignal.timeout(8000));
   localStopped=true;
   loadAttempt?.controller.abort();
   quitStatus.textContent="Local app closed. You can close this window and use Opportunity Radar.exe to reopen it.";
   $("sync").textContent="Local app closed";
   $("refresh").disabled=true;
 }catch(e){
   quitLocal.disabled=false;
   quitStatus.textContent="Could not confirm shutdown. If the app is already offline, close this window.";
 }
},"button quiet");
localSettings.append(quitLocal,quitStatus);
$("profileForm").append(localSettings);
function resumeDashboard(){
 if(!localStopped&&document.visibilityState!=="hidden")load({resume:true});
}
document.addEventListener("visibilitychange",resumeDashboard);
document.addEventListener("resume",resumeDashboard);
window.addEventListener("pageshow",resumeDashboard);
window.addEventListener("focus",resumeDashboard);
window.addEventListener("online",resumeDashboard);
load();
setInterval(resumeDashboard,6500);
