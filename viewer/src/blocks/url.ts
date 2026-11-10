// The popup only follows web URLs and paths the app serves itself ("/..."),
// never javascript:, data: or protocol-relative ("//host") URLs. Python checks
// the same rule; this is the browser-side guard.
export function isSafeUrl(url: unknown): url is string {
  return typeof url === "string" && (/^https?:\/\//i.test(url) || (url.startsWith("/") && !url.startsWith("//")))
}
