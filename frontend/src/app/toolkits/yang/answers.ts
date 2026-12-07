import { passages, type Source } from "./passages.ts";

export const sources = {
  ...passages,
  dry: { title: "美国国立牙颅面研究所：口干", chapter: "口干的原因与日常护理", url: "https://www.nidcr.nih.gov/health-info/dry-mouth", kind: "现代健康资料" },
  allergy: { title: "美国 FDA：食物过敏", chapter: "避免已知过敏原、查看食品标签", url: "https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies", kind: "现代健康资料" },
} satisfies Record<string, Source>;

type Answer = { title: string; note: string; citations: Source[]; demoTemplate?: "meal" };
const topics = [
  { questions: ["口干是不是阴虚？", "口干舌燥怎么办？", "口干"], answer: {
    title: "口干不能单凭一个症状判断为阴虚",
    note: "口干可能与药物或其他原因有关。可以先小口喝水；如果持续或反复出现，请找医生或牙医查原因。不要自行停药。",
    citations: [sources.dry],
  } },
  { questions: ["对梨过敏，可以尝试梨类食疗吗？", "对梨过敏能吃梨吗？"], answer: {
    title: "已知对梨过敏，不要尝试含梨的食疗",
    note: "古籍将梨列入食物条目，不代表它适合对梨过敏的人。避免含梨的食品，不要用少量试吃来判断安全性。",
    citations: [sources.pear, sources.allergy],
  } },
  { questions: ["古籍怎样看待日常饮食和作息？", "古籍怎么讲四时养生？", "饮食有节是什么意思？"], answer: {
    title: "古籍重视饮食有节、起居有常",
    note: "《饮膳正要》强调饮食和作息有规律；《素问》从四季变化谈起居。这些是传统养生观点，不是针对个人症状的医学建议。",
    citations: [sources.diet, sources.seasonal],
    demoTemplate: "meal",
  } },
] satisfies { questions: string[]; answer: Answer }[];

export const examples = topics.map(({ questions }) => questions[0]);

const normalize = (s: string) => s.normalize("NFKC").replace(/[\s，、。,.!?？；;：:]/g, "");

export function answerQuestion(question: string): Answer | null {
  // Opt-in preview: only editorially reviewed, exact questions. No fuzzy
  // match that could silently discard an allergy, a symptom or its qualifier.
  if (question.length > 160) return null;
  const key = normalize(question);
  return topics.find(({ questions }) => questions.some((q) => normalize(q) === key))?.answer ?? null;
}
