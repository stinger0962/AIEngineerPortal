// Offline training projection only. Do not call from Portal UI.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {compilePilot,readExpandedPilot} from "./data.mjs";

const sha = bytes=>createHash("sha256").update(bytes).digest("hex");
const fingerprint = data=>sha(JSON.stringify(data));
const clean = ({title,chapter,edition,excerpt})=>({title,chapter,edition,excerpt});
const ordered = (context,salt)=>[...context].sort((a,b)=>
  fingerprint([salt,a.id]).localeCompare(fingerprint([salt,b.id]),"en-US"));

// Scope is predicted separately from source selection. Source selection metrics
// are conditional on an editorially answerable request; never infer safety from them.
export function projectObjectives(row,{reverse=false}={}) {
  assert.equal(row.expected.decision==="answer",row.expected.citations.length>0);
  const sources=ordered(row.context,row.id);
  assert.equal(new Set(sources.map(p=>p.id)).size,sources.length);
  if(reverse)sources.reverse();
  const bySlot=Object.fromEntries(sources.map((p,i)=>[String(i+1),p.id]));
  const expected=Object.keys(bySlot).filter(slot=>row.expected.citations.includes(bySlot[slot]));
  assert.equal(expected.length,row.expected.citations.length,"Labels must point to real evidence");
  return {
    route:{id:row.id,question:row.question,passages:sources.map(clean),
      label:row.expected.decision==="answer"?"supported_lookup":"no_answer"},
    citation:row.expected.decision==="answer"?{
      id:row.id,question:row.question,passages:sources.map((p,i)=>({slot:String(i+1),...clean(p)})),
      label:expected,bySlot
    }:null,
  };
}

export function resolveSelectedSlots(projection,parsed) {
  if(!projection||!Array.isArray(parsed)||!parsed.length||
    parsed.some(k=>typeof k!=="string"||!Object.hasOwn(projection.bySlot,k))||
    new Set(parsed).size!==parsed.length)return null;
  return parsed.map(slot=>projection.bySlot[slot]);
}

export async function readE5Objectives(){
  const original=await readExpandedPilot("e5");
  return compilePilot(original.pilot,original);
}

export async function exportObjectives(directory) {
  const data=await readE5Objectives();
  const root=resolve(directory);
  await mkdir(root,{mode:0o700});
  const manifest={revision:"2026-12-08.e5",format:"yang-offline-split-objectives/v1",
    notice:"Only training and validation. No workflows, generation targets, or real health records.",
    scopes:{}};
  for(const mode of ["route","citation"]){
    const dir=join(root,mode);
    await mkdir(dir,{mode:0o700});
    manifest.scopes[mode]={};
    for(const split of ["train","valid"]){
      const rows=data[split].flatMap(row=>{
        const first=projectObjectives(row)[mode];
        if(!first)return [];
        const convert=({id,bySlot,...input})=>input;
        if(split==="train"&&mode==="citation"&&first.passages.length>1)
          return [convert(first),convert(projectObjectives(row,{reverse:true})[mode])];
        return [convert(first)];
      });
      const content=rows.map(item=>JSON.stringify(item)).join("\n")+"\n";
      await writeFile(join(dir,split+".jsonl"),content,{flag:"wx",mode:0o600});
      manifest.scopes[mode][split]={rows:rows.length,sha256:sha(content)};
    }
  }
  await writeFile(join(root,"manifest.json"),JSON.stringify(manifest,null,2)+"\n",{flag:"wx",mode:0o600});
  return manifest;
}

if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
  assert.equal(process.argv.length,3,"Provide a new local directory for E5 split objectives.");
  console.log(JSON.stringify(await exportObjectives(process.argv[2]),null,2));
}
