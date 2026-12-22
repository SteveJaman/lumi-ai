// The Markdown models write (bold, lists, headings, code, links), as DOM nodes. Text only ever goes
// in through textContent and links are http(s) only, so nothing in a reply can become markup.

const INLINE = /(`[^`\n]+`)|(\*\*[^\s*](?:[^\n]*?[^\s*])?\*\*)|(\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])/g;
const LOOKS = /(^|\n)\s{0,8}(#{1,4} |[-*] |\d{1,3}[.)] |```)|\*\*[^\s*]|`[^`\n]+`|https?:\/\//;

function el(tag, text) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  return n;
}
function link(href, text) {
  const a = el('a', text);
  a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
  return a;
}
function inline(parent, text) {
  let at = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > at) parent.append(text.slice(at, m.index));
    const t = m[0];
    if (m[1]) parent.append(el('code', t.slice(1, -1)));
    else if (m[2]) { const b = el('strong'); inline(b, t.slice(2, -2)); parent.append(b); }
    else if (m[3]) { const i = t.indexOf(']('); parent.append(link(t.slice(i + 2, -1), t.slice(1, i))); }
    else parent.append(link(t, t));
    at = m.index + t.length;
  }
  if (at < text.length) parent.append(text.slice(at));
  return parent;
}

/** True when `text` has something to format; plain chat stays plain text. */
export const looksLikeMarkdown = (text) => LOOKS.test(text);

/** Fill `box` with `text` rendered. */
export function renderMarkdown(box, text) {
  const lines = String(text).replace(/\r\n/g, '\n').split('\n');
  let para = null, lists = [];                       // lists: [{indent, node, item}]
  const flush = () => { para = null; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      const code = [];
      while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]);
      const pre = el('pre'); pre.append(el('code', code.join('\n')));
      box.append(pre); lists = []; flush();
      continue;
    }
    if (!line.trim()) { flush(); continue; }
    const head = line.match(/^\s{0,3}#{1,4}\s+(.+?)\s*#*$/);
    if (head) { const h = el('p'); h.className = 'md-h'; inline(h, head[1].replace(/^\*\*(.+)\*\*$/, '$1')); box.append(h); lists = []; flush(); continue; }
    if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { box.append(el('hr')); lists = []; flush(); continue; }
    const li = line.match(/^(\s*)([-*•]|\d{1,3}[.)])\s+(.*)$/);
    if (li) {
      const indent = li[1].replace(/\t/g, '    ').length, tag = /\d/.test(li[2]) ? 'ol' : 'ul';
      while (lists.length && lists[lists.length - 1].indent > indent) lists.pop();
      let top = lists[lists.length - 1];
      if (!top || top.indent < indent) {
        const node = el(tag);
        if (tag === 'ol') node.start = parseInt(li[2], 10);
        (top ? top.item : box).append(node);
        top = { indent, node, item: null };
        lists.push(top);
      }
      top.item = inline(el('li'), li[3]);
      top.node.append(top.item);
      flush();
      continue;
    }
    if (lists.length && /^\s/.test(line)) { const it = lists[lists.length - 1].item; it.append(el('br')); inline(it, line.trim()); continue; }
    lists = [];
    if (para) para.append(el('br')); else { para = el('p'); box.append(para); }
    inline(para, line);
  }
  return box;
}
