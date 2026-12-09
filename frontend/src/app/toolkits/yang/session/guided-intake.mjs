// Fictional-input development prototype. No persisted profile or diagnosis.
const definitions={
  amount:{ask:"平常分量吃完也容易胀，还是只在吃得很饱以后才胀？",values:{
    ordinary:/^(?:(?:平常|平时|平時|正常|一般)(?:的)?(?:分量|份量)?(?:吃完|吃了|那一餐)?(?:也|就|都会|都會)?(?:容易|会|會)?(?:有点|有點)?(?:肚子)?[胀脹](?:满|滿)?|普通份量也胀)$/u,
    large:/^(?:(?:只(?:有|是)?)?(?:在)?(?:吃多|吃得很饱|吃得很飽|吃撑|吃撐)(?:了|以后|以後|后|後)?才[胀脹]|平时不胀，吃撑才胀)$/u}},
  stool:{ask:"最近排便比你平常偏稀、偏干，还是差不多？",values:{
    loose:/^(?:(?:大便|排便|最近)(?:有点|有點|常常|多半|经常|經常)?(?:偏稀|[稀软軟]|不成形|便溏)|(?:大便|排便)?(?:偏稀|稀软|稀軟|便溏|不成形))$/u,
    dry:/^(?:(?:大便|排便|最近)(?:有点|有點|常常|多半|经常|經常)?(?:偏干|偏乾|偏硬|干结|乾結)|偏干|偏乾|偏硬|干结|乾結)$/u,
    usual:/^(?:没(有)?变化|沒(有)?變化|和(?:以前|平常|平时|平時)一样|和(?:以前|平常|平时|平時)一樣|差不多|和平常差不多|正常)$/u}},
  energy:{ask:"不在饭后时，你平常也容易乏力吗？",values:{
    low:/^(?:有|会|會|乏力|没力气|沒力氣|(?:平时|平時|平常)(?:也|经常|經常)?(?:觉得|覺得)?(?:累|乏力|没力气|沒力氣))$/u,
    normal:/^(?:没有|沒有|不累|不乏力|没这情况|沒這情況|平常不累|只有饭后才困|只在饭后困)$/u}},
};
const skip=/^(?:先)?(?:跳[过過]|不[说說]了|不太确定|不太確定|不确定|不確定|[说說]不清|不知道|不[记記]得)$/u;
export const educationalSource="https://www.cacm.org.cn/2022/03/15/17240/";
export function normalizeGuided(input){
 if(!input||typeof input!=="object")return null;
 const stage=input.stage;
 if(stage!=="amount"&&stage!=="stool"&&stage!=="energy")return null;
 const facts={};
 for(const k of Object.keys(definitions)){
  const value=input.facts?.[k];
  if(typeof value==="string"&&(value==="unknown"||Object.hasOwn(definitions[k].values,value)))facts[k]=value;
 }
 // Do not replay a stray incomplete stage after a new topic/browser session.
 if(stage==="stool"&&!facts.amount||stage==="energy"&&(!facts.amount||facts.stool!=="loose"))return null;
 return {stage,facts};
}
const q=(stage,facts={},note)=>({kind:"guided-question",session:{stage,facts},question:definitions[stage].ask,...(note?{note}:{})});
export function beginGuided(question=""){
 const clauses=question.split(/[，。；、？！？,; ]+/u).map(x=>x.trim()).filter(Boolean);
 const amounts=new Set(clauses.flatMap(clause=>Object.keys(definitions.amount.values).filter(k=>definitions.amount.values[k].test(clause))));
 if(amounts.size===1){
  const amount=[...amounts][0];
  const note=amount==="ordinary"?"你已经说平常分量也胀，不再重复问饭量。接下来只看排便变化。":"你已经说只有吃撑才胀。接下来只看排便有没有另外的改变。";
  return q("stool",{amount},note);
 }
 return q("amount",{},"先不急着定证。问这个是为了区分「只在吃撑时胀」和「平常分量也胀」。");
}
function summarize(facts){
 const lines=[];
 if(facts.amount==="large")lines.push("你描述的胀只在特别饱的时候出现，先把它和普通分量也会胀区分开。单靠这一点不足以归证。");
 if(facts.amount==="ordinary")lines.push("你明确说普通分量后也会胀。这比单次吃撑后胀，更值得结合其他表现一起核对。");
 const evidence=[];
 if(facts.stool==="loose"&&facts.energy==="low"&&facts.amount==="ordinary"){
  lines.push("普通分量也胀、便偏稀、平时也乏力，这三条放在一起，可作为中医进一步核对脾气不足时的线索。");
  evidence.push({label:"中医证候标准 · 脾气不足证",section:"6.3.1.3.1.1",url:educationalSource});
  evidence.push({label:"《脾胃论》卷上 · 脾胃虚实传变论",section:"古籍背景",url:"https://jicheng.tw/tcm/book/脾胃論/index.html"});
  lines.push("古籍在饮食节度与脾胃的关系上给出背景；这一段古书本身不足以给你定证。");

 }else if(facts.stool==="dry"){
  lines.push("排便偏干和便溏不是同一条线索，不能用便溏支持的方向来解释。也不能凭此判阴虚。");
  evidence.push({label:"中医证候标准 · 脾阴虚证",section:"6.3.1.3.2",url:educationalSource});
 }else{
  lines.push("目前没有足够的线索把这些表现归成一个证候。没有回答的地方，仍然是未知。");
 }
 return {kind:"guided-summary",lines,evidence,boundary:"这是依据已说清的内容整理中医辨证线索，不是诊断。"};
}
export function advanceGuided(input,question){
 const context=normalizeGuided(input);
 if(!context||typeof question!=="string")return null;
 const text=question.trim().replace(/[。？?！!]+$/u,"");
 if(/^(?:先总结|先總結|先到这里|先到這裡|先到這裏|结束问诊|結束問診|先不问了|先不問了)$/u.test(text))return summarize(context.facts);
 // Caller must process acute risk and topic switching before reading this path.
 const {stage,facts}=context;
 const answer=skip.test(text)?"unknown":Object.keys(definitions[stage].values).find(k=>definitions[stage].values[k].test(text));
 if(!answer)return {...q(stage,facts),"note":"这句先不拿来定证。你可以照自己的话回答这一项，也可以说「跳过」。"};
 const changed={...facts,[stage]:answer};
 if(stage==="amount")return q("stool",changed,answer==="ordinary"
   ?"平常分量也会胀，我记下了。接下来想知道排便有没有随之变化。"
   :answer==="large"?"明白，是吃撑了才胀。再看看排便有没有另外的变化，不把两件事先归到一起。"
   :"好，饭量这条先留空。我们可以先看排便有没有变化。");
 if(stage==="stool"&&answer==="loose")return q("energy",changed,"你说排便偏稀。再区分一下，是只在饭后想睡，还是平时也容易乏力。");
 return summarize(changed);
}

export function normalizeShortGuidedReply(value){
 if(typeof value!=="string")return null;
 const q=value.trim().replace(/[。！？!?]+$/u,"");
 return /^(?:偏稀|偏[干乾]|偏硬|正常|跳[过過]|[没沒]有|不累|乏力|便溏|有|[会會])$/u.test(q)?q:null;
}
