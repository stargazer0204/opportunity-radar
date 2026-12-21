const assert=require("node:assert/strict");
const {fit,tokens}=require("./ui/relevance");
const row=(id,title,domain="",kind="Internship",active=true)=>({id,title,domain,kind,active,role_tags:[]});
const model=fit([
  row("analytics","Python SQL Data Analyst","analytics"),
  row("design","Product Design"),
  row("ml","Machine Learning Research Intern","AI"),
  row("broad","Python Operations"),
  row("past","Python SQL Data Analyst","analytics","Internship",false),
  row("contest","Python SQL Contest","analytics","Competition")
]);
const skills=model.rank(" Python、SQL   ANALYST ");
assert(skills.get("analytics").score>skills.get("broad").score);
assert(skills.get("analytics").terms.includes("sql"));
assert(!skills.has("design")&&!skills.has("past")&&!skills.has("contest"));
assert(model.rank("ML").has("ml"));
assert.equal(model.rank("unknown-skill-xyz123").size,0);
assert.equal(model.rank("a the and").size,0);
assert(tokens("C++ C#").includes("c++"));
assert(model.rank("Python SQL").get("analytics").score<=1);
assert.deepEqual([...model.rank("Python SQL")],[...model.rank("Python SQL")]);
console.log("TF-IDF tests passed: ordering, evidence, OOV, offline and category exclusions.");
