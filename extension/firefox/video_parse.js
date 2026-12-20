// Pure helpers for the Lumi Firefox add-on's video commands: chapters from YouTube's page data,
// caption tracks from its player response, and caption lines from the json3 caption file.
// No DOM and no browser APIs here, so they can be tested with plain Node
// (extension/firefox/test/video_parse_test.js). The page data is untrusted: every value is
// read as data and clipped.

function clip(s, n) {
  return String(s == null ? "" : s).slice(0, n);
}

function textOf(t) {
  if (!t) return "";
  if (typeof t.simpleText === "string") return t.simpleText;
  if (Array.isArray(t.runs)) return t.runs.map((r) => (r && typeof r.text === "string" ? r.text : "")).join("");
  return "";
}

// Chapter markers anywhere in YouTube's initial data: {title, start} in seconds, in order.
function findChapters(root, limit = 60) {
  const out = [];
  const seen = new Set();
  const stack = [{ node: root, depth: 0 }];
  while (stack.length && out.length < limit) {
    const { node, depth } = stack.pop();
    if (node === null || typeof node !== "object" || depth > 40) continue;
    if (Array.isArray(node)) {
      for (const x of node) stack.push({ node: x, depth: depth + 1 });
      continue;
    }
    const c = node.chapterRenderer;
    if (c && typeof c === "object") {
      const title = clip(textOf(c.title), 120).trim();
      const start = Number(c.timeRangeStartMillis) / 1000;
      if (title && Number.isFinite(start) && start >= 0 && !seen.has(start)) {
        seen.add(start);
        out.push({ title, start });
      }
    }
    for (const k of Object.keys(node)) stack.push({ node: node[k], depth: depth + 1 });
  }
  return out.sort((a, b) => a.start - b.start);
}

// The caption file URL for the English track (or the first one), json3 format. Only YouTube's own
// hosts are accepted.
function captionTrackUrl(playerResponse) {
  const r = playerResponse && playerResponse.captions && playerResponse.captions.playerCaptionsTracklistRenderer;
  const tracks = r && r.captionTracks;
  if (!Array.isArray(tracks) || !tracks.length) return "";
  const pick = tracks.find((t) => t && /^en/i.test(String(t.languageCode || ""))) || tracks[0];
  if (!pick || typeof pick.baseUrl !== "string") return "";
  let u;
  try {
    u = new URL(pick.baseUrl);
  } catch (e) {
    return "";
  }
  if (!/(^|\.)youtube\.com$/i.test(u.hostname)) return "";
  if (!u.searchParams.has("fmt")) u.searchParams.set("fmt", "json3");
  return u.toString();
}

// Caption lines from a json3 file: {start (seconds), text}, in order, empty lines dropped.
function parseJson3Captions(json) {
  const events = json && Array.isArray(json.events) ? json.events : [];
  const out = [];
  for (const ev of events) {
    if (!ev || !Array.isArray(ev.segs)) continue;
    const text = ev.segs.map((s) => (s && typeof s.utf8 === "string" ? s.utf8 : "")).join("").replace(/\s+/g, " ").trim();
    const start = Number(ev.tStartMs) / 1000;
    if (text && Number.isFinite(start) && start >= 0) out.push({ start, text: clip(text, 200) });
  }
  return out;
}

// The JSON object assigned to a global in a page's inline script ("var ytInitialData = {...};").
// Reads the braces with string awareness, so a "}" inside a string does not end it. null if absent.
function extractAssignedJson(text, name) {
  const src = String(text || "");
  const key = name + " = ";
  const at = src.indexOf(key);
  if (at < 0) return null;
  const start = src.indexOf("{", at + key.length);
  if (start < 0 || start - at > key.length + 4) return null;
  let depth = 0, inStr = false, esc = false;
  for (let i = start; i < src.length && i < start + 3000000; i++) {
    const ch = src[i];
    if (inStr) {
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') inStr = true;
    else if (ch === "{") depth++;
    else if (ch === "}") {
      depth--;
      if (depth === 0) {
        try { return JSON.parse(src.slice(start, i + 1)); } catch (e) { return null; }
      }
    }
  }
  return null;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { findChapters, captionTrackUrl, parseJson3Captions, extractAssignedJson, textOf, clip };
}
