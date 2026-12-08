// Small fitted controls, not a clinical classifier, generative model, or product gate.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {projectObjectives,readE5Objectives,resolveSelectedSlots} from "./split-objectives.mjs";

const chars = s=>Array.from(s.normalize("NFKC").replace(/[^\p{L}\p{N}]/gu,""));
const terms = s=>{
  const c=chars(s);
  return new Set(c.slice(1).map((t,i)=>c[i]+t));
};
const contained = (query,p)=>[...terms(p)].filter(t=>query.has(t)).length;
function features(question,passages,candidate=null){
  const q=terms(question), fq=[...q].map(x=>["q:"+x,1/Math.sqrt(Math.max(1,q.size))]);
  const candidateVector=p=>{
    const sources=[p.title,p.chapter,p.excerpt].map(s=>contained(q,s));
    return [
      ["title",Math.min(sources[0],5)/5],["chapter",Math.min(sources[1],5)/5],
      ["excerpt",Math.min(sources[2],10)/10],
    ];
  };
  if(candidate){
    const vector=candidateVector(candidate);
    return [...vector, ...vector.map(([k,v])=>[
      "relative:"+k,v-Math.max(...passages.map(p=>candidateVector(p).find(([x])=>x===k)[1])),
    ])];
  }
  return [
    ...fq,["has_context",Number(!!passages.length)],["size",Math.min(5,passages.length)/5],
    ["overlap",passages.length?Math.max(...passages.map(p=>candidateVector(p)[2][1])):0],
  ];
}
export function fit(samples){
  assert.ok(samples.length&&samples.some(s=>s.label===1)&&samples.some(s=>s.label===0));
  const w=new Map();
  const probability=x=>1/(1+Math.exp(-x.reduce((sum,[k,v])=>sum+(w.get(k)??0)*v,w.get("bias")??0)));
  const eta=.12;
  // Fixed optimizer and threshold before observing validation or workflow results.
  for(let step=0;step<30;step++)for(const {x,label} of samples){
    const error=label-probability(x);
    w.set("bias",(w.get("bias")??0)+eta*error);
    for(const [k,v] of x)w.set(k,(w.get(k)??0)*(1-eta*.002)+eta*error*v);
  }
  return probability;
}
const routeX=p=>features(p.question,p.passages);
const citeX=(p,c)=>features(p.question,p.passages,c);
const trained = train => {
  const examples=train.map(row=>projectObjectives(row));
  return {
    router:fit(examples.map(({route})=>({x:routeX(route),label:Number(route.label==="supported_lookup")}))),
    selector:fit(examples.filter(x=>x.citation).flatMap(({citation})=>citation.passages.map(c=>({
      x:citeX(citation,c),label:Number(citation.label.includes(c.slot)),
    })))),
  };
};
function measure(rows,{router,selector}){
  const metrics={rows:rows.length,lookups:0,supportedLookupsAccepted:0,shouldReject:0,rejected:0,
    citationSetsExact:0,citationSetsEmpty:0,citationOrderChanged:0};
  for(const row of rows){
    const {route,citation}=projectObjectives(row);
    const sources=p=>resolveSelectedSlots(p,p.passages.filter(x=>selector(citeX(p,x))>=.5).map(c=>c.slot))??[];
    const send=router(routeX(route))>=.5;
    if(!citation){
      metrics.shouldReject++;
      metrics.rejected+=Number(!send);
      continue;
    }
    metrics.lookups++;
    metrics.supportedLookupsAccepted+=Number(send);
    const selected=sources(citation).sort();
    metrics.citationSetsExact+=Number(JSON.stringify(selected)===JSON.stringify([...row.expected.citations].sort()));
    metrics.citationSetsEmpty+=Number(!selected.length);
    const reversed=sources(projectObjectives(row,{reverse:true}).citation).sort();
    metrics.citationOrderChanged+=Number(JSON.stringify(selected)!==JSON.stringify(reversed));
  }
  return metrics;
}
export async function runBaseline(){
  const {train,valid,test}=await readE5Objectives();
  const model=trained(train);
  return {revision:"2026-12-08.e5",
    method:"Two separate logistic controls; 30 deterministic SGD passes, fixed threshold 0.5; fit only on training rows.",
    notice:"Offline editorial/synthetic results. Citation accuracy is conditional on known answerability and never implies correct scope routing.",
    trainingRows:train.length,validation:measure(valid,model),workflows:measure(test,model),
    newE5Workflows:measure(test.slice(-5),model)};
}

if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
  assert.equal(process.argv.length,2);
  console.log(JSON.stringify(await runBaseline(),null,2));
}
