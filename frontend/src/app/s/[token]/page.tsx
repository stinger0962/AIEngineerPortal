import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { API_BASE } from "@/lib/api";

interface Shared {
  title: string;
  youtube_url: string | null;
  has_subtitles: boolean;
}

type Params = { params: Promise<{ token: string }> };

/** The shared video, null when the link is off, or undefined when the server didn't answer. */
async function load(token: string): Promise<Shared | null | undefined> {
  try {
    const response = await fetch(`${API_BASE}/shared/${encodeURIComponent(token)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (response.status === 404) return null;
    return response.ok ? await response.json() : undefined;
  } catch {
    return undefined;
  }
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const video = await load((await params).token);
  const title = video?.title ?? "中文配音视频";
  const description = "中文配音版，点开就能看。";
  return {
    title: { absolute: title },
    description,
    // Only for people who were given the link.
    robots: { index: false, follow: false },
    referrer: "no-referrer",
    openGraph: { title, description, type: "video.other", locale: "zh_CN" },
    twitter: { card: "summary", title, description },
  };
}

export default async function SharedVideoPage({ params }: Params) {
  const { token } = await params;
  const video = await load(token);
  if (video === null) notFound();
  const base = `${API_BASE}/shared/${encodeURIComponent(token)}`;

  return (
    <main lang="zh-CN" className="mx-auto flex min-h-screen max-w-4xl flex-col justify-center gap-4 px-4 py-8">
      {video ? (
        <>
          <h1 className="font-display text-xl leading-snug text-ink sm:text-2xl">{video.title}</h1>
          <video controls playsInline preload="metadata" src={`${base}/video`} className="max-h-[75vh] w-full rounded-2xl bg-black shadow-panel">
            {video.has_subtitles && <track kind="subtitles" srcLang="zh" label="中文" src={`${base}/subtitles`} default />}
          </video>
          <p className="text-sm text-ink/60">
            中文旁白由 AI 翻译和配音。
            {video.youtube_url && (
              <a href={video.youtube_url} target="_blank" rel="noopener noreferrer" className="ml-1 underline hover:text-[#b9472f]">
                看原视频
              </a>
            )}
          </p>
        </>
      ) : (
        <p className="text-center text-ink/60">暂时打不开，请过一分钟刷新。</p>
      )}
    </main>
  );
}
