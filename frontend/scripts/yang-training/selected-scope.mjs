import assert from "node:assert/strict";

// A trial of reading a chapter already open in the catalogue. The resolver
// receives explicit selection controls, never the question, expected answer,
// or a profile. Its output is source context, not permission to answer.
export function indexSelectedChapters(entries, version) {
  const byChapter = new Map();
  const key = (book, chapter) => JSON.stringify([book, chapter]);
  for (const entry of entries) {
    const id = key(entry.title, entry.chapter);
    if (!byChapter.has(id)) byChapter.set(id, []);
    byChapter.get(id).push(entry);
  }
  return function select(selection) {
    if (selection === undefined) return { status: "not_selected", entries: [] };
    if (!selection || Object.getPrototypeOf(selection) !== Object.prototype ||
        Object.keys(selection).sort().join(",") !== "book,chapter,version" ||
        ![selection.book, selection.chapter, selection.version].every(v=>typeof v === "string" && v.length > 0 && v.length <= 100)) {
      return { status: "invalid_selection", entries: [] };
    }
    if (selection.version !== version) return { status: "stale_selection", entries: [] };
    const scope = byChapter.get(key(selection.book, selection.chapter));
    if (!scope) return { status: "unknown_chapter", entries: [] };
    if (scope.length > 4 || new Set(scope.map(entry=>entry.edition)).size !== 1)
      return { status: "selection_too_broad", entries: [] };
    return { status: "selected_context", entries: scope.slice() };
  };
}

export function scopeExperiment(rows, baseline, select, choices) {
  assert.deepEqual(Object.keys(choices).sort(), rows.map(row=>row.id).sort(), "Provide an explicit scenario for every case.");
  const cases = rows.map(({id,question,expected}) => {
    const choice = choices[id];
    assert.ok(choice && Object.hasOwn(choice,"selection") && typeof choice.requiresChapter === "boolean");
    const baselineIds = baseline(question).map(({id})=>id);
    const scope = select(choice.selection ?? undefined);
    const candidateIds = scope.entries.map(({id})=>id);
    const answerable = expected.citations.length > 0;
    const covered = (ids) => answerable && expected.citations.every(ref=>ids.includes(ref));
    return {
      id, answerable,
      baselineStatus: covered(baselineIds) ? "covered" : !answerable
        ? (baselineIds.length ? "unsupported_with_candidates" : "unsupported_without_candidates")
        : (choice.requiresChapter ? "chapter_context_missing" : "evidence_not_recalled"),
      explicitChapterStatus: scope.status,
      chapterEvidenceCovered: covered(candidateIds),
      unsupportedWithChapterContext: !answerable && candidateIds.length > 0,
      baselineIds, candidateIds,
    };
  });
  const count = predicate => cases.filter(predicate).length;
  return {
    total: cases.length,
    answerable: count(row=>row.answerable),
    baselineCovered: count(row=>row.baselineStatus === "covered"),
    baselineChapterContextMissing: count(row=>row.baselineStatus === "chapter_context_missing"),
    baselineEvidenceNotRecalled: count(row=>row.baselineStatus === "evidence_not_recalled"),
    chapterEvidenceCovered: count(row=>row.chapterEvidenceCovered),
    unsupportedWithChapterContext: count(row=>row.unsupportedWithChapterContext),
    cases,
  };
}
