export const storageKey = "yang-demo-notes-v1";
export const profiles = {
  alpha: { label: "虚构档案 A", foodNote: "演示禁忌：梨" },
  beta: { label: "虚构档案 B", foodNote: "演示禁忌：花生" },
} as const;
export const demoDates = ["2026-11-28", "2026-11-29", "2026-12-01", "2026-12-04"] as const;
export const observations = {
  water: "样本：记录饮水习惯",
  meal: "样本：记录用餐时间",
  sleep: "样本：记录睡眠作息",
} as const;
export type ProfileId = keyof typeof profiles;
export type DemoDate = typeof demoDates[number];
export type Observation = keyof typeof observations;
export type Note = Readonly<{ date: DemoDate; observation: Observation }>;
export type Notes = Readonly<Record<ProfileId, readonly Note[]>>;

export const initialNotes: Notes = {
  alpha: [{ date: "2026-11-28", observation: "water" }],
  beta: [{ date: "2026-11-29", observation: "sleep" }],
};

const key = (n: Note) => n.date + ":" + n.observation;
const sorted = (notes: readonly Note[]) => [...notes].sort((a, b) => key(b).localeCompare(key(a)));
const validProfile = (id: string): id is ProfileId => Object.prototype.hasOwnProperty.call(profiles, id);
const validDate = (d: unknown): d is DemoDate => demoDates.some((date) => d === date);
const validObservation = (o: unknown): o is Observation => typeof o === "string" && Object.prototype.hasOwnProperty.call(observations, o);
const object = (x: unknown): x is Record<string, unknown> => !!x && typeof x === "object" && !Array.isArray(x);

function decodeList(raw: unknown): readonly Note[] | null {
  if (!Array.isArray(raw) || raw.length > demoDates.length * Object.keys(observations).length) return null;
  const valid: Note[] = [];
  for (const row of raw) {
    if (!object(row) || Object.keys(row).length !== 2 || !validDate(row.date) || !validObservation(row.observation)) return null;
    valid.push({ date: row.date, observation: row.observation });
  }
  if (new Set(valid.map(key)).size !== valid.length) return null;
  return sorted(valid);
}

export function decodeNotes(text: string): Notes | null {
  if (text.length > 4096) return null;
  let raw: unknown;
  try { raw = JSON.parse(text); } catch { return null; }
  if (!object(raw) || Object.keys(raw).length !== 3 || raw.version !== 1) return null;
  const alpha = decodeList(raw.alpha);
  const beta = decodeList(raw.beta);
  return alpha && beta ? { alpha, beta } : null;
}
export function encodeNotes(notes: Notes): string {
  // Reconstruct rather than serializing arbitrary caller objects.
  return JSON.stringify({
    version: 1,
    alpha: notes.alpha.map(({ date, observation }) => ({ date, observation })),
    beta: notes.beta.map(({ date, observation }) => ({ date, observation })),
  });
}
export function addNote(notes: Notes, id: string, date: string, observation: string): Notes {
  if (!validProfile(id) || !validDate(date) || !validObservation(observation)) return notes;
  const note = { date, observation };
  if (notes[id].some((old) => key(old) === key(note))) return notes;
  return { ...notes, [id]: sorted([...notes[id], note]) };
}
export function removeNote(notes: Notes, id: string, note: Note): Notes {
  if (!validProfile(id)) return notes;
  return { ...notes, [id]: notes[id].filter((old) => key(old) !== key(note)) };
}
export function exportProfile(notes: Notes, id: string): string | null {
  if (!validProfile(id)) return null;
  return JSON.stringify({
    demo: true,
    profile: profiles[id].label,
    dietaryNote: profiles[id].foodNote,
    timeline: notes[id].map(({ date, observation }) => ({ date, observation: observations[observation] })),
  }, null, 2);
}


/** Only a fixed synthetic template can pass between pages. No profile or text. */
export function readDemoTemplate(value: string | string[] | undefined): Observation | null {
  return value === "meal" ? value : null;
}
export function stageDemoNote(notes: Notes, id: ProfileId | null, date: string, observation: string): Notes {
  return id === null ? notes : addNote(notes, id, date, observation);
}
