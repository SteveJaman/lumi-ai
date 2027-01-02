/* The feed under an open video (web/watch_browse.js): one source after another, a page at a time, nothing shown twice.
 * A source is `async (page) => ({ rows, next })`; `page` is '' the first time. No DOM here. */

export const feedKey = (r) => `${r.kind}:${r.id}`;

export function endlessFeed({ sources, skip = [], onRows, onState, tries = 5 }) {
  const seen = new Set(skip);
  let at = 0, page = '', empty = 0, stopped = false;
  const state = { busy: false, done: !sources.length, error: '' };
  async function more() {
    if (stopped || state.busy || state.done || state.error) return;
    state.busy = true;
    onState(state);
    try {
      // A few pages at most in one go when they bring nothing new.
      for (let n = 0; n < tries && at < sources.length; n++) {
        const d = await sources[at](page);
        if (stopped) return;
        const rows = (d.rows || []).filter((r) => !seen.has(feedKey(r)) && seen.add(feedKey(r)));
        empty = rows.length ? 0 : empty + 1;
        if (d.next && d.next !== page && empty < tries) page = d.next;
        else { at += 1; page = ''; empty = 0; }
        if (rows.length) { onRows(rows); break; }
      }
    } catch (e) { state.error = e.message; }
    state.busy = false;
    state.done = at >= sources.length;
    if (!stopped) onState(state);
  }
  return { state, more, retry() { state.error = ''; return more(); }, stop() { stopped = true; } };
}
