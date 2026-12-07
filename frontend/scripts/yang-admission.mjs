import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { catalogEntries, catalogVersion } from "../src/app/toolkits/yang/passages.ts";

export const digest = (p) => createHash("sha256")
  .update(JSON.stringify([p.id, p.title, p.chapter, p.edition, p.url, p.kind, p.rights, p.excerpt, p.locate, p.crossCheck ?? null]))
  .digest("hex");

export function admissionErrors(entries, manifest, version) {
  const errors = [];
  if (manifest.version !== version) errors.push("catalog version differs from the reviewed manifest");
  const ids = new Set();
  for (const entry of entries) {
    const { id, title, chapter, edition, url, kind, rights, excerpt, locate } = entry;
    if (!id || !/^[a-z0-9]+(?:-[a-z0-9]+)+$/u.test(id) || ids.has(id)) errors.push(`${id}: missing, invalid or duplicate ID`);
    ids.add(id);
    if (kind !== "古籍" || ![title, chapter, edition, excerpt, locate].every((v) => typeof v === "string" && v.trim()) ||
        typeof excerpt !== "string" || excerpt.length > 48 || typeof locate !== "string" || locate.length > 64) {
      errors.push(`${id}: incomplete metadata or unbounded text`);
    }
    try {
      const book = new URL(url);
      if (book.origin !== "https://jicheng.tw" || !book.pathname.startsWith("/tcm/book/") ||
          book.search || book.hash || book.username || book.password) errors.push(`${id}: unexpected book URL`);
    } catch { errors.push(`${id}: invalid URL`); }
    if (!["classical-heading-only", "public-domain-edition-cc0"].includes(rights)) errors.push(`${id}: absent or unapproved rights`);
    const recorded = manifest.passages?.[id];
    if (recorded !== digest(entry)) errors.push(`${id}: new or changed excerpt missing matching review`);
  }
  for (const id of Object.keys(manifest.passages ?? {})) {
    if (!ids.has(id)) errors.push(`${id}: reviewed excerpt missing from catalog`);
  }
  return errors;
}

export function checkPublishedCatalog() {
  const manifest = JSON.parse(readFileSync(new URL("./fixtures/yang-reviewed-catalog.json", import.meta.url), "utf8"));
  return admissionErrors(catalogEntries, manifest, catalogVersion);
}
