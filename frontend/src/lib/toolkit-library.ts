"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";
import { useSignedIn } from "@/lib/owner";
import { useSubmit, useToolkitJobs, type ToolkitJob } from "@/lib/toolkit-jobs";

/** Ids of the two places the phone page moves to. */
export const FORM_ID = "toolkit-form";
export const JOBS_ID = "toolkit-jobs";

/** True while the form holds something that has not been submitted. */
function hasDraft(): boolean {
  const fields = document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(`#${FORM_ID} input, #${FORM_ID} textarea`);
  return [...fields].some((field) => field.type !== "checkbox" && field.value !== "");
}

/** Phones show one half of the page; computers show both, so nothing needs to move. */
function toTop() {
  if (!window.matchMedia("(min-width: 1024px)").matches) window.scrollTo(0, 0);
}

/** What every 造 page shares: the finished items, the running jobs, the state of the form,
 *  and which half of the page the phone shows. */
export function useToolkitLibrary<T extends { id: number }>(tool: string, listPath: string) {
  const [items, setItems] = useState<T[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [mobileTab, setMobileTab] = useState<"generate" | "library">("library");
  const [hasNew, setHasNew] = useState(false);
  const newest = useRef(0);
  const removed = useRef(new Set<number>());
  const sending = useRef(false);
  const shown = useRef(mobileTab);
  shown.current = mobileTab;

  const showForm = useCallback(() => {
    setMobileTab("generate");
    toTop();
  }, []);
  const showList = useCallback(() => {
    setMobileTab("library");
    toTop(); // where the newest item is
  }, []);

  const load = useCallback(async (): Promise<{ count: number; grew: boolean }> => {
    const response = await fetch(`${API_BASE}${listPath}`, { cache: "no-store" });
    if (!response.ok) throw new Error(String(response.status));
    const data: T[] = await response.json();
    const latest = Math.max(0, ...data.map((item) => item.id));
    const grew = latest > newest.current;
    newest.current = latest;
    setItems(data.filter((item) => !removed.current.has(item.id))); // the answer may be older than the deletion
    setLoadError(false);
    return { count: data.length, grew };
  }, [listPath]);

  // Show a finished item right away, unless that would pull the user out of something.
  const jobs = useToolkitJobs(tool, async (left: ToolkitJob[]) => {
    const { grew } = await load();
    if (!grew || shown.current === "library") return;
    if (left.some((job) => job.status !== "failed") || sending.current || hasDraft()) setHasNew(true);
    else showList();
  });
  const form = useSubmit(jobs);
  sending.current = form.sending !== null;

  useEffect(() => {
    if (mobileTab === "library") setHasNew(false);
  }, [mobileTab]);

  useEffect(() => {
    load()
      .then(({ count }) => count === 0 && setMobileTab("generate"))
      .catch(() => setLoadError(true));
  }, [load]);

  // The owner's unfinished jobs appear on signing in, which is no reason to leave the list.
  const justSignedIn = useRef(false);
  useSignedIn(
    useCallback(() => {
      justSignedIn.current = true;
      load().catch(() => undefined);
    }, [load]),
  );

  // Coming back while something is running (or failed): show that first.
  const hasJob = jobs.jobs.length > 0;
  useEffect(() => {
    if (hasJob && !justSignedIn.current) setMobileTab("generate");
    if (hasJob) justSignedIn.current = false;
  }, [hasJob]);

  const showJobs = useCallback(() => {
    setMobileTab("generate");
    // The jobs sit below the form, off a phone's screen.
    requestAnimationFrame(() => document.getElementById(JOBS_ID)?.scrollIntoView({ block: "center" }));
  }, []);

  const removeItem = useCallback((id: number) => {
    removed.current.add(id);
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  return { items, loadError, jobs, form, mobileTab, hasNew, showForm, showList, showJobs, removeItem };
}

export type ToolkitLibrary = Omit<ReturnType<typeof useToolkitLibrary>, "items" | "removeItem">;
