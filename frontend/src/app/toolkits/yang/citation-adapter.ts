import { catalogVersion, retrievePassages } from "./passages.ts";

type Citations = ReturnType<typeof retrievePassages>;
type PublicCandidate = Readonly<{ id: string; chapter: string; excerpt: string }>;
export type CitationRequest = Readonly<{
  version: typeof catalogVersion;
  candidates: readonly PublicCandidate[];
}>;
export type CitationSelector = (request: CitationRequest) => string;

export type CitationLookup = Readonly<{
  status: "no_match" | "retrieved" | "validated_order" | "fallback";
  citations: Citations;
}>;

function parseOrder(value: unknown, candidates: Citations): Citations | null {
  if (typeof value !== "string" || value.length > 2048) return null;
  let result: unknown;
  try { result = JSON.parse(value); } catch { return null; }
  if (typeof result !== "object" || result === null || Array.isArray(result)) return null;
  const record = result as Record<string, unknown>;
  if (Object.keys(record).length !== 2 || record.version !== catalogVersion ||
      !Array.isArray(record.ids) || record.ids.length !== candidates.length ||
      !record.ids.every((id: unknown) => typeof id === "string")) return null;
  const ids: string[] = record.ids;
  if (new Set(ids).size !== candidates.length) return null;
  const byId = new Map<string, Citations[number]>(candidates.map((p) => [p.id, p]));
  if (!ids.every((id) => byId.has(id))) return null;
  return ids.map((id) => byId.get(id)!);
}

/**
 * A local, synchronous proof of the citation boundary. The selector can reorder
 * an already-reviewed result set, not replace or hide it. It receives no user
 * text, URL, user identifier, notes or private context. Renderer uses the
 * trusted catalog exclusively. No model/network is wired into the Portal.
 */
export function lookupCitations(question: string, choose?: CitationSelector): CitationLookup {
  const citations = retrievePassages(question);
  if (!citations.length) return { status: "no_match", citations };
  if (!choose) return { status: "retrieved", citations };
  const request: CitationRequest = Object.freeze({
    version: catalogVersion,
    candidates: Object.freeze(citations.map(({ id, chapter, excerpt }) => Object.freeze({ id, chapter, excerpt }))),
  });
  try {
    const validated = parseOrder(choose(request), citations);
    if (validated) return { status: "validated_order", citations: validated };
  } catch {
    // An offline adapter failure must not remove or fabricate citations.
  }
  return { status: "fallback", citations };
}
