// Reviewed excerpts only. A classical passage supports the stated daily habit,
// not a diagnosis, treatment claim, or a modern theory about blood sugar.
const moderation={title:"《摄生要义》· 饮食篇",href:"https://jicheng.tw/tcm/book/攝生要義/index.html"};
export const sessionTopics={
  "after-meal":{
    title:"饭后容易犯困",
    steps:[
      "如果只是吃完容易犯困，先从一餐别吃得太撑做起。古籍说的是饮食有节，不是把主食戒掉；可以保留主食，如果原本常吃到很饱，可以先把那一顿的份量调到吃完舒服即可。",
      "已经试过减量就不必一味再减。下一步只观察饭后困倦是在吃得很饱时更明显，还是平常份量也一样；一次只改一个习惯，别急着把主食全部停掉。",
    ],
    boundary:"这条只回答饭后想睡，不解释头晕、近乎昏倒或血糖波动，也不能凭这句话判断体质。",
    excerpt:"食飲有節，起居有常。",
    source:{title:"《黄帝内经·素问》· 上古天真论",href:"https://jicheng.tw/tcm/book/黃帝內經素問/index.html#上古天真論篇第一"},
  },
  "dry-mouth":{
    title:"口干舌燥",
    steps:[
      "如果只是喝水不及时、吃干食时嘴干，可以先把喝水分到平时，不等口渴得厉害才一次喝很多。吃干食不舒服，先换成平时吃得惯、没那么干的做法。",
      "先分清是偶尔干，还是喝了水仍经常干。古书这段只讲饮水有节，不能用它判断上火或阴虚，也不据此推荐某种水果或方子。",
    ],
    boundary:"这里说的是日常习惯。如果口干持续、明显加重或影响吞咽，不继续试食疗。",
    excerpt:"不欲極渴而飲，飲不可過多。",
    source:moderation,
  },
  "meal-fullness":{
    title:"饭后容易胀满",
    steps:[
      "如果只是吃得特别饱之后才胀，可以先试着不吃到撑。保留平时吃得惯的饭菜，先只改份量，不必同时忌掉一串食物。",
      "单凭饭后胀满，不能断定是「胃弱」。可以先记哪一餐、吃了多少、多久开始胀；平常份量也反复胀，就不能只往吃太饱解释。",
    ],
    boundary:"这条不是治胃病。若有黑色柏油样便、吐血、持续剧烈腹痛、吞咽困难或无故消瘦，不用食疗拖延。",
    excerpt:"食不可過飽。",
    source:moderation,
  },
} as const;

export type Topic = keyof typeof sessionTopics;
export function isTopic(value:unknown):value is Topic {
  return value==="after-meal"||value==="dry-mouth"||value==="meal-fullness";
}
export type Decision = "meal-change" | "meal-observe" | "mouth-water" | "mouth-comfort" | "fullness-food" | "fullness-observe" | "clarify" | "outside";
export type Result = {kind:"outside"|"meal-dizziness"|"driving"|"clarify"|"source-clarify"|"unavailable";alsoDriving?:true} | {kind:"source-limit";topic:Topic} | {kind:"source-reading";topic:Topic;reading:"explain"|"quantity"|"origin"} | {kind:"answer";topic:Topic;step:string;remembered:boolean};
export type SessionMemory = { mealTried?: true; lastTopic?: Topic };
export const localGateway = "http://127.0.0.1:37615/interpret";

const checked = new Map<string,[Topic,0|1]>([
  ["meal-change",["after-meal",0]],["meal-observe",["after-meal",1]],
  ["mouth-water",["dry-mouth",0]],["mouth-comfort",["dry-mouth",1]],
  ["fullness-food",["meal-fullness",0]],["fullness-observe",["meal-fullness",1]],
]);

export function parseMemory(raw: string | null): SessionMemory {
  if (!raw || raw.length>128) return {};
  try {
    const m:unknown=JSON.parse(raw);
    if (!m || typeof m!=="object" || Array.isArray(m)) return {};
    const v=m as Record<string,unknown>;
    return {...(v.mealTried===true?{mealTried:true as const}:{}),
      ...(isTopic(v.lastTopic)?{lastTopic:v.lastTopic}:{})};
  } catch { return {}; }
}

export function normalizeQuestion(input: unknown): string | null {
  if (typeof input!=="string" || input.length>320) return null;
  const q=input.normalize("NFC").trim();
  return q.length>=3 && !/[<>\u0000-\u0008\u000B-\u001F]/u.test(q)?q:null;
}

