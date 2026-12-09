import { advanceGuided, beginGuided, normalizeGuided, normalizeShortGuidedReply } from "../guided-intake.mjs";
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
      headers.set(answerModeHeader,mode??(body.kind==="guided-question"||body.kind==="guided-summary"?"guided":reference?"reference":"rules"));
    }
    return Response.json(body,{status,headers});
  };
  try {
    const body=await readBoundedJson(request) as {question?:unknown;memory?:unknown;confirmed?:unknown;cited?:unknown;priorAdvice?:unknown;discussion?:unknown;pendingQuestion?:unknown;guided?:unknown};
    const validGuide=normalizeGuided(body?.guided);
    const question=normalizeQuestion(body?.question)??(validGuide?normalizeShortGuidedReply(body?.question):null);
    const prior=parseMemory(JSON.stringify(body?.memory)??null);
    const priorTopic=isTopic(body?.confirmed)?body.confirmed:null;
    if(!question) return json({kind:"unavailable"},400);
    const driving=drivingConcern(question);
    const drivingNote=driving?{alsoDriving:true as const}:{};
    if(clearRisk(question)) return json({kind:"outside",...drivingNote});
    if(validGuide&&(/^(?:[剧劇]痛|[剧劇]烈腹痛)[。！!]?$/u.test(question)||/(?:突然|忽然).{0,6}(?:剧烈|劇烈|加重)|(?:明显|明顯|持续|持續)加重|越来越严重|越來越嚴重/u.test(question)))
      return json({kind:"outside",...drivingNote});

    const switched=switchedQuestion(question);
    const current=switched??question;
    const stated=multiContextFor(current);
    const rawDizziness=dizzinessConcern(question)||Boolean(validGuide&&/^(?:很|有点|有點)?[晕暈][。！!]?$/u.test(question));
    if(rawDizziness && !stated?.dizzy)return json({kind:"meal-dizziness",...drivingNote});
    const guidedEligible=!rawDizziness&&!driving&&
      !/(?:服药|服藥|用药|用藥|开药|開藥|[处處]方|[药藥]材|怀孕|懷孕|哺乳|[过過]敏|儿童|兒童|专注达|專注達|Concerta|哌甲酯|胸痛|突发|突發|持续加重|持續加重)/iu.test(current);
    if(guidedEligible){
      const step=switched===null?advanceGuided(validGuide,current):null;
      if(step)return json(step);
      const requested=/问诊|問診|一步一步.{0,9}(?:问|問)|一(?:个|個)一(?:个|個)(?:问题|問題)?(?:问|問)|(?:中医|中醫|中医角度|中醫角度).{0,10}(?:辨证|辨證|诊断|診斷)/u;
      if(!stated?.ambiguousMeal&&!stated?.dryMouthAfterWater&&requested.test(current)){
        const start=beginGuided(current);
        if(stated?.topics.includes("meal-fullness")||(start.kind==="guided-summary"||start.session?.facts?.amount))return json(start);
      }
    }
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
