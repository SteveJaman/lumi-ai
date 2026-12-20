/*
 * Lumi for Firefox - content script.
 *
 * Runs inside the page and only ANSWERS messages from background.js:
 *   read   -> title, url, visible text (max 4000 chars) and a numbered list of actionable elements
 *   click  -> clicks element n from the last read
 *   type   -> types text into field n from the last read
 *   scroll -> scrolls the page up or down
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
        default: return undefined;
      }
    } catch (e) {
      return Promise.resolve({ ok: false, error: "Lumi could not do that on this page." });
    }
  });
})();
