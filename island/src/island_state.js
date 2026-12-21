// island_state.js — pure presentation-state rules for the Island.
// NOT yet wired into island.js; wiring is a later step. No DOM, no Tauri.
// Rules mirror island.js (setState / restState / collapse / hover / karaStart /
// karaStop / renderApproval / notice / openCapture / closeCapture).
//
// 'dormant' is only an ALIAS for 'hidden' (small presence when idle); it is not a
// separate state, so existing behaviour is unchanged. normalize('dormant') -> 'hidden'.
//
// Events not handled by island.js (return the same state): 'minimize' and 'expand'
// are new (bubble has no island.js rule yet); 'notice' while in 'bubble' is ignored.
const IslandState = (() => {
  const STATES = ['hidden', 'peek', 'open', 'approval', 'karaoke', 'flash', 'capture', 'bubble'];
  // Highest first. Approval beats everything except an open capture (openCapture
  // refuses while approval, and a capture is never preempted by a notice). A
  // minimized voice session keeps 'bubble' as the rest state.
  const PRIORITY = ['capture', 'approval', 'flash', 'karaoke', 'peek', 'bubble', 'hidden'];

  const normalize = (s) => (s === 'dormant' ? 'hidden' : s);

  // island.js:128 — approval, karaoke, peek, hidden; plus bubble for a minimized voice session.
  function restState(ctx) {
    const c = ctx || {};
    if (c.queueLength > 0) return 'approval';
    if (c.karaokeOn) return 'karaoke';
    if (c.voiceActive && c.minimized) return 'bubble';
    return c.hovering ? 'peek' : 'hidden';
  }

  function next(state, event, ctx) {
    const s = normalize(state);
    const c = ctx || {};
    switch (event) {
      case 'hover_in':                       // island.js:694
        return s === 'hidden' ? 'peek' : s;
      case 'hover_out':                      // island.js:698 (hovering now false)
        return s === 'peek' ? restState({ ...c, hovering: false }) : s;
      case 'open_app':                       // island.js:534
        return c.queueLength > 0 ? 'approval' : 'open';
      case 'collapse':                       // island.js:129
        return restState(c);
      case 'approval_arrive':                // island.js:1519; renderApproval sets it even during capture
        return 'approval';
      case 'approval_answered': {            // island.js:1501-1502
        if (s !== 'approval') return s;
        if (c.queueLength > 0) return 'approval';
        return c.previous === 'open' ? 'open' : c.hovering ? 'peek' : 'hidden';
      }
      case 'karaoke_start':                  // island.js:289
        return s === 'hidden' || s === 'peek' || s === 'flash' ? 'karaoke' : s;
      case 'karaoke_stop':                   // island.js:295
        return s === 'karaoke' ? restState(c) : s;
      case 'notice':                         // island.js:1944-1947
        return s === 'approval' || s === 'capture' || s === 'open' ? s : 'flash';
      case 'notice_done':                    // island.js:1950
        return s === 'flash' ? restState(c) : s;
      case 'capture_start':                  // island.js:1969-1976
        return s === 'approval' ? s : 'capture';
      case 'capture_end': {                  // island.js:1983-1985
        if (s !== 'capture') return s;
        const p = normalize(c.previous) || 'hidden';
        if (p === 'open' || (p === 'bubble' && c.voiceActive)) return p;
        return c.hovering || p === 'peek' ? 'peek' : 'hidden';
      }
      case 'minimize':                       // new: no island.js rule
        return s === 'open' ? restState({ ...c, minimized: true }) : s;
      case 'expand':                         // new: no island.js rule
        return s === 'bubble' ? (c.queueLength > 0 ? 'approval' : 'open') : s;
      default:
        return s;
    }
  }

  return { STATES, PRIORITY, next, restState, normalize };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = IslandState;
if (typeof window !== 'undefined') window.IslandState = IslandState;
