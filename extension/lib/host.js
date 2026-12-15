/**
 * Extract a normalized hostname from a URL string.
 * Only http: and https: URLs are accepted; incognito tabs and all other schemes return null.
 * Result is lower-cased, with leading "www." and trailing "." removed.
 */
export function extractHost(url, incognito = false) {
  if (incognito || !url || typeof url !== "string") {
    return null;
  }
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return null;
  }
  let host = parsed.hostname.toLowerCase().replace(/\.+$/, "");
  if (host.startsWith("www.")) {
    host = host.slice(4);
  }
  return host || null;
}
