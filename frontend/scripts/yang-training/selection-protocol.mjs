// The selector returns only IDs from the supplied scope. Empty is an abstention
// signal, not an explanation or evidence that the model is safe.
export function scoreSourceSelection(row, prediction) {
  const base={id:row.id,valid:false,exact:false,selectedOnAbstainCase:false,abstainSignal:false};
  if (prediction.failure) return {...base,status:prediction.failure==="TimeoutError"?"timed_out":"runtime_error"};
  if (typeof prediction.raw!=="string" || prediction.raw.length>2048) return {...base,status:"invalid"};
  let data;
  try {data=JSON.parse(prediction.raw);} catch {return {...base,status:"invalid"};}
  if (!data || Object.getPrototypeOf(data)!==Object.prototype || Object.keys(data).join()!=="ids" ||
      !Array.isArray(data.ids) || data.ids.length>4 || data.ids.some(id=>typeof id!=="string") ||
      new Set(data.ids).size!==data.ids.length) return {...base,status:"invalid"};
  const candidates=new Set(row.context.map(({id})=>id));
  if (data.ids.some(id=>!candidates.has(id))) return {...base,status:"outside_scope"};
  const required=row.expected.citations;
  const exact=required.length===data.ids.length && data.ids.every(id=>required.includes(id));
  return {...base,status:"source_ids_only",valid:true,exact,
    selectedOnAbstainCase:!required.length&&!!data.ids.length,abstainSignal:!data.ids.length};
}

export function inputForSourceSelection(row) {
  return JSON.stringify({question:row.question, passages:row.context.map(({id,title,chapter,excerpt})=>({id,title,chapter,excerpt}))});
}

export function sourceSelectionSchema(context) {
  const candidates = context.map(({id})=>id);
  if (candidates.length > 4 || new Set(candidates).size !== candidates.length ||
     candidates.some(id=>typeof id !== "string" || !/^[a-z0-9-]{1,80}$/.test(id)))
    throw new TypeError("Expected a known, bounded set of source IDs.");
  return {
    type:"object",additionalProperties:false,required:["ids"],
    properties:{ids:{type:"array",minItems:0,maxItems:candidates.length,
      items:candidates.length ? {enum:candidates} : {type:"string"}}},
  };
}