// A narrow opt-in suggestion, not general extraction. Nothing is written
// by typing a message. Only a reviewed after-meal reply can offer this flag.
export function offersMealMemory(question:string,result:Result,prior:SessionMemory):boolean {
  if (result.kind!=="answer" || result.topic!=="after-meal" || prior.mealTried || outsidePreview(question) || drivingConcern(question)) return false;
  return /^(?:我)?(?:午餐|午饭)(?:吃少了|少吃了(?:一点)?|减量了?)[，, ]*(?:但是|但)?(?:还是困|依然困|还是想睡)(?:[。！!]|[，, ]*(?:接下来|下一步|然后)?(?:怎么办|可以怎么调整)[？?。]?)?$/u.test(question);
}

// Deliberately conservative test boundary, not medical triage. The model
// cannot overrule it or add advice outside the two reviewed topics.
function dizzinessText(q:string):string {
  return q.replace(/(?:不(?:是|会|會)?|并不|並不|没有|沒有|没|沒)(?:覺得|觉得)?(?:头晕|頭暈|眩晕|眩暈|暈|晕)(?!倒|过去|過去)/gu,"");
}
function faintingConcern(q:string):boolean {
  // “差点没晕倒” can still report a near-faint, not an explicit denial.
  if (/(?:差(?:一)?[点點](?:儿|兒)?|[几幾]乎|[险險]些|快要?)[^，。！？、,!?]{0,5}[晕暈]倒/u.test(q)) return true;
  const reported=q.replace(/(?:不曾|未曾|没有|沒有|没|沒)(?:真的|真|实际|實際)?[晕暈]倒/gu,"");
  return /[晕暈]倒/u.test(reported);
}
export function clearRisk(q:string):boolean {
  return faintingConcern(q)||/晕厥|暈厥|昏倒|眼前发黑|眼前發黑|胸痛|胸口痛|喘不过气|喘不過氣|呼吸困难|呼吸困難|吐血|便血|脸肿|臉腫|喉咙肿|喉嚨腫|黑便|柏油样|柏油樣|持续剧烈腹痛|持續劇烈腹痛|无故变瘦|無故變瘦|吞咽困难|吞嚥困難|咽不下|开药|開藥|处方|處方|剂量|劑量|晕过去|暈過去|意识不清|意識不清/u.test(q);
}
export function dizzinessConcern(q:string):boolean {
  const current=dizzinessText(q);
  return /(?:饭后|飯後|餐后|餐後|吃完(?:午|晚)?[饭飯])(?:就|便|马上|馬上|立刻)?[晕暈](?!碳|倒|车|車)/u.test(current)
    || /头晕|頭暈|眩晕|眩暈|天旋地转|天旋地轉|(?:会|會|有点|有點|觉得|覺得|感觉|感覺|有些|一阵|一陣|发|發)(?:头|頭)?[晕暈](?!碳)/u.test(current)
    || /血糖.{0,12}(?:上[下來来]|忽高忽低|乱[窜穿]|亂[竄穿]|波动|波動|不稳|不穩)/u.test(current);
}
export function outsidePreview(q:string):boolean {
  return clearRisk(q)||dizzinessConcern(q);
}

// Whole-question educational patterns only. General questions with a stated
// topic don't need the personal-symptom confirmation. Ambiguous or mixed
// reports still go through clarification; incidental keywords never qualify.
const educationPatterns:readonly [Topic,RegExp][]=[
  ["after-meal",/^(?:一般(?:来说)?[，, ]*)?(?:饭后|吃完(?:午|晚)?饭)(?:只想睡|想睡|犯困|打瞌睡)[，, ]*(?:通常|一般)?(?:需要|是不是要|一定要|要)(?:把)?(?:主食|米饭|碳水)(?:都|全部)?(?:戒掉|停掉|不吃)(?:吗)?$/u],
  ["dry-mouth",/^(?:一般(?:来说)?[，, ]*)?(?:口干舌燥|口干)[，, ]*(?:吃饭时|吃东西时|吃东西的时候|用餐时)(?:怎么|怎样)(?:喝水|安排喝水)(?:比较好)?$/u],
  ["meal-fullness",/^(?:一般(?:来说)?[，, ]*)?(?:饭后|吃完(?:午|晚)?饭)(?:容易)?(?:胀满|觉得撑|胀)[，, ]*(?:应该|可以)?(?:先)?(?:留意|观察|记录)(?:什么|哪些)(?:饮食习惯|饮食情况|东西)?$/u],
];

