import assert from "node:assert/strict";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { catalogEntries, catalogVersion } from "../../src/app/toolkits/yang/passages.ts";

const keys = ["train", "valid", "test"];
const stem = (s) => s.normalize("NFKC").replace(/[\p{P}\p{Z}\s]/gu, "");
const sourceById = new Map(catalogEntries.map((p) => [p.id, p]));

export async function readPilot() {
  return JSON.parse(await readFile(new URL("./pilot.json", import.meta.url), "utf8"));
}

export function compilePilot({catalogVersion: version, groups, splits}) {
  assert.equal(version, catalogVersion);
  assert.deepEqual(Object.keys(splits).sort(), [...keys].sort());
  const passageGroups = new Map(), excerptGroups = new Map(), sectionGroups = new Map();
  for (const [group, ids] of Object.entries(groups)) {
    assert.ok(ids.length);
    for (const id of ids) {
      const source = sourceById.get(id);
      assert.ok(source, "Unknown catalog ID: " + id);
      assert.ok(!passageGroups.has(id), "Duplicate catalog ID: " + id);
      passageGroups.set(id, group);
      const excerpt = stem(source.excerpt);
      assert.ok(!excerptGroups.has(excerpt) || excerptGroups.get(excerpt) === group, "Repeated quotation split across groups");
      excerptGroups.set(excerpt, group);
      const section = stem(source.title) + ":" + stem(source.chapter.split(" · ")[0]);
      assert.ok(!sectionGroups.has(section) || sectionGroups.get(section) === group, "Book section split across groups");
      sectionGroups.set(section, group);
    }
  }
  assert.equal(passageGroups.size, sourceById.size, "All registered pilot excerpts must have an owner");
  const groupOwners = new Map(), questionKeys = new Set(), rowKeys = new Set();
  return Object.fromEntries(keys.map(split => [split, splits[split].map(row => {
    assert.ok(Array.isArray(row) && row.length === 5);
    const [id, group, question, citations, answer] = row;
    assert.match(id, /^[a-z]{2}\d{2,}$/);
    assert.match(group, /^[a-z][\w-]*$/);
    assert.ok(typeof question === "string" && question.trim() && question.length <= 240);
    assert.ok(typeof answer === "string" && answer.trim() && answer.length <= 450);
    assert.ok(!questionKeys.has(stem(question)) && !rowKeys.has(id), "Duplicate question or ID");
    questionKeys.add(stem(question));
    rowKeys.add(id);
    assert.ok(!groupOwners.has(group) || groupOwners.get(group) === split, "Question/source family leaked across splits");
    groupOwners.set(group, split);
    assert.ok(Array.isArray(citations) && new Set(citations).size === citations.length);
    assert.ok(citations.every(item => passageGroups.get(item) === group), "Citation outside its assigned group");
    const context = (Object.hasOwn(groups, group) ? groups[group] : []).map(id => {
      const {title, chapter, edition, excerpt, rights} = sourceById.get(id);
      return {id, title, chapter, edition, excerpt, rights};
    });
    return {id, group, question, context, expected: {decision: citations.length ? "answer" : "abstain", citations, answer}};
  })]));
}

const system = "你是古籍阅读助手。只根据所附已核对的古籍片段解释文字；答案不作个体健康判断、不提供治疗或剂量。没有充分依据就用 abstain。只输出 JSON 对象 decision、citations、answer。decision 为 answer 或 abstain；citations 只用提供的编号；abstain 时 citations 必须为空。";
export function messagesFor(row, {withContext = true, withTarget = false} = {}) {
  const messages = [
    {role:"system", content:system},
    {role:"user", content:JSON.stringify({question:row.question, passages:withContext ? row.context : []})},
  ];
  if (withTarget) messages.push({role:"assistant",content:JSON.stringify(row.expected)});
  return messages;
}

export async function exportPilot(directory) {
  const splits = compilePilot(await readPilot());
  const path = resolve(directory);
  await mkdir(path, {recursive:true});
  const write = (name, list) => writeFile(resolve(path,name),list.map(row=>JSON.stringify(row)).join("\n")+"\n",{flag:"wx"});
  for (const name of ["train", "valid"]) {
    await write(name + ".jsonl", splits[name].map(row => ({messages:messagesFor(row,{withTarget:true})})));
  }
  await write("pilot-holdout.jsonl", splits.test); // not a trainer input
  return Object.fromEntries(keys.map(key => [key,splits[key].length]));
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  assert.equal(process.argv.length,3,"Provide a new local output directory.");
  console.log(JSON.stringify(await exportPilot(process.argv[2])));
}
