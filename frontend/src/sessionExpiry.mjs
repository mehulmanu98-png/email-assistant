const AUTH_PATHS_WITHOUT_SESSION_REDIRECT = new Set(["/auth/login", "/auth/me", "/auth/logout", "/auth/logout-all"]);

export function shouldHandleSessionExpiry(status, requestPath) {
  if (status !== 401 || typeof requestPath !== "string" || requestPath.trim() === "") return false;
  const path = requestPath.split("?", 1)[0].replace(/^\\/api(?=\\/)/, "");
  return path !== "" && !AUTH_PATHS_WITHOUT_SESSION_REDIRECT.has(path);
}