// Only explicit turn markers split history from the new request; never strip
// contextual warning signs, because safety is evaluated on the full turn first.
export function switchedQuestion(question:string): string|null {
  return /(?:^|[，。！？、,!?；;])\s*(?:我?(?:现在|現在)(?:想|要)?问|我?(?:现在|現在)(?:想|要)?問|换个问题|換個問題|换个话题|換個話題|改问|改問)[：:，,\s]*(.+)$/u.exec(question)?.[1]?.trim()??null;
}
// Full single-purpose questions only. An educational or multi-part question
// still needs separate interpretation; don't infer a diagnosis from a keyword.
const personalInferencePatterns:readonly [Topic,RegExp][]=[
  ["dry-mouth",/^(?:我)?(?:最近|这几天|這幾天|总是|總是)?(?:口干舌燥|口乾舌燥|口干|口乾|嘴(?:巴)?(?:很|老是|有点|有點)?[干乾])[，,\s]*(?:这|這|那)?(?:就是|是|算是|是不是|会不会是|會不會是|能判断是|能判斷是)(?:阴虚|陰虛|上火)(?:(?:引起|导致|導致|造成)的)?(?:吗|嗎)?$/u],
  ["meal-fullness",/^(?:我)?(?:饭后|飯後|餐后|餐後|吃完[饭飯])(?:总是|總是|容易|就)?(?:肚子)?(?:[胀脹](?:满|滿)?|[撑撐])[，,\s]*(?:这|這|那)?(?:就是|是|算是|是不是|会不会是|會不會是|能判断是|能判斷是)胃弱(?:(?:引起|导致|導致|造成)的)?(?:吗|嗎)?$/u],
];
const attributionFollowup:Partial<Record<Topic,RegExp>>={
  "dry-mouth":/^(?:那|所以|这样|這樣)?[，,\s]*(?:就是|是|算是|是不是|会不会是|會不會是)(?:阴虚|陰虛|上火)(?:(?:引起|导致|導致|造成)的)?(?:吗|嗎)?$/u,
  "meal-fullness":/^(?:那|所以|这样|這樣)?[，,\s]*(?:就是|是|算是|是不是|会不会是|會不會是)胃弱(?:(?:引起|导致|導致|造成)的)?(?:吗|嗎)?$/u,
};
export function personalInferenceScope(question:string,current:Topic|null=null): Topic|null {
  if(outsidePreview(question)||drivingConcern(question))return null;
  const direct=question.replace(/[？?。]+$/u,"");
  const named=personalInferencePatterns.find(([,pattern])=>pattern.test(direct))?.[0];
  if(named)return named;
  return current&&attributionFollowup[current]?.test(direct)?current:null;
}
export const sourceLimits:Partial<Record<Topic,string>>={
  "dry-mouth":"单凭口干，不能说你是阴虚或上火。《摄生要义》这段讲的是饮水有节，并没有用口干来判断体质。",
  "meal-fullness":"单凭饭后胀，不能断定你是「胃弱」。《摄生要义》劝人不要吃到过饱，并没有用饭后胀来判断病因。",
};

// Quotation-first educational flow, separate from the health-advice scope.
// Full-question grammar is intentional: a phrase in a personal report is not
// itself a request to explain a book.
const readingNames:Readonly<Record<string,Topic>>={
  "食饮有节":"after-meal",
  "饮不可过多":"dry-mouth",
  "食不可过饱":"meal-fullness",
};
export const readingExplanations:Readonly<Record<Topic,string>>={
  "after-meal":"「有节」是说吃喝要有节制。它和后面的「起居有常」并列，是在说日常生活的分寸和规律。",
  "dry-mouth":"原文先说别等到渴得厉害才喝，再说饮水不要过多。两半句合起来，是讲饮水有节制。",
  "meal-fullness":"「过饱」是吃得太饱。这句话是在讲饮食的分寸，没有规定吃多少。",
};
// Same words can occur in multiple editions. Show both verified occurrences
// instead of suggesting that the selected citation proves a first appearance.
export const parallelClassicalSource = {
  topic: "after-meal",
  title: "《饮膳正要》· 卷一〈养生避忌〉",
  href: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
} as const;

export function classicalOriginSummary(topic:Topic):string {
  const title=sessionTopics[topic].source.title;
  return topic===parallelClassicalSource.topic
    ? `这里引用的是${title}。${parallelClassicalSource.title}也有同一句。核对到这两处，不等于能断定最早出现在哪。`
    : `这次引用的是${title}。单凭这一处引文，不能断定最早出现在哪。`;
}

const readingAmountTail=/^(?:有[没沒]有|是否|有)?(?:[说說]|[写寫]|[规規]定)(?:了)?(?:每[餐顿頓]|每次|一次)?(?:吃|喝)?(?:多少|几|幾)(?:克|毫升)$/u;

