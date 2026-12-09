import { answerModeHeader, normalizeRevision, revisionHeader, type AnswerMode } from "../build-revision";
import { identifyKitchenReference } from "../kitchen-reference";
import { namedPatternReference, patternReference } from "../pattern-reference";
import { clarificationTopic, classicalFollowup, classicalReading, clearRisk, dailyCautionScope, dizzinessConcern, drivingConcern, educationScope, isDailyCautionFollowup, isMultiGuidanceRequest, isOrdinaryMultiReport, isOrdinaryPendingQuestion, isTopic, isWholeThreadFollowup, mealMeaning, multiContextFor, namedCautionFollowup, threadContext, localGateway, normalizeQuestion, parseMemory, personalInferenceScope, resolveModelOutput, switchedQuestion } from "../session-core";
import { readBoundedJson, sessionAvailable, sessionOriginAllowed } from "../route-support";

export async function POST(request: Request) {
  if (!sessionAvailable()) return new Response(null,{status:404});
  if (!sessionOriginAllowed(request.headers.get("origin"),request.headers.get("host"))) return new Response(null,{status:403});
  if(request.headers.get("content-type")?.split(";")[0]!=="application/json")return new Response(null,{status:415});
  const sourceRevision=normalizeRevision(process.env.PORTAL_BUILD_SHA);
  const json=(body: {kind:string;patternReference?:unknown;[key:string]:unknown},status=200,mode?:AnswerMode)=>{
    const headers=new Headers({"Cache-Control":"no-store"});
    if(sourceRevision)headers.set(revisionHeader,sourceRevision);
    if(status===200){
      const reference=body.patternReference||["source-reading","source-limit","pattern-definition","kitchen-reference"].includes(body.kind);
      headers.set(answerModeHeader,mode??(reference?"reference":"rules"));
    }
    return Response.json(body,{status,headers});
  };
  try {
    const body=await readBoundedJson(request) as {question?:unknown;memory?:unknown;confirmed?:unknown;cited?:unknown;priorAdvice?:unknown;discussion?:unknown;pendingQuestion?:unknown};
    const question=normalizeQuestion(body?.question);
    const prior=parseMemory(JSON.stringify(body?.memory)??null);
    const priorTopic=isTopic(body?.confirmed)?body.confirmed:null;
    if(!question) return json({kind:"unavailable"},400);
    const driving=drivingConcern(question);
    const drivingNote=driving?{alsoDriving:true as const}:{};
    if(clearRisk(question)) return json({kind:"outside",...drivingNote});

    const switched=switchedQuestion(question);
    const current=switched??question;
    const stated=multiContextFor(current);
    const rawDizziness=dizzinessConcern(question);
    if(rawDizziness && !stated?.dizzy)return json({kind:"meal-dizziness",...drivingNote});
    const previous=switched===null?threadContext(body?.discussion):null;
    const meaning=previous?.ambiguousMeal?mealMeaning(current):null;
    if(meaning&&previous){
      const topics=meaning==="sleepy"?["after-meal",...previous.topics]:previous.topics.filter(topic=>topic!=="after-meal");
      const context=threadContext({...previous,topics,dizzy:meaning==="dizzy"||meaning==="both",
        ambiguousMeal:meaning==="unclear",mealClarificationDeferred:meaning==="unclear"});
      if(context){
        if(context.dizzy&&context.topics.length===0)return json({kind:"meal-dizziness"});
        return json({kind:"multi-advice",context});
      }
    }
    const following=isWholeThreadFollowup(current);
    const mixed=stated && stated.topics.length+Number(stated.dizzy||stated.ambiguousMeal)>=2;
    const food=!rawDizziness&&!driving?identifyKitchenReference(current):null;
    if(food)return json({kind:"kitchen-reference",...food});
    const glossary=!rawDizziness&&!driving?namedPatternReference(current):null;
    if(glossary)return json({kind:"pattern-definition",keys:glossary});
    if(stated&&!rawDizziness&&!driving){
      const comparison=patternReference(current,stated);
      if(comparison)return json({kind:"multi-advice",
        context:comparison.medication==="not-stated"?stated:{...stated,medicationContext:comparison.medication},
        patternReference:comparison});
    }
    if(mixed && (isMultiGuidanceRequest(current) || isOrdinaryMultiReport(current)))return json({kind:"multi-advice",context:stated,...drivingNote});
    if(following && previous && (previous.topics.length+Number(previous.dizzy||previous.ambiguousMeal)>=2||previous.dryMouthAfterWater||previous.medicationContext))
      return json({kind:"multi-advice",context:previous,...drivingNote});
    if(rawDizziness || (following && previous?.dizzy)) return json({kind:"meal-dizziness",...drivingNote});
    if(driving) return json({kind:"driving"});
    const reading=classicalReading(current);
    if(reading) return json({kind:"source-reading",...reading});
    const followup=classicalFollowup(current);
    if(followup) {
      if(switched!==null || !isTopic(body?.cited))return json({kind:"source-clarify"});
      return json({kind:"source-reading",topic:body.cited,reading:followup});
    }
    const limited=personalInferenceScope(current,switched===null?priorTopic:null);
    if(limited) return json({kind:"source-limit",topic:limited});
    const named=namedCautionFollowup(current);
    const dryMouthOnly={topics:["dry-mouth"],dizzy:false,ambiguousMeal:false,dryMouthAfterWater:true};
    if(named==="dry-mouth"&&previous?.medicationContext)
      return json({kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:false,ambiguousMeal:false,
        medicationContext:previous.medicationContext,...(previous.dryMouthAfterWater?{dryMouthAfterWater:true}:{})}});
    if((named==="dry-mouth"&&previous?.dryMouthAfterWater)||
      (stated?.dryMouthAfterWater&&(isMultiGuidanceRequest(current)||isOrdinaryMultiReport(current))))
      return json({kind:"multi-advice",context:dryMouthOnly});
    if(named)return previous?.topics.includes(named)
      ? json({kind:"daily-caution",topic:named})
      : json({kind:"daily-caution-clarify"});
    const priorAdvice=switched===null&&isTopic(body?.priorAdvice)?body.priorAdvice:null;
    const caution=dailyCautionScope(current,priorAdvice);
    if(caution)return json({kind:"daily-caution",topic:caution});
    if(isDailyCautionFollowup(current))return json({kind:"daily-caution-clarify"});
    const pending = switched===null ? normalizeQuestion(body?.pendingQuestion) : null;
    const clarified = pending ? clarificationTopic(current) : null;
    if(clarified && pending) {
      const pendingDriving=drivingConcern(pending)?{alsoDriving:true as const}:{};
      if(clearRisk(pending))return json({kind:"outside",...pendingDriving});
      if(dizzinessConcern(pending))return json({kind:"meal-dizziness",...pendingDriving});
      if(drivingConcern(pending))return json({kind:"driving"});
      if(!isOrdinaryPendingQuestion(pending))return json({kind:"clarify"});
    }
    const confirmed=clarified??educationScope(current)??(switched===null?priorTopic:null);
    const modelQuestion=clarified&&pending?pending:current;
    // First establish the approved scope. Unknown or risky prompts are never
    // answered as health cases merely because an LLM picks a known label.
    if (!confirmed) return json({kind:"clarify"});
    const response=await fetch(localGateway,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question:modelQuestion,confirmed}),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(25_000)});
    if(!response.ok) return json({kind:"unavailable"},503);
    const {selection}=await response.json();
    return json(resolveModelOutput(selection,prior,confirmed,modelQuestion),200,"local-model");
  } catch(error) {
    return json({kind:"unavailable"},error instanceof RangeError?413:error instanceof SyntaxError?400:503);
  }
}
