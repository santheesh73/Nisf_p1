// Helpers for "send me back where I was" after logging in.
export const DEFAULT_AFTER_LOGIN = "/generate/text";

// Only same-origin, absolute-path targets are allowed (blocks open redirects like //evil.example).
export const getSafeNext = (value) => {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return null;
  }
  if (value.startsWith("/login") || value.startsWith("/register")) return null;
  return value;
};

export const currentPath = (location) => `${location.pathname}${location.search || ""}${location.hash || ""}`;

export const buildLoginUrl = (location) => {
  const next = getSafeNext(currentPath(location));
  return next ? `/login?next=${encodeURIComponent(next)}` : "/login";
};

export const readNext = (search) => getSafeNext(new URLSearchParams(search).get("next"));
