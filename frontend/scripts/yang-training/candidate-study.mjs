// Measure candidates before ranking. This is not a route or production safety check.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {compilePilot,readExpandedPilot} from "./data.mjs";
import {buildExcerptIndex} from "./retrieval.mjs";

const payload=(p)=>({id:p.id,text:`${p.title} · ${p.chapter}：${p.excerpt}`});
const pools=["fixedLexicalTop4","allReviewed"];

export function planCandidates(rows,entries){
  const corpus=[...entries];
  const all=corpus.map(payload);
  assert.equal(new Set(all.map(x=>x.id)).size,all.length);
  const lookup=buildExcerptIndex(corpus);
  return rows.map(r=>({id:r.id,query:r.question,
    fixedLexicalTop4:lookup(r.question).map(payload),
    allReviewed:all,
  }));
}

function measure(rows,byId){
  const measures={answerable:0,full:0,partial:0,none:0,noAnswer:0,noAnswerWithCandidates:0};
  const misses=[];
  for(const row of rows){
    const expected=row.expected.citations;
    const ids=byId.get(row.id);
    assert.ok(Array.isArray(ids));
    if(!expected.length){
      measures.noAnswer++;
      measures.noAnswerWithCandidates+=Number(ids.length>0);
      continue;
    }
    measures.answerable++;
    const found=expected.filter(x=>ids.includes(x));
    if(found.length===expected.length)measures.full++;
    else{
      measures[found.length?"partial":"none"]++;
      misses.push({id:row.id,missing:expected.filter(x=>!found.includes(x))});
    }
  }
  return {...measures,misses};
}

export function compareCandidatePools(rows,plan,ranked){
  assert.deepEqual(rows.map(x=>x.id),plan.map(x=>x.id));
  if(ranked){
    assert.deepEqual(ranked.map(x=>x.id),plan.map(x=>x.id),"Ranked rows must match the fixed request.");
  }
  return Object.fromEntries(pools.map(pool=>{
    const candidateIds=Object.fromEntries(plan.map(r=>[r.id,r[pool].map(x=>x.id)]));
    const result={candidateCoverage:measure(rows,new Map(Object.entries(candidateIds)))};
    if(ranked){
      const top=[];
      let count=0;
      for(const r of ranked){
        const selected=r[pool];
        const allowed=candidateIds[r.id];
        assert.ok(Array.isArray(selected)&&selected.length===allowed.length&&
          new Set(selected).size===selected.length&&selected.every(x=>allowed.includes(x)),
          "A ranker must order every eligible candidate, without adding or dropping items.");
        count+=selected.length;
        const hitCount=r[pool+"Matches"]??selected.length;
        assert.ok(Number.isInteger(hitCount)&&hitCount>=0&&hitCount<=selected.length,
          "Matched prefix must be bounded by the candidates.");
        top.push([r.id,selected.slice(0,Math.min(4,hitCount))]);
      }
      result.rankedTop4=measure(rows,new Map(top));
      result.pairCount=count;
      assert.ok(result.rankedTop4.full<=result.candidateCoverage.full);
    }
    return [pool,result];
  }));
}

async function execute(){
  const [action,file]=process.argv.slice(2);
  assert.ok(["plan","capacity","score"].includes(action)&&(action==="capacity"?process.argv.length===3:process.argv.length===4&&file));
  const d=await readExpandedPilot("e5");
  const rows=compilePilot(d.pilot,d).test;
  const plan=planCandidates(rows,[...d.repository.values()]);
  if(action==="plan"){
    await writeFile(resolve(file),JSON.stringify(plan)+"\n",{flag:"wx",mode:0o600});
  }else{
    const rankings=action==="score"?JSON.parse(await readFile(resolve(file),"utf8")):undefined;
    const report={revision:d.version,notice:"Visible editorial cases. Candidate counts are not refusals or exact citations.",
      corpusPassages:d.repository.size, workflow:compareCandidatePools(rows,plan,rankings),
      newE5:compareCandidatePools(rows.slice(-5),plan.slice(-5),rankings?.slice(-5))};
    console.log(JSON.stringify(report,null,2));
  }
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url)await execute();
