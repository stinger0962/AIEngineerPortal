export const revisionHeader="X-Portal-Revision";
export const answerModeHeader="X-Portal-Answer-Mode";
export type AnswerMode="reference"|"rules"|"local-model"|"guided";
export function normalizeRevision(value:unknown):string|null {
  return typeof value==="string"&&/^[a-f0-9]{40}$/u.test(value)?value:null;
}
export function normalizeAnswerMode(value:unknown):AnswerMode|null {
  return value==="reference"||value==="rules"||value==="local-model"||value==="guided"?value:null;
}
export function revisionLabel(value:string):string {return "r"+value.slice(0,7);}
export const answerModeLabels:Record<AnswerMode,string>={
  reference:"资料对照",rules:"直接答复", "local-model":"本地模型",guided:"逐轮追问",
};
