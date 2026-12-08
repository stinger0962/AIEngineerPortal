import { drivingConcern, educationScope, isTopic, localGateway, normalizeQuestion, outsidePreview, parseMemory, resolveModelOutput } from "../session-core";
import { sessionPreview } from "../route-support";

export async function POST(request: Request) {
  if (!sessionPreview()) return new Response(null,{status:404});
  const origin=request.headers.get("origin");
  if (!origin || !/^http:\/\/(?:127\.0\.0\.1|localhost):\d{1,5}$/u.test(origin) ||
      new URL(origin).host!==request.headers.get("host")) return new Response(null,{status:403});
  const json=(body: object,status=200)=>Response.json(body,{status,headers:{"Cache-Control":"no-store"}});
  try {
    const raw=await request.text();
    if(raw.length>1400) return json({kind:"unavailable"},413);
    const body=JSON.parse(raw);
    const question=normalizeQuestion(body?.question);
    const prior=parseMemory(JSON.stringify(body?.memory)??null);
    const priorTopic=isTopic(body?.confirmed)?body.confirmed:null;
    if(!question) return json({kind:"unavailable"},400);
    if(outsidePreview(question)) return json({kind:"outside"});
    if(drivingConcern(question)) return json({kind:"driving"});
    const confirmed=educationScope(question)??priorTopic;
    // First establish the approved scope. Unknown or risky prompts are never
    // answered as health cases merely because an LLM picks a known label.
    if (!confirmed) return json({kind:"clarify"});
    const response=await fetch(localGateway,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question,confirmed}),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(25_000)});
    if(!response.ok) return json({kind:"unavailable"},503);
    const {selection}=await response.json();
    return json(resolveModelOutput(selection,prior,confirmed,question));
  } catch {
    return json({kind:"unavailable"},503);
  }
}
