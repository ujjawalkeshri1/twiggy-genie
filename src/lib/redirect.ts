/** Only in-app paths are accepted as a post-login destination (prevents open redirects). */
export function safeRedirect(target: string | undefined): string {
  return target && target.startsWith("/") && !target.startsWith("//") && !target.includes("\\")
    ? target
    : "/";
}
