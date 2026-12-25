// Keep the accepted URL forms consistent with the backend intake validator.
// A mobile Shorts share URL goes to the API unchanged; the API canonicalizes
// it before probing or downloading the video.
const YOUTUBE_RE = /^(?:https?:\/\/)?(?:(?:www\.|m\.)?youtube\.com\/(?:watch\?v=|shorts\/)|(?:www\.)?youtu\.be\/)([a-zA-Z0-9_-]{11})(?:[?&#][^\s]*)?$/i;

export function isYoutubeVideoUrl(url: string): boolean {
  return YOUTUBE_RE.test(url.trim());
}
