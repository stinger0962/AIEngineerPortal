// Which pasted links count as a YouTube video. Keep in step with youtube_video_id()
// in backend/app/services/podcast_service.py; the API turns every form into one
// plain watch link.
const VIDEO_ID = /^[a-zA-Z0-9_-]{11}$/;
const YOUTUBE_HOSTS = ["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"];

export function isYoutubeVideoUrl(url: string): boolean {
  const trimmed = url.trim();
  if (!trimmed || /\s/.test(trimmed)) return false;
  let parsed: URL;
  try {
    parsed = new URL(/^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`);
  } catch {
    return false;
  }
  if (parsed.username || parsed.password) return false;
  const path = parsed.pathname.split("/").filter(Boolean);
  let id: string | null = null;
  if (["youtu.be", "www.youtu.be"].includes(parsed.host) && path.length === 1) {
    id = path[0];
  } else if (YOUTUBE_HOSTS.includes(parsed.host)) {
    if (path.length === 1 && path[0].toLowerCase() === "watch") id = parsed.searchParams.get("v");
    else if (path.length === 2 && ["shorts", "live", "embed"].includes(path[0].toLowerCase())) id = path[1];
  }
  return id !== null && VIDEO_ID.test(id);
}
