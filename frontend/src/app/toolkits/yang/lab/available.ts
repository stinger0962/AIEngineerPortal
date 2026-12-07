// Both the link and routes use the same invariant; build-time flags alone do
// not make a lab route available on the production server.
export function readingLabAvailable() {
  return process.env.NODE_ENV === "development" && process.env.YANG_READING_LAB === "1";
}
