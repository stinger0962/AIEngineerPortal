export function sessionPreview() {
  return process.env.NODE_ENV==="development" && process.env.YANG_SESSION_PREVIEW==="1";
}
