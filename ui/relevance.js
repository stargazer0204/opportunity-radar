"use strict";

// Small content-based ranker. Fit IDF and normalized sparse vectors to the
// current feed snapshot. The query never leaves the browser.
const RadarRelevance = (() => {
  const STOP = new Set("a an and are as at by for from in is of on or the to with role job work remote hybrid onsite intern internship senior junior engineer engineering manager team developer software".split(" "));
  const aliases = [
    [/\bmachine learning\b/g,"machine learning ml"],
    [/\bartificial intelligence\b/g,"artificial intelligence ai"],
    [/\bnatural language processing\b/g,"natural language processing nlp"],
    [/\bpostgresql\b/g,"postgres"],
    [/\bpower\s?bi\b/g,"powerbi"],
    [/\b(?:analyse|analyze|analyst|analysts|analytical)\b/g,"analytics"]
  ];
  function tokens(value) {
    let text = String(value ?? "").normalize("NFKC").toLocaleLowerCase("en").slice(0, 2000);
    for (const [pattern,replacement] of aliases) text=text.replace(pattern,replacement);
    return (text.match(/[\p{L}\p{N}]+(?:[+#]{1,2})?/gu)||[]).filter(t=>t.length>=2&&!STOP.has(t));
  }
  function add(map,text,weight) {
    for (const t of tokens(text)) map.set(t,(map.get(t)||0)+weight);
  }
  function unitVector(counts,idf) {
    const result = new Map();
    let norm = 0;
    for (const [t,n] of counts) {
      if (!idf.has(t)) continue;
      const w=(1+Math.log(n))*idf.get(t);
      norm+=w*w; result.set(t,w);
    }
    if (norm>0) for (const [t,w] of result) result.set(t,w/Math.sqrt(norm));
    return result;
  }
  function fit(rows) {
    const df=new Map();
    const docs=[];
    for (const r of rows) {
      if (!r.active || ["Competition","Funding"].includes(r.kind)) continue;
      const counts=new Map();
      add(counts,r.title,3);
      add(counts,r.domain,1);
      add(counts,(r.role_tags||[]).join(" "),1);
      for (const t of counts.keys()) df.set(t,(df.get(t)||0)+1);
      docs.push([r.id,counts]);
    }
    const idf=new Map([...df].map(([t,n])=>[t,1+Math.log((docs.length+1)/(n+1))]));
    const vectors=docs.map(([id,counts])=>[id,unitVector(counts,idf)]);
    return {
      rank(query) {
        const counts=new Map(); add(counts,query,1);
        const q=unitVector(counts,idf);
        const matches=new Map();
        if (!q.size) return matches;
        for (const [id,doc] of vectors) {
          let score=0;
          const evidence=[];
          for (const [term,queryWeight] of q) {
            const contribution=queryWeight*(doc.get(term)||0);
            if (contribution>0) { score+=contribution; evidence.push([term,contribution]); }
          }
          if (score>0) matches.set(id,{score:Math.min(score,1),terms:evidence.sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,5).map(e=>e[0])});
        }
        return matches;
      }
    };
  }
  return {fit,tokens};
})();
if(typeof module!=="undefined"&&module.exports)module.exports=RadarRelevance;
