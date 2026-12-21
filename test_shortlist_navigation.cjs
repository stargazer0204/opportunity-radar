const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");

const app=fs.readFileSync("ui/app.js","utf8");
const input=Object.fromEntries([
  "query","fit","role","minPay","workMode","geoScope","early","newOnly","soon",
  "sort","skillQuery","shortlistStage","resultsTitle",
].map(id=>[id,{value:"",checked:false}]));
let focused=0,renders=0;
input.resultsTitle.focus=()=>{focused++};
const items=[
  {id:"applied",stage:"Applied",active:true},
  {id:"interview",stage:"Interview",active:false,followup_due:true},
  {id:"registered",stage:"Registered",active:true,deadline_soon:true},
  {id:"not-saved",stage:"",active:true},
].map(row=>({title:row.id,company:row.id,role_tags:[],fit:{status:"check"},...row}));
const s={view:"Explore",jobsOnly:true,data:{items}};
const ctx=vm.createContext({
  s, $:id=>input[id], date:()=>Infinity, workNames:{}, geoNames:{}, jobs:[],
  render:()=>{renders++},
  document:{querySelector:()=>({classList:{remove(){}}})},
});
const pick=(start,end)=>app.slice(app.indexOf(start),app.indexOf(end));
vm.runInContext(pick("function rows()","function card(")+pick("function goto(","function showProfile("),ctx);
const evaluate=code=>vm.runInContext(code,ctx);
const ids=()=>Array.from(evaluate("rows().map(r=>r.id)")).sort();

input.query.value="would hide results";
input.geoScope.value="from_india";
evaluate('openInsightStage("Interview")');
assert.equal(s.view,"Saved");
assert.equal(s.jobsOnly,false);
assert.equal(input.query.value,"");
assert.equal(input.geoScope.value,"");
assert.equal(input.shortlistStage.value,"Interview");
assert.deepEqual(ids(),["interview"]); // Saved snapshot stays visible after delisting.

evaluate("resetFilters()");
assert.deepEqual(ids(),["applied","interview","registered"]);
input.shortlistStage.value="Registered";
evaluate('goto("Explore")');
assert.deepEqual(ids(),["applied","not-saved","registered"]); // Stage is shortlist-only.

evaluate('openInsightQueue("followups")');
assert.equal(s.view,"Today");
assert.deepEqual(ids(),["interview"]);
evaluate('openInsightQueue("deadlines")');
assert.deepEqual(ids(),["registered"]);
assert.equal(input.shortlistStage.value,"");
assert.equal(focused,3);
assert.equal(renders,4);
console.log("Shortlist navigation: stage filters and queue drill-downs open the right records.");