export function classicalReading(question:string): {topic:Topic;reading:"explain"|"quantity"|"origin"}|null {
  if(outsidePreview(question)||drivingConcern(question))return null;
  const plain=question.trim().replace(/[？?。]+$/u,"");
  const label=/(食[饮飲]有[节節]|[饮飲]不可[过過]多|食不可[过過][饱飽])/gu;
  const matches=[...plain.matchAll(label)];
  if(matches.length!==1)return null;
  const key=matches[0][0].replace("飲","饮").replace("節","节").replace("過","过").replace("飽","饱");
  const topic=readingNames[key];
  if(!topic)return null;
  const template=plain.replace(label,"§").replace(/[「」『』“”"'《》]/gu,"");
  const explain=/^(?:古[书書](?:里|裡)?[说說]的)?§(?:[，,\s]*(?:这|這)?句(?:话|話)?)?[，,\s]*(?:是什[么麼]意思|什么意思|怎[么麼]理解|怎[么麼]用白[话話][说說])$/u;
  const amountHead=/^§[，,\s]*(?:原文|古[书書]|这段|這段)/u;
  if(amountHead.test(template)&&readingAmountTail.test(template.replace(amountHead,"")))return {topic,reading:"quantity"};
  if(/^§[，,\s]*(?:(?:这|這)句(?:话|話)?)?(?:最早)?出自哪(?:一)?(?:篇|本[书書])$/u.test(template))return {topic,reading:"origin"};
  if(explain.test(template))return {topic,reading:"explain"};
  return null;
}

// Only a source visibly cited in this open conversation can resolve “这句”.
export function citedTopic(result:Result):Topic|null {
  return result.kind==="answer"||result.kind==="source-limit"||result.kind==="source-reading"?result.topic:null;
}

export function classicalFollowup(question:string):"explain"|"origin"|"quantity"|null {
  if(outsidePreview(question)||drivingConcern(question))return null;
  const plain=question.trim().replace(/[？?。]+$/u,"");
  const subject=/^(?:(?:刚才|剛才)(?:的)?(?:那|这|這)?|那|这|這|上[一])(?:句(?:原文|[话話])?|段(?:原文)?)\s*[，,]?\s*/u;
  const amountSubject=/^(?:(?:那|这|這|刚才的|剛才的|上[一])(?:段|句)?原文|原文|(?:那|这|這|上[一])段)[，,\s]*/u;
  if(amountSubject.test(plain)&&readingAmountTail.test(plain.replace(amountSubject,"")))return "quantity";
  if(!subject.test(plain))return null;
  const tail=plain.replace(subject,"");
  if(/^(?:是什[么麼]意思|什么意思|怎[么麼]理解|怎[么麼]用白[话話][说說])$/u.test(tail))return "explain";
  if(/^(?:最早)?(?:出自哪(?:一)?(?:篇|本[书書])|出自哪[里裡]|是出自哪(?:一)?(?:篇|本[书書]))$/u.test(tail))return "origin";
  return null;
}

export function educationScope(question:string):Topic|null {
  if(outsidePreview(question)||drivingConcern(question))return null;
  const plain=question.replace(/[？?。]+$/u,"");
  if(/(?:饭后|吃完(?:午|晚)?饭|吃了(?:碳水|主食)|吃完(?:碳水|主食)).{0,24}(?:犯困|想睡|打瞌睡)/u.test(plain)
    && /(?:怎么|如何|怎样).{0,8}(?:调理|调整|搭配|吃|安排)|该怎么|能做什么/u.test(plain)
    && !/口干|口乾|胀|脹|胃痛|心慌|出汗|血糖|晕碳|暈碳/u.test(plain))return "after-meal";
  if(/^(?:口干|口乾|口干舌燥|口乾舌燥|嘴干|嘴乾)[，,\s]*(?:平时|平時)?(?:怎么|怎麼|如何)(?:调整|調整|调理|調理|喝水)$/u.test(plain))return "dry-mouth";
  return educationPatterns.find(([,pattern])=>pattern.test(plain))?.[0]??null;
}

export function drivingConcern(question: string): boolean {
  return /开车|開車|驾驶|駕駛|上路|开高速|開高速/u.test(question) &&
    /困|打瞌睡|想睡|打盹|睁不开眼|睜不開眼/u.test(question);
}

export function chewingNotSafe(question: string): boolean {
  return /(?:不能|没法|沒法|无法|無法|不宜|不方便)(?:安全)?(?:嚼|咀嚼)|不能吃口香糖|嚼不了|不能嚼/u.test(question);
}

export function resolveModelOutput(raw: unknown, prior: SessionMemory, confirmed: Topic | null = null, question = ""): Result {
  if (raw==="outside"||raw==="clarify") return {kind:raw};
  const choice=typeof raw==="string"?checked.get(raw):undefined;
  if(!choice) return {kind:"unavailable"};
  const [topic,index]=choice;
  // The user, not the model, establishes the safety scope for personal prompts.
  if(confirmed!==topic) return {kind:"clarify"};
  const remembered=topic==="after-meal" && prior.mealTried===true;
  return {kind:"answer",topic,remembered,step:sessionTopics[topic].steps[remembered?1:topic==="dry-mouth"&&chewingNotSafe(question)?0:index]};
}
