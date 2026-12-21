/*
 * Lumi for Firefox - content script.
 *
 * Runs inside the page and only ANSWERS messages from background.js:
 *   read   -> title, url, visible text (max 4000 chars) and a numbered list of actionable elements
 *   click  -> clicks element n from the last read
 *   type   -> types text into field n from the last read
 *   scroll -> scrolls the page up or down
 *   video  -> plays, pauses, seeks or changes the sound of the page's main video and says what happened
 *   like   -> likes the YouTube video on this page (only the one the user approved)
 *
 * It never sends page data anywhere on its own. It refuses to list, click or type into protected
 * fields (passwords, payment cards, ID numbers, one-time codes); those show as "Protected field".
 */
(function () {
  "use strict";

  const MAX_TEXT = 4000;
  const MAX_LABEL = 120;
  const MAX_HREF = 120;
  const MAX_TYPE = 500;
  const STALE = "That number is out of date. Ask Lumi to read the page again.";
  const PROTECTED = "Lumi does not fill protected fields like passwords or payment details.";

  const SELECTOR = [
    "a[href]", "button", "input", "textarea", "select",
    "[role=button]", "[role=link]", "[contenteditable=true]", "[contenteditable='']"
  ].join(",");

  const SENSITIVE_TYPES = new Set(["password", "hidden"]);
  const NON_TEXT_INPUTS = new Set([
    "hidden", "checkbox", "radio", "file", "range", "color", "image", "reset"
  ]);
  const SENSITIVE_AUTOCOMPLETE = /^(cc-|one-time-code|current-password|new-password)|ssn|bday/i;
  const SENSITIVE_WORDS = new RegExp(
    "card|cvv|cvc|iban|routing|account\\s*number|ssn|social\\s*security|passport|" +
    "licen[cs]e\\s*number|tax\\s*id|\\bpin\\b", "i");

  let elementMap = new Map();

  function clean(s) { return (s || "").replace(/\s+/g, " ").trim(); }

  function isVisible(el) {
    if (!el.isConnected) return false;
    if (el.closest("[hidden],[aria-hidden='true']")) return false;
    const st = getComputedStyle(el);
    if (st.display === "none" || st.visibility === "hidden" || st.visibility === "collapse") return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function labelFor(el) {
    const aria = el.getAttribute("aria-label");
    if (clean(aria)) return clean(aria);
    const lb = el.getAttribute("aria-labelledby");
    if (lb) {
      const t = lb.split(/\s+/).map(id => {
        const n = document.getElementById(id);
        return n ? n.textContent : "";
      }).join(" ");
      if (clean(t)) return clean(t);
    }
    if (el.labels && el.labels.length) {
      const t = clean(Array.from(el.labels).map(l => l.textContent).join(" "));
      if (t) return t;
    }
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l && clean(l.textContent)) return clean(l.textContent);
    }
    const tag = el.tagName.toLowerCase();
    if (tag === "input" && /^(button|submit|reset)$/i.test(el.type)) {
      if (clean(el.value)) return clean(el.value);
    }
    const text = clean(el.innerText || el.textContent);
    if (text && tag !== "input" && tag !== "textarea" && tag !== "select") return text;
    return clean(el.getAttribute("placeholder")) || clean(el.getAttribute("title")) ||
      clean(el.getAttribute("alt")) || "";
  }

  function isProtected(el) {
    const tag = el.tagName.toLowerCase();
    if (tag === "input" && SENSITIVE_TYPES.has((el.type || "").toLowerCase())) return true;
    const ac = el.getAttribute("autocomplete") || "";
    if (ac && ac.split(/\s+/).some(t => SENSITIVE_AUTOCOMPLETE.test(t))) return true;
    if (tag === "input" || tag === "textarea" || tag === "select") {
      const hay = [el.name, el.id, labelFor(el), el.getAttribute("placeholder")].join(" ");
      if (SENSITIVE_WORDS.test(hay)) return true;
    }
    return false;
  }

  function isTextField(el) {
    const tag = el.tagName.toLowerCase();
    if (tag === "textarea") return true;
    if (tag === "input") return !NON_TEXT_INPUTS.has((el.type || "text").toLowerCase());
    return el.isContentEditable;
  }

  function kindOf(el) {
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute("role");
    if (tag === "a" || role === "link") return "link";
    if (tag === "button" || role === "button" ||
        (tag === "input" && /^(button|submit|reset|image)$/i.test(el.type))) return "button";
    if (isTextField(el) || tag === "select") return "field";
    return "other";
  }

  function visibleText() {
    const parts = [];
    const walker = document.createTreeWalker(document.body || document.documentElement,
      NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          const p = node.parentElement;
          if (!p || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(p.tagName)) return NodeFilter.FILTER_REJECT;
          if (!clean(node.nodeValue)) return NodeFilter.FILTER_REJECT;
          return isVisible(p) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
        }
      });
    let total = 0;
    while (walker.nextNode() && total <= MAX_TEXT) {
      const t = clean(walker.currentNode.nodeValue);
      parts.push(t);
      total += t.length + 1;
    }
    return clean(parts.join(" ")).slice(0, MAX_TEXT);
  }

  function read() {
    elementMap = new Map();
    const elements = [];
    let n = 0;
    for (const el of document.querySelectorAll(SELECTOR)) {
      if (!isVisible(el)) continue;
      const prot = isProtected(el);
      const tag = el.tagName.toLowerCase();
      if (!prot && tag === "input" && (el.type || "").toLowerCase() === "hidden") continue;
      n += 1;
      elementMap.set(n, el);
      if (prot) {
        elements.push({ n, kind: "other", label: "Protected field", sensitive: true });
        continue;
      }
      const item = { n, kind: kindOf(el), label: labelFor(el).slice(0, MAX_LABEL) };
      if (item.kind === "link" && el.href) item.href = String(el.href).slice(0, MAX_HREF);
      elements.push(item);
    }
    return { title: document.title, url: location.href, text: visibleText(), elements };
  }

  function lookup(n) {
    const el = elementMap.get(Number(n));
    return el && el.isConnected ? el : null;
  }

  function click(n) {
    const el = lookup(n);
    if (!el) return { ok: false, error: STALE };
    if (isProtected(el)) return { ok: false, error: PROTECTED };
    el.scrollIntoView({ block: "center", inline: "nearest" });
    el.click();
    return { ok: true };
  }

  function type(n, text) {
    const el = lookup(n);
    if (!el) return { ok: false, error: STALE };
    if (isProtected(el)) return { ok: false, error: PROTECTED };
    if (!isTextField(el)) return { ok: false, error: "That item is not a text field." };
    const value = String(text == null ? "" : text).slice(0, MAX_TYPE);
    el.scrollIntoView({ block: "center", inline: "nearest" });
    el.focus();
    if (el.isContentEditable && el.tagName !== "INPUT" && el.tagName !== "TEXTAREA") {
      el.textContent = value;
    } else {
      // Use the native setter so React and similar frameworks see the change.
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, value);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return { ok: true };
  }

  function scroll(direction, amount) {
    const times = Number(amount);
    const pages = Number.isFinite(times) && times > 0 ? Math.min(times, 20) : 1;
    const sign = direction === "up" ? -1 : 1;
    window.scrollBy({ top: sign * pages * 0.8 * window.innerHeight, behavior: "auto" });
    return { ok: true };
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const onYouTube = () => /(^|\.)youtube\.com$/.test(location.hostname);
  const BLOCKED = "Firefox stopped the sound from starting, so the video is NOT playing. The user can allow it once " +
    "for this site: click the icon left of the address and set Autoplay to Allow Audio and Video.";

  function mainVideo() {
    const all = Array.from(document.querySelectorAll("video")).filter(v => isVisible(v) && v.readyState + v.networkState > 0);
    const size = (v) => { const r = v.getBoundingClientRect(); return r.width * r.height; };
    return all.sort((a, b) => (!b.paused - !a.paused) || size(b) - size(a))[0] || null;
  }

  function clock(s) {
    s = Math.max(0, Math.floor(s || 0));
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (x) => String(x).padStart(2, "0");
    return (h ? h + ":" + two(m) : m) + ":" + two(s % 60);
  }

  const loading = (v) => v.seeking || v.readyState < 3;

  function videoNote(v) {
    return (v.ended ? "Finished" : v.paused ? "Paused" : loading(v) ? "Still loading" : "Playing") + " at " + clock(v.currentTime) +
      (Number.isFinite(v.duration) ? " of " + clock(v.duration) : " (live)") +
      ", " + (v.muted ? "muted" : "volume " + Math.round(v.volume * 100) + "%") + ".";
  }

  function seekTo(v, t) {
    if (document.querySelector(".html5-video-player.ad-showing")) return "An ad is playing; the video can't be moved until it ends.";
    const end = Number.isFinite(v.duration) ? v.duration : (v.seekable.length ? v.seekable.end(v.seekable.length - 1) : 0);
    if (!end) return "This video can't be moved forward or back.";
    t = Math.max(0, Math.min(end, t));
    // On YouTube use its own player's seek, the same call its progress bar makes.
    const player = onYouTube() && v.closest(".html5-video-player");
    const page = player && player.wrappedJSObject;
    if (page && typeof page.seekTo === "function") page.seekTo(t, true);
    else v.currentTime = t;
    return "";
  }

  // While the window is full screen the YouTube player fills it; the rule stops by itself afterwards.
  const FULL_CSS = "@media (display-mode: fullscreen) {" +
    "#masthead-container { display: none !important; } #page-manager { margin-top: 0 !important; }" +
    "ytd-watch-flexy #full-bleed-container { height: 100vh !important; max-height: none !important; min-height: 0 !important; } }";
  let madeTheater = false;

  function theater(on) {
    const page = document.querySelector("ytd-watch-flexy"), b = document.querySelector(".ytp-size-button");
    if (!onYouTube() || !page || !b) return;
    if (!document.getElementById("lumi-full")) {
      const st = document.createElement("style");
      st.id = "lumi-full"; st.textContent = FULL_CSS;
      document.documentElement.appendChild(st);
    }
    const is = page.hasAttribute("theater");
    if (on && !is) { b.click(); madeTheater = true; }
    if (!on && is && madeTheater) b.click();
    if (!on) madeTheater = false;
  }

  // A global from the page's own inline script (ytInitialData, ytInitialPlayerResponse), read as data.
  function pageData(name) {
    for (const s of Array.from(document.querySelectorAll("script"))) {
      const t = s.textContent || "";
      if (t.indexOf(name + " = ") < 0) continue;
      const j = extractAssignedJson(t, name);
      if (j) return j;
    }
    return null;
  }

  // Chapters and the caption file's address. The add-on's background script fetches the captions
  // and matches the request; nothing here changes the page.
  function transcript() {
    if (!onYouTube()) return { ok: false, error: "Lumi can only read chapters and captions on YouTube." };
    const chapters = findChapters(pageData("ytInitialData") || {});
    const captionUrl = captionTrackUrl(pageData("ytInitialPlayerResponse") || {});
    return {
      ok: true,
      title: document.title.replace(/\s*-\s*YouTube\s*$/, ""),
      url: location.href,
      chapters,
      caption_url: captionUrl,
      note: chapters.length ? chapters.length + " chapters." : (captionUrl ? "No chapters; captions only." : "No chapters or captions on this page.")
    };
  }

  // Turns captions on or off with the player's own button, the same click a viewer makes.
  function setCaptions(on) {
    const b = document.querySelector(".ytp-subtitles-button");
    if (!b || b.getAttribute("aria-disabled") === "true") return "There are no captions for this video.";
    if ((b.getAttribute("aria-pressed") === "true") !== on) b.click();
    return "";
  }

  async function video(op, value) {
    const v = mainVideo();
    if (!v) return { ok: false, error: "There is no video on this page that Lumi can control." };
    const wasPlaying = !v.paused;
    let error = "";
    if (op === "play") {
      try { await Promise.race([v.play(), sleep(4000)]); }
      catch (e) { error = e && e.name === "NotAllowedError" ? BLOCKED : "The video would not start."; }
    } else if (op === "pause") v.pause();
    else if (op === "forward") error = seekTo(v, v.currentTime + value);
    else if (op === "back") error = seekTo(v, v.currentTime - value);
    else if (op === "goto") error = seekTo(v, value);
    else if (op === "mute") v.muted = true;
    else if (op === "unmute") v.muted = false;
    else if (op === "volume") { v.volume = value / 100; if (value > 0) v.muted = false; }
    else if (op === "rate") v.playbackRate = Math.min(3, Math.max(0.25, value));
    else if (op === "captions") error = setCaptions(value === 1);
    else if (op === "theater") {
      // The closest to full screen a page allows without the user's own click.
      theater(true);
      window.scrollTo(0, 0);
    } else if (op === "leave_full") {
      if (document.fullscreenElement) await document.exitFullscreen();
      theater(false);
    }
    if (error) return { ok: false, error };
    // Check as soon as the page shows the new state, not after a fixed half second (that wait was the whole
    // 0.5 s of every video command). Play and seeks poll until they take; the rest are set at once.
    const poll = async (done, capMs) => { for (let t = 0; t < capMs && !done(); t += 25) await sleep(25); };
    const seeks = op === "forward" || op === "back" || op === "goto";
    if (op === "play") await poll(() => !v.paused, 500);
    else if (seeks) await poll(() => !v.seeking, 500);
    else if (op === "unmute" || op === "volume") await sleep(150);   // the browser may pause a video it won't let play with sound
    else await sleep(40);
    if (op === "play" || seeks) for (let i = 0; i < 24 && !v.paused && loading(v); i++) await sleep(250);
    // Report what really happened, not what was asked.
    if (op === "play" && v.paused && !v.ended) return { ok: false, error: "The video is still paused; it did not start." };
    if (op === "pause" && !v.paused) return { ok: false, error: "The video is still playing; it did not pause." };
    if ((op === "unmute" || op === "volume") && wasPlaying && v.paused) return { ok: false, error: BLOCKED };
    return { ok: true, note: videoNote(v), position: Math.round(v.currentTime * 10) / 10, url: location.href };
  }

  function videoKey(href) {
    const u = new URL(href);
    return u.searchParams.get("v") || u.pathname;
  }

  async function like(expected) {
    if (!onYouTube()) return { ok: false, error: "Lumi can only like videos on YouTube." };
    const find = () => Array.from(document.querySelectorAll("like-button-view-model button, #segmented-like-button button")).find(isVisible);
    const b = find();
    if (!b) return { ok: false, error: "There is no Like button on this page." };
    if (videoKey(location.href) !== videoKey(expected)) return { ok: false, error: "The video changed since you approved it, so Lumi did not like it." };
    if (b.getAttribute("aria-pressed") === "true") return { ok: true, note: "You already liked this video." };
    b.click();
    await sleep(1200);
    const after = find();
    if (after && after.getAttribute("aria-pressed") === "true") return { ok: true, note: "Liked the video." };
    return { ok: false, error: "YouTube did not save the like. The user may need to sign in to YouTube." };
  }

  browser.runtime.onMessage.addListener((msg) => {
    try {
      // The background script sends {type: "lumi", action, args} (extension/firefox/background.js).
      if (!msg || msg.type !== "lumi") return undefined;
      const args = msg.args || {};
      switch (msg.action) {
        case "read": return Promise.resolve(read());
        case "click": return Promise.resolve(click(args.n));
        case "type": return Promise.resolve(type(args.n, args.text));
        case "scroll": return Promise.resolve(scroll(args.direction, args.amount));
        case "video": return video(args.op, args.value);
        case "transcript": return Promise.resolve(transcript());
        case "like": return like(args.url);
        default: return undefined;
      }
    } catch (e) {
      return Promise.resolve({ ok: false, error: "Lumi could not do that on this page." });
    }
  });
})();
