"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";

import { countVisit, getSnapshot, NotReady, type Snapshot } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

function Waiting({ error, onRetry }: { error: Error | null; onRetry: () => void }) {
  const loading = error instanceof NotReady ? error : null;
  return (
    <div className={`${styles.sky} ${styles.waiting}`}>
      {loading ? (
        <>
          <h1>{loading.total ? "正在准备历史数据" : "正在更新"}</h1>
          <p role="status">
            {Object.keys(loading.failed).length ? "上次下载没有完成，服务器会自动重试。" : loading.total ? "正在下载 2005 年以来的行情，需要 5 到 10 分钟。" : "网站刚升级，正在重新计算，需要几分钟。"}
            完成后自动打开，不用刷新。
          </p>
          {loading.total > 0 && (
            <>
              <progress max={loading.total} value={loading.done} aria-label="加载进度" />
              <p>已完成 {loading.done} / {loading.total} 份数据</p>
            </>
          )}
        </>
      ) : error ? (
        <><h1>暂时读不到数据</h1><p role="alert">{error.message}</p><button className={styles.button} onClick={onRetry}>重试</button></>
      ) : <p role="status">正在读取数据</p>}
    </div>
  );
}

/** 读取数据的外壳：读到之前显示进度或错误。 */
export function Page({ children, short = false }: { children: (data: Snapshot) => ReactNode; short?: boolean }) { // short：一屏多一点的短页，渐变铺满整页
  const { data, error, refetch } = useQuery({
    queryKey: ["sentiment"], queryFn: getSnapshot, staleTime: 300_000, retry: false,
    refetchInterval: (query) => (query.state.data ? false : 15_000),
  });
  const [last, setLast] = useState<Error | null>(null); // 重新请求时 error 会被清空，保留上一次的，避免画面闪动
  if (error && error !== last) setLast(error);
  useEffect(countVisit, []);
  return <main className={`${styles.page} ${short ? styles.short : ""}`}>{data ? children(data) : <Waiting error={error ?? last} onRetry={() => refetch()} />}</main>;
}
