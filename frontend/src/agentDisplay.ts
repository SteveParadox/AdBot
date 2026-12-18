// Only call on intentionally public text fields. Never serialize raw memory,
// decisions, provider payloads, review internals or private receipt ledgers.
export function displayText(value: unknown) {
  if (typeof value !== "string") return typeof value === "number" ? String(value) : "";
  return value
    .replace(/<think(?:ing)?\b[^>]*>[\s\S]*?(?:<\/think(?:ing)?>|$)/gi, "[private]")
    .replace(/\b(?:bearer|authorization\s*:\s*basic)\s+[^\s"'<>]+/gi, "[redacted]")
    .replace(/\b(?:[\w-]{1,64}[_-])?(?:password|token|secret|api[_-]?key|signature)["']?\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,}]+)/gi, "[redacted]")
    .replace(/(https?:\/\/)[^/@\s]+@/gi, "$1[redacted]@");
}

export function units(n: number, noun: string) {
  return (Number.isFinite(n) ? n.toLocaleString() : "—") + " " + noun + (n === 1 ? "" : "s");
}

// Source links never receive credentials or trigger a request on render.
export function sourceLink(raw: string) {
  try {
    const url = new URL(raw);
    const decoded = decodeURIComponent(raw);
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password ||
        displayText(decoded) !== decoded || /[?&#](?:key|sig|auth)=/i.test(decoded)) return;
    return url.href;
  } catch { return; }
}

export function exportPath(id: string, artifact?: {format: string; download_url: string}) {
  const path = "/api/extraction/exports/" + id + "/download";
  if (artifact && ["csv", "json"].includes(artifact.format) && /^[a-zA-Z0-9_-]+$/.test(id) &&
      artifact.download_url === path) return path;
}

export function displayedSource(raw: string) {
  return sourceLink(raw) ?? "Source address withheld";
}
