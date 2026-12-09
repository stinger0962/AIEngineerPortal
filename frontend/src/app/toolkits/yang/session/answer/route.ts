import { classicalFollowup, classicalReading, clearRisk, dizzinessConcern, drivingConcern, educationScope, isTopic, localGateway, normalizeQuestion, parseMemory, personalInferenceScope, resolveModelOutput, switchedQuestion } from "../session-core";
import { readBoundedJson, sessionAvailable, sessionOriginAllowed } from "../route-support";

export async function POST(request: Request) {
  if (!sessionAvailable()) return new Response(null,{status:404});
  if (!sessionOriginAllowed(request.headers.get("origin"),request.headers.get("host"))) return new Response(null,{status:403});
  if(request.headers.get("content-type")?.split(";")[0]!=="application/json")return new Response(null,{status:415});
  const json=(body: object,status=200)=>Response.json(body,{status,headers:{"Cache-Control":"no-store"}});
  try {
    const body=await readBoundedJson(request) as {question?:unknown;memory?:unknown;confirmed?:unknown;cited?:unknown};
    const question=normalizeQuestion(body?.question);
    const prior=parseMemory(JSON.stringify(body?.memory)??null);
    const priorTopic=isTopic(body?.confirmed)?body.confirmed:null;
    if(!question) return json({kind:"unavailable"},400);
    const driving=drivingConcern(question);
    const drivingNote=driving?{alsoDriving:true as const}:{};
    if(clearRisk(question)) return json({kind:"outside",...drivingNote});
    if(dizzinessConcern(question)) return json({kind:"meal-dizziness",...drivingNote});
    if(driving) return json({kind:"driving"});
    const switched=switchedQuestion(question);
    const current=switched??question;
    const reading=classicalReading(current);
    if(reading) return json({kind:"source-reading",...reading});
    const followup=classicalFollowup(current);
    if(followup) {
      if(switched!==null || !isTopic(body?.cited))return json({kind:"source-clarify"});
      return json({kind:"source-reading",topic:body.cited,reading:followup});
    }
    const limited=personalInferenceScope(current,switched===null?priorTopic:null);
    if(limited) return json({kind:"source-limit",topic:limited});
    const confirmed=educationScope(current)??(switched===null?priorTopic:null);
    // First establish the approved scope. Unknown or risky prompts are never
    // answered as health cases merely because an LLM picks a known label.
    if (!confirmed) return json({kind:"clarify"});
    const response=await fetch(localGateway,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question:current,confirmed}),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(25_000)});
    if(!response.ok) return json({kind:"unavailable"},503);
    const {selection}=await response.json();
    return json(resolveModelOutput(selection,prior,confirmed,current));
  } catch(error) {
    return json({kind:"unavailable"},error instanceof RangeError?413:error instanceof SyntaxError?400:503);
  }
}
