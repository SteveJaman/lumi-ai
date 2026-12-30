/* The Future Sight page's rules that need no page (web/master_duel_page.js draws them). tests/master_duel_page.test.mjs */

export const LINKS = { arrow: '→', plus: '+', equals: '=', or: 'or' };
export const IMPACTS = ['High', 'Medium', 'Low', 'Backfire', 'Unrated'];

export const stepText = cards => cards.map((c, i) =>
  c.name + (c.label ? ' (' + c.label + ')' : '') + (i + 1 < cards.length ? (LINKS[c.link] ? ' ' + LINKS[c.link] + ' ' : ', ') : '')).join('');

/* The same card listed twice is one picture with a count. */
export function counted(cards) {
  const out = new Map();
  for (const c of cards) {
    const key = c.id + '|' + (c.label || '');
    if (out.has(key)) out.get(key).count++;
    else out.set(key, { ...c, count: 1 });
  }
  return [...out.values()];
}

/* Branches in the place they leave the line: branchesAt(combo, 0) is before step 1. One past the last written
   step goes at the end, so none is lost. */
export function branchesAt(combo, number) {
  const last = combo.steps.length;
  return combo.alternatives.filter(b => Math.min(Math.max(b.after, 0), last) === number);
}

/* What the filter answered, in words that never call a line playable. */
export function matchNote(found) {
  if (!found || !found.match) return '';
  if (found.match === 'exact') return 'You have every documented starting card';
  if (found.match === 'partial') return 'Partial match, missing ' + found.missing.join(', ');
  return 'You have none of its starting cards';
}

export const hasFilters = f => !!(f.title.trim() || f.start.length || f.exclude_start.length || f.end.length
  || f.exclude.length || f.tags.length);

export function filterBody(f) {
  const ids = rows => rows.map(r => r.id);
  return { start: ids(f.start), exclude_start: ids(f.exclude_start), end: ids(f.end), exclude: ids(f.exclude),
    tags: [...f.tags], title: f.title.trim().slice(0, 80) };
}

export const noFilters = () => ({ title: '', start: [], exclude_start: [], end: [], exclude: [], tags: [], full: false });

/* The combos to list: [{combo, found}] in the server's order (closest first) when a filter is on. */
export function listedCombos(combos, result, full = false) {
  if (!result) return combos.map(combo => ({ combo, found: null }));
  const byId = new Map(combos.map(c => [c.id, c]));
  return result.filter(r => byId.has(r.id) && (!full || !r.match || r.match === 'exact'))
    .map(found => ({ combo: byId.get(found.id), found }));
}

/* [[impact, counters]] for the impacts that have any, after the filters. */
export function counterGroups(counters, impacts = [], text = '') {
  const said = text.trim().toLowerCase();
  const kept = counters.filter(c => (!impacts.length || impacts.includes(c.impact))
    && (!said || c.card.name.toLowerCase().includes(said)));
  return IMPACTS.map(impact => [impact, kept.filter(c => c.impact === impact)]).filter(([, rows]) => rows.length);
}

export const submissionsWith = (submissions, cardId) =>
  submissions.filter(s => [...s.counters, ...s.targets].some(c => c.id === cardId));

/* The rows holding the text, in one column (0 based) or any. The header row, when there is one, always stays. */
export function sheetRows(rows, text = '', column = -1, header = true) {
  const said = text.trim().toLowerCase();
  const head = header && rows.length ? rows[0] : null;
  const body = head ? rows.slice(1) : rows;
  const has = cell => String(cell ?? '').toLowerCase().includes(said);
  return { head, rows: said ? body.filter(r => (column < 0 ? r.some(has) : has(r[column]))) : body };
}

/* What Enter does in the deck search when nothing is highlighted: a name typed in full, or the only match.
   Anything that could mean several decks is left for you to pick. */
export function enterPick(suggestions) {
  if (suggestions.length === 1) return suggestions[0];
  return suggestions.find(s => s.match === 'exact') || null;
}

/* What Ask sends: only what is selected on screen. */
export function askBody(who, { deck, tab, combo, step, counter }, question = '') {
  const body = { ask: who, deck };
  if (tab === 'combos' && combo) {
    body.combo = combo;
    if (step) body.step = step;
  }
  if (tab === 'counters' && counter) body.counter = counter;
  if (question.trim()) body.question = question.trim().slice(0, 400);
  return body;
}

/* The bookmarks and searches the old page kept in this browser. null: nothing to move. */
export function oldKept(storage) {
  const read = key => {
    try {
      const value = JSON.parse(storage.getItem(key));
      return Array.isArray(value) ? value.filter(v => typeof v === 'string') : [];
    } catch {
      return [];
    }
  };
  let done;
  try { done = storage.getItem('fs-migrated'); } catch { return null; }
  const bookmarks = read('fs-bookmarks'), recent = read('fs-recent');
  return done || (!bookmarks.length && !recent.length) ? null : { bookmarks, recent };
}

export const safeLink = url => (/^https:\/\//i.test(String(url || '')) ? String(url) : '');
