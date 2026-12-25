// Which pasted links count as a YouTube video. Keep in step with youtube_video_id()
// in backend/app/services/podcast_service.py; the API turns every form into one
// plain watch link.
const VIDEO_ID = /^[a-zA-Z0-9_-]{11}$/;
const YOUTUBE_HOSTS = ["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"];

// Ends at Chinese punctuation, and at anything else a link can't hold unescaped.
const LINK = /https?:\/\/[!-~]+/gi;

/** Whether the text is, or contains, a link to a video: apps copy "标题 https://…，复制打开". */
export function isYoutubeVideoUrl(text: string): boolean {
  const links = (text.match(LINK) ?? []).map(trim);
  return (links.length > 0 ? links : [text.trim()]).some(isVideoLink);
}

/** Without the punctuation of the sentence around it. */
function trim(link: string): string {
  let end = link.length;
  const count = (char: string) => link.slice(0, end).split(char).length - 1;
  while (
    /[.,;:!?*'"<>]/.test(link[end - 1]) ||
    (link[end - 1] === ")" && count(")") > count("(")) ||
    (link[end - 1] === "]" && count("]") > count("["))
  ) end--;
  return link.slice(0, end);
}

function isVideoLink(link: string): boolean {
  if (!link || /\s/.test(link)) return false;
  let parsed: URL;
  try {
    parsed = new URL(/^https?:\/\//i.test(link) ? link : `https://${link}`);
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
