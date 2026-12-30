// The seasonal manager owns the calendar and the midnight wake-up.
export function celebrationTime(now) {
  const year = now.getFullYear();
  const midnight = new Date(year + 1, 0, 1);
  const remaining = midnight - now;
  if (remaining <= 60000) return { year: year + 1, remaining };
  if (now - new Date(year, 0, 1) < 5000) return { year, remaining: 0 };
  return { year: year + 1, remaining };
}

export async function claimMidnight(key, locks, storage, allowed) {
  if (!locks) return false;
  return locks.request(key, () => {
    if (!allowed() || storage.getItem(key)) return false;
    storage.setItem(key, 'shown');
    return true;
  });
}

let timer;
let toast;
let pending;
let generation = 0;

// Something you're watching, listening to, recording, or reading in a dialog. The app keeps hidden ones on the page, so only what shows or plays counts.
export function busy(doc = document) {
  if ([...doc.querySelectorAll('video, audio')].some((m) => !m.paused && !m.ended)) return true;
  return [...doc.querySelectorAll('.mp iframe, .call-stage, .is-rec, [role="dialog"], dialog[open]')].some((e) => e.getClientRects().length > 0);
}

export function cancelCelebration() {
  generation++;
  clearTimeout(timer);
  pending?.abort();
  toast?.remove();
  toast = null;
}

export function updateCelebration(user, preferences, active, home) {
  cancelCelebration();
  if (!active || !preferences.celebration || !preferences.motion || document.hidden) return;
  const run = generation;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const allowed = () => run === generation && !document.hidden && !motion.matches && home() && !document.fullscreenElement && !busy();
  const { year, remaining } = celebrationTime(new Date());
  if (remaining > 60000) {
    if (remaining < 86400000) {
      timer = setTimeout(() => updateCelebration(user, preferences, active, home), remaining - 60000);
    }
    return;
  }
  if (!allowed()) {                      // on another page, or busy: look again while the minute lasts
    timer = setTimeout(() => updateCelebration(user, preferences, active, home), 3000);
    return;
  }
  const key = 'lumi-midnight:' + user + ':' + year;
  const controller = new AbortController();
  pending = controller;
  const timeout = setTimeout(() => controller.abort(), 2500);
  fetch('/api/status', { credentials: 'same-origin', signal: controller.signal })
    .then(response => response.ok ? response.json() : null)
    .then(async status => {
      if (status?.seasonal_quiet !== false || !allowed()) return;
      const current = celebrationTime(new Date());
      if (current.year !== year || current.remaining > 60000) return;
      if (current.remaining === 0) {
        const won = await claimMidnight(key, navigator.locks, localStorage, allowed);
        if (!won || !allowed()) return;
      }
      toast = document.createElement('div');
      toast.className = 'year-toast';
      document.body.append(toast);
      if (current.remaining === 0) {
        toast.classList.add('celebrate');
        toast.setAttribute('role', 'status');
        toast.textContent = 'Happy ' + year + '!' + (preferences.celebrationGreeting
          ? ' Lumi and Lux wish you a wonderful year.' : '');
        timer = setTimeout(cancelCelebration, 4600);
        return;
      }
      toast.setAttribute('role', 'timer');
      const count = () => {
        const ms = new Date(year, 0, 1) - Date.now();
        if (!allowed() || ms <= 0) return cancelCelebration();
        toast.textContent = year + ' in ' + Math.ceil(ms / 1000) + 's';
        timer = setTimeout(count, ms % 1000 || 1000);
      };
      count();
    }).catch(() => {}).finally(() => clearTimeout(timeout));
}
