// Checks for bot.js's local control API (127.0.0.1:BOT_CONTROL_PORT).
//
// The API can run JavaScript in the bot (minecraft_execute_skill), so it only answers Lumi:
//  - Host must be 127.0.0.1 / localhost (stops DNS rebinding);
//  - a request with an Origin header came from a web page: refused (Lumi's own calls never send one);
//  - every request carries X-Lumi-Token (or Authorization: Bearer) equal to MC_API_TOKEN, which
//    Lumi keeps in its .env and passes to bot.js. No token configured means nothing is allowed.
"use strict";

const crypto = require("crypto");

const LOCAL_HOSTS = new Set(["127.0.0.1", "localhost", "[::1]"]);

function hostOk(hostHeader) {
  if (!hostHeader) return false;
  const h = String(hostHeader).trim().toLowerCase();
  const name = h.startsWith("[") ? h.slice(0, h.indexOf("]") + 1) : h.split(":")[0];
  return LOCAL_HOSTS.has(name);
}

function sameToken(given, expected) {
  if (!given || !expected) return false;
  const a = Buffer.from(String(given));
  const b = Buffer.from(String(expected));
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function tokenFrom(headers) {
  const direct = headers["x-lumi-token"];
  if (direct) return String(direct).trim();
  const auth = String(headers["authorization"] || "");
  const m = /^Bearer\s+(.+)$/i.exec(auth);
  return m ? m[1].trim() : "";
}

// { ok: true } or { ok: false, status, error }.
function check(req, expectedToken) {
  const headers = req.headers || {};
  if (!hostOk(headers["host"])) return { ok: false, status: 403, error: "Host not allowed." };
  if (headers["origin"]) return { ok: false, status: 403, error: "Requests from web pages aren't allowed." };
  if (!expectedToken) return { ok: false, status: 401, error: "No MC_API_TOKEN set for bot.js; start it from Lumi." };
  if (!sameToken(tokenFrom(headers), expectedToken)) return { ok: false, status: 401, error: "Missing or wrong token." };
  return { ok: true };
}

module.exports = { check, hostOk, tokenFrom };
