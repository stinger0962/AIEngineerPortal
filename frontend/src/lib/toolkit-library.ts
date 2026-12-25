"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";
import { useToolkitJobs } from "@/lib/toolkit-jobs";

/** What every 造 page shares: the finished items, the running jobs, and which of the
 *  two the phone shows. */
export function useToolkitLibrary<T extends { id: number }>(tool: string, listPath: string) {
  const [items, setItems] = useState<T[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [mobileTab, setMobileTab] = useState<"generate" | "library">("library");
  const newest = useRef(0);

  const load = useCallback(async (): Promise<{ count: number; grew: boolean }> => {
    const response = await fetch(`${API_BASE}${listPath}`, { cache: "no-store" });
    if (!response.ok) throw new Error(String(response.status));
    const data: T[] = await response.json();
    const latest = Math.max(0, ...data.map((item) => item.id));
    const grew = latest > newest.current;
    newest.current = latest;
    setItems(data);
    setLoadError(false);
    return { count: data.length, grew };
  }, [listPath]);

  const jobs = useToolkitJobs(tool, async () => {
    const { grew } = await load();
    if (grew) setMobileTab("library");
  });

  useEffect(() => {
    load()
      .then(({ count }) => count === 0 && setMobileTab("generate"))
      .catch(() => setLoadError(true));
  }, [load]);

  // Coming back while something is running (or failed): show that first.
  const hasJob = jobs.jobs.length > 0;
  useEffect(() => {
    if (hasJob) setMobileTab("generate");
  }, [hasJob]);

  const removeItem = useCallback((id: number) => setItems((prev) => prev.filter((item) => item.id !== id)), []);

  return { items, loadError, jobs, mobileTab, setMobileTab, removeItem };
}
