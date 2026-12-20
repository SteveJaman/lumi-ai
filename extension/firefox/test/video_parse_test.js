// Run with: node extension/firefox/test/video_parse_test.js
// Plain Node, no packages. Exits non-zero on the first failing check.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const h = require(path.join(__dirname, "..", "video_parse.js"));

let n = 0;
function check(name, fn) {
  fn();
  n += 1;
  console.log("ok " + n + " - " + name);
}

check("extractAssignedJson reads a page global, braces inside strings included", () => {
  const src = 'var x = 1; var ytInitialData = {"a": "} not the end {", "b": [1, {"c": 2}]}; var y = 2;';
  assert.deepEqual(h.extractAssignedJson(src, "ytInitialData"), { a: "} not the end {", b: [1, { c: 2 }] });
});

check("extractAssignedJson returns null when the name is absent or the JSON is broken", () => {
  assert.equal(h.extractAssignedJson("var other = {};", "ytInitialData"), null);
  assert.equal(h.extractAssignedJson('ytInitialData = {"a": ', "ytInitialData"), null);
});

check("findChapters finds chapter markers anywhere and sorts them by start", () => {
  const data = {
    deep: { list: [
      { chapterRenderer: { title: { simpleText: "Mix" }, timeRangeStartMillis: 300000 } },
      { chapterRenderer: { title: { runs: [{ text: "Intro" }] }, timeRangeStartMillis: 0 } },
    ] },
    bad: { chapterRenderer: { title: { simpleText: "No time" } } },
  };
  assert.deepEqual(h.findChapters(data), [{ title: "Intro", start: 0 }, { title: "Mix", start: 300 }]);
});

check("findChapters gives nothing for data with no chapters", () => {
  assert.deepEqual(h.findChapters({ a: [1, "x", null] }), []);
});

check("captionTrackUrl keeps only youtube.com https caption addresses and asks for json3", () => {
  const ok = h.captionTrackUrl({
    captions: { playerCaptionsTracklistRenderer: { captionTracks: [
      { baseUrl: "https://www.youtube.com/api/timedtext?v=abc&lang=de", languageCode: "de" },
      { baseUrl: "https://www.youtube.com/api/timedtext?v=abc&lang=en", languageCode: "en" },
    ] } },
  });
  assert.match(ok, /^https:\/\/www\.youtube\.com\/api\/timedtext/);
  assert.match(ok, /lang=en/);
  assert.match(ok, /fmt=json3/);
  const evil = h.captionTrackUrl({
    captions: { playerCaptionsTracklistRenderer: { captionTracks: [{ baseUrl: "https://evil.example/t", languageCode: "en" }] } },
  });
  assert.equal(evil, "");
  assert.equal(h.captionTrackUrl({}), "");
});

check("parseJson3Captions returns timed, non-empty lines", () => {
  const out = h.parseJson3Captions({ events: [
    { tStartMs: 1000, segs: [{ utf8: "hi" }, { utf8: " there" }] },
    { tStartMs: 2000, segs: [{ utf8: " " }] },
    { segs: [{ utf8: "untimed" }] },
  ] });
  assert.deepEqual(out, [{ start: 1, text: "hi there" }]);
});

console.log("all " + n + " checks passed");
