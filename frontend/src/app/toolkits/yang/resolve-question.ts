import { answerQuestion } from "./answers.ts";
import { lookupCitations } from "./citation-adapter.ts";
import { explainClassicalPhrase } from "./classical-explanations.ts";
import type { Source } from "./passages.ts";

type Result = Readonly<{
  mode: "curated" | "explanation" | "source-only" | "no-match";
  title: string;
  note: string;
  citations: readonly Source[];
  demoTemplate?: "meal";
}>;

export function resolveQuestion(question: string): Result {
  const reviewed = answerQuestion(question);
  if (reviewed) return { mode: "curated", ...reviewed };
  const explanation = explainClassicalPhrase(question);
  if (explanation) return { mode: "explanation", ...explanation };
  const { citations } = lookupCitations(question);
  if (citations.length) return {
    mode: "source-only", title: "找到相关古籍原文", citations,
    note: "以下是历史资料，不是针对个人症状的养生或治疗建议。",
  };
  return {
    mode: "no-match", title: "没有找到匹配的资料或审核回答", citations: [],
    note: "可以试用示例，或输入书名查原文。样机不会猜测原因或给调理方案；遇到持续、加重或紧急的症状，请及时寻求专业医疗帮助。",
  };
}
