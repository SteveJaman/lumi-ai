// Lumi Island: a transparent, always-on-top window at the top centre of
// the screen. The page (../src) decides the island's size per state and
// calls `fit`; the window is always exactly the island, so it never
// covers anything else. Lumi starts and stops this process itself
// (modules/island_manager.py).
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, LogicalPosition, LogicalSize, Manager, PhysicalPosition, WebviewWindow};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};

/// Resize the window to `width` x `height` (logical px), centred at the
/// top edge of the monitor it is on.
#[tauri::command]
fn fit(window: WebviewWindow, width: f64, height: f64) -> Result<(), String> {
    let width = width.clamp(40.0, 600.0);
    let height = height.clamp(4.0, 700.0);
    let monitor = window
        .current_monitor()
        .map_err(|e| e.to_string())?
        .or(window.primary_monitor().map_err(|e| e.to_string())?)
        .ok_or("no monitor")?;
    let scale = monitor.scale_factor();
    let size = monitor.size().to_logical::<f64>(scale);
    let pos = monitor.position().to_logical::<f64>(scale);
    window
        .set_size(LogicalSize::new(width, height))
        .map_err(|e| e.to_string())?;
    window
        .set_position(LogicalPosition::new(pos.x + (size.width - width) / 2.0, pos.y))
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// The per-launch secret Lumi put in this process's environment; the page
/// sends it as the first message on the socket. Empty when started by hand.
#[tauri::command]
fn island_token() -> String {
    std::env::var("LUMI_ISLAND_TOKEN").unwrap_or_default()
}

/// Where Lumi's approval/bridge socket listens. Lumi's island manager sets
/// LUMI_ISLAND_WS from its configured port; the default is the standard one.
#[tauri::command]
fn island_ws_url() -> String {
    std::env::var("LUMI_ISLAND_WS").unwrap_or_else(|_| "ws://127.0.0.1:5090/hitl".to_string())
}

// ── Quick Capture ─────────────────────────────────────────────────────
// A global hotkey focuses the island and tells the page to open its
// capture bar ("quick-capture" event). The page owns the bar; this side
// only registers the key and reads a file the user typed the path of.

const DEFAULT_SHORTCUT: &str = "Alt+Space";
const FALLBACK_SHORTCUT: &str = "Alt+Shift+Space";
const MAX_CAPTURE_BYTES: u64 = 25 * 1024 * 1024; // modules/knowledge.py MAX_BYTES
// The library's readable kinds: exactly modules/library_indexer.py SUPPORTED_EXTS
// (tests/test_island_capture_focus.py checks they match).
const CAPTURE_EXTS: &[&str] = &[
    "pdf", "docx", "doc", "txt", "md", "json", "csv", "log", "rst", "yaml", "yml", "toml", "ini",
    "cfg", "xml", "html", "css", "py", "js", "mjs", "ts", "tsx", "jsx", "java", "kt", "c", "h",
    "cpp", "hpp", "cs", "go", "rs", "rb", "php", "swift", "lua", "sql", "sh", "ps1", "bat",
];

fn open_capture(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("island") {
        let _ = window.show();
        let _ = window.set_focus();
    }
    let _ = app.emit("quick-capture", ());
}

/// Register the Quick Capture hotkey (replacing any earlier one). An empty
/// value means the default. If the key is taken by another app, logs it and
/// uses Alt+Shift+Space; returns the one actually registered.
#[tauri::command]
fn set_capture_shortcut(app: AppHandle, accel: String) -> Result<String, String> {
    let wanted = if accel.trim().is_empty() { DEFAULT_SHORTCUT } else { accel.trim() };
    let shortcut: Shortcut = wanted.parse().map_err(|e| format!("{wanted} isn't a shortcut: {e}"))?;
    let gs = app.global_shortcut();
    let _ = gs.unregister_all();
    match gs.register(shortcut) {
        Ok(()) => Ok(wanted.to_string()),
        Err(e) => {
            eprintln!("[island] {wanted} is unavailable ({e}); using {FALLBACK_SHORTCUT}");
            let fallback: Shortcut = FALLBACK_SHORTCUT.parse().map_err(|e| format!("{e}"))?;
            gs.register(fallback)
                .map_err(|e2| format!("{wanted} and {FALLBACK_SHORTCUT} are both taken ({e2})"))?;
            Ok(FALLBACK_SHORTCUT.to_string())
        }
    }
}

/// The bytes of a file whose absolute path was typed into Quick Capture, for
/// the page to send through the usual chunked library upload. "missing" when
/// there's no such file (the page then saves the text as a memory instead).
#[tauri::command]
fn read_capture_file(path: String) -> Result<tauri::ipc::Response, String> {
    let p = std::path::Path::new(path.trim());
    if !p.is_absolute() {
        return Err("missing".into());
    }
    let meta = std::fs::metadata(p).map_err(|_| "missing".to_string())?;
    if !meta.is_file() {
        return Err("missing".into());
    }
    let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("").to_ascii_lowercase();
    if !CAPTURE_EXTS.contains(&ext.as_str()) {
        return Err(format!("Lumi can't read .{ext} files yet"));
    }
    if meta.len() > MAX_CAPTURE_BYTES {
        return Err("it's over 25 MB".into());
    }
    std::fs::read(p).map(tauri::ipc::Response::new).map_err(|e| e.to_string())
}

// ── Desktop pet ───────────────────────────────────────────────────────
// A second small window ("pet", pet.html): Lumi floating on the desktop with a
// bubble showing what she's doing. It never takes clicks (click-through), so
// it can't cover anything you need. Lumi's bridge says where it belongs
// (modules/desktop_pet.py: corner / coding / chat); the island page passes
// that on with `pet_move`, which glides the window there on a worker thread
// so neither the UI thread nor the page waits on it.

const PET_W: f64 = 180.0;
const PET_H: f64 = 210.0;
const PET_MARGIN: f64 = 24.0;
const GLIDE_MS: u64 = 900;
const FRAME_MS: u64 = 16;
static GLIDE: AtomicU64 = AtomicU64::new(0); // bumped per move; an older glide stops
// Moving her yourself: the window ignores the mouse except over her (PET_HIT, the
// face's rectangle in CSS px, from pet.js). Once you've pressed and moved 4 px,
// pet.js calls pet_drag_begin and the window follows the cursor; on release
// (pet_drag_end) the island hears "pet-pinned" [x, y] and keeps her there.
// (An OS window drag doesn't start on this never-focused window.)
static PET_HIT: Mutex<Option<[f64; 4]>> = Mutex::new(None);
static PET_DRAG_FROM: Mutex<Option<(i32, i32)>> = Mutex::new(None); // window minus cursor
static PET_DRAGGING: AtomicBool = AtomicBool::new(false);
const HOVER_MS: u64 = 50;

/// CSS `cubic-bezier(0.25, 1, 0.5, 1)`: progress at time fraction `x` (0..1).
fn ease(x: f64) -> f64 {
    let (x1, y1, x2, y2) = (0.25, 1.0, 0.5, 1.0);
    let bez = |t: f64, a: f64, b: f64| {
        let u = 1.0 - t;
        3.0 * u * u * t * a + 3.0 * u * t * t * b + t * t * t
    };
    let x = x.clamp(0.0, 1.0);
    // x(t) only rises, so bisection finds the t for this x
    let (mut lo, mut hi) = (0.0_f64, 1.0_f64);
    for _ in 0..40 {
        let mid = (lo + hi) / 2.0;
        if bez(mid, x1, x2) < x { lo = mid } else { hi = mid }
    }
    bez((lo + hi) / 2.0, y1, y2)
}

/// Beside VS Code's terminal (spot "terminal"). `panel` and `win` are the
/// panel's and the editor window's rectangles [l, t, r, b]; `work` is the work
/// area [l, t, r, b] of the screen they're on; `w`/`h`/`m` the pet's size and
/// margin. All physical px. Just outside the window's right edge, level with
/// the panel, when there's room on the screen; otherwise inside the panel's
/// right end. Vertically centred on the panel, kept on screen.
fn beside_panel(panel: [i32; 4], win: [i32; 4], work: [i32; 4], w: i32, h: i32, m: i32) -> (i32, i32) {
    let x = if win[2] + m + w <= work[2] { win[2] + m } else { panel[2] - w - m };
    let y = panel[1] + (panel[3] - panel[1] - h) / 2;
    let x = x.clamp(work[0], (work[2] - w).max(work[0]));
    let y = y.clamp(work[1], (work[3] - h).max(work[1]));
    (x, y)
}

fn rect4(v: &Option<Vec<i32>>) -> Option<[i32; 4]> {
    match v.as_deref() {
        Some([l, t, r, b]) if r > l && b > t => Some([*l, *t, *r, *b]),
        _ => None,
    }
}

/// The work area [l, t, r, b] and scale of the screen containing (x, y).
fn screen_at(window: &WebviewWindow, x: i32, y: i32) -> Option<([i32; 4], f64)> {
    let monitors = window.available_monitors().ok()?;
    monitors.iter().find_map(|mon| {
        let a = mon.work_area();
        let r = [a.position.x, a.position.y, a.position.x + a.size.width as i32, a.position.y + a.size.height as i32];
        (x >= r[0] && x < r[2] && y >= r[1] && y < r[3]).then(|| (r, mon.scale_factor()))
    })
}

/// Top-left corner (physical px) of `spot` in the primary screen's work area
/// (the screen minus the taskbar).
fn pet_target(window: &WebviewWindow, spot: &str) -> Result<PhysicalPosition<i32>, String> {
    let monitor = window
        .primary_monitor()
        .map_err(|e| e.to_string())?
        .or(window.current_monitor().map_err(|e| e.to_string())?)
        .ok_or("no monitor")?;
    let scale = monitor.scale_factor();
    let area = monitor.work_area();
    let (ax, ay) = (area.position.x as f64, area.position.y as f64);
    let (aw, ah) = (area.size.width as f64, area.size.height as f64);
    let (w, h, m) = (PET_W * scale, PET_H * scale, PET_MARGIN * scale);
    let (x, y) = match spot {
        // top-right, below the island's row so the two never overlap
        "coding" => (ax + aw - w - m, ay + m + 48.0 * scale),
        "chat" => (ax + (aw - w) / 2.0, ay + ah - h - m),
        _ => (ax + aw - w - m, ay + ah - h - m),
    };
    Ok(PhysicalPosition::new(x.round() as i32, y.round() as i32))
}

/// Where you dropped her, if it's still on a screen (a monitor may have gone).
fn pinned_at(window: &WebviewWindow, at: &Option<Vec<i32>>) -> Option<PhysicalPosition<i32>> {
    match at.as_deref() {
        Some([x, y]) => screen_at(window, *x + 20, *y + 20).map(|_| PhysicalPosition::new(*x, *y)),
        _ => None,
    }
}

/// Is the cursor (physical px) over her? `hit` is the face in CSS px inside the window.
fn over_pet(cursor: (f64, f64), win: (f64, f64), scale: f64, hit: [f64; 4]) -> bool {
    let (x, y) = ((cursor.0 - win.0) / scale, (cursor.1 - win.1) / scale);
    x >= hit[0] && x <= hit[2] && y >= hit[1] && y <= hit[3]
}

#[tauri::command]
fn pet_hit(rect: Vec<f64>) -> Result<(), String> {
    match rect.as_slice() {
        [l, t, r, b] if r > l && b > t && rect.iter().all(|v| v.is_finite()) => {
            *PET_HIT.lock().map_err(|e| e.to_string())? = Some([*l, *t, *r, *b]);
            Ok(())
        }
        _ => Err("bad rect".into()),
    }
}

/// Is the left mouse button down right now? (Ends a drag even if the page never
/// hears the release.)
#[cfg(windows)]
fn left_button_down() -> bool {
    #[link(name = "user32")]
    extern "system" {
        fn GetAsyncKeyState(key: i32) -> i16;
    }
    // VK_LBUTTON; the high bit is "down now". Swapped buttons are physical-left here.
    unsafe { GetAsyncKeyState(0x01) as u16 & 0x8000 != 0 }
}

#[cfg(not(windows))]
fn left_button_down() -> bool {
    true
}

#[tauri::command]
fn pet_drag_begin(app: AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("pet").ok_or("no pet window")?;
    GLIDE.fetch_add(1, Ordering::SeqCst); // stop any glide under the cursor
    let at = window.outer_position().map_err(|e| e.to_string())?;
    let c = app.cursor_position().map_err(|e| e.to_string())?;
    let offset = (at.x - c.x.round() as i32, at.y - c.y.round() as i32);
    *PET_DRAG_FROM.lock().map_err(|e| e.to_string())? = Some(offset);
    if PET_DRAGGING.swap(true, Ordering::SeqCst) {
        return Ok(()); // already following
    }
    // Follow the real cursor (the page's own screen coordinates go stale once its
    // window moves) until pet_drag_end.
    std::thread::spawn(move || {
        while PET_DRAGGING.load(Ordering::SeqCst) {
            if !left_button_down() {
                let _ = pet_drag_end(app.clone()); // let go where the page didn't see it
                break;
            }
            let off = PET_DRAG_FROM.lock().ok().and_then(|o| *o);
            if let (Some((ox, oy)), Ok(c)) = (off, app.cursor_position()) {
                let _ = window.set_position(PhysicalPosition::new(c.x.round() as i32 + ox, c.y.round() as i32 + oy));
            }
            std::thread::sleep(Duration::from_millis(8));
        }
    });
    Ok(())
}

#[tauri::command]
fn pet_drag_end(app: AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("pet").ok_or("no pet window")?;
    let was = PET_DRAG_FROM.lock().map_err(|e| e.to_string())?.take();
    PET_DRAGGING.store(false, Ordering::SeqCst);
    if was.is_some() {
        let at = window.outer_position().map_err(|e| e.to_string())?;
        let _ = app.emit_to("island", "pet-pinned", [at.x, at.y]);
        let _ = app.emit_to("pet", "pet-pinned", [at.x, at.y]);
    }
    let _ = app.emit_to("pet", "pet-dropped", ());
    Ok(())
}

#[tauri::command]
fn pet_move(
    app: AppHandle,
    spot: String,
    instant: bool,
    panel: Option<Vec<i32>>,
    window_rect: Option<Vec<i32>>,
    at: Option<Vec<i32>>,
) -> Result<(), String> {
    let window = app.get_webview_window("pet").ok_or("no pet window")?;
    if PET_DRAGGING.load(Ordering::SeqCst) {
        return Ok(()); // you're holding her: don't pull her away
    }
    let pinned = if spot == "pinned" { pinned_at(&window, &at) } else { None };
    let beside = match (spot.as_str(), rect4(&panel), rect4(&window_rect)) {
        ("terminal", Some(p), Some(w)) => {
            screen_at(&window, (p[0] + p[2]) / 2, (p[1] + p[3]) / 2).map(|(work, scale)| {
                let (x, y) = beside_panel(
                    p, w, work,
                    (PET_W * scale).round() as i32, (PET_H * scale).round() as i32, (PET_MARGIN * scale / 2.0).round() as i32,
                );
                PhysicalPosition::new(x, y)
            })
        }
        _ => None,
    };
    let to = match pinned.or(beside) {
        Some(pos) => pos,
        None => pet_target(&window, if spot == "terminal" || spot == "pinned" { "coding" } else { &spot })?,
    };
    let id = GLIDE.fetch_add(1, Ordering::SeqCst) + 1;
    let from = window.outer_position().unwrap_or(to);
    if instant || from == to {
        window.set_position(to).map_err(|e| e.to_string())?;
        let _ = app.emit_to("pet", "pet-arrived", spot);
        return Ok(());
    }
    let _ = app.emit_to("pet", "pet-moving", spot.clone());
    std::thread::spawn(move || {
        let start = Instant::now();
        let total = Duration::from_millis(GLIDE_MS);
        loop {
            if GLIDE.load(Ordering::SeqCst) != id {
                return; // a newer move took over
            }
            let t = start.elapsed().as_secs_f64() / total.as_secs_f64();
            let e = ease(t);
            let x = from.x as f64 + (to.x - from.x) as f64 * e;
            let y = from.y as f64 + (to.y - from.y) as f64 * e;
            let _ = window.set_position(PhysicalPosition::new(x.round() as i32, y.round() as i32));
            if t >= 1.0 {
                break;
            }
            std::thread::sleep(Duration::from_millis(FRAME_MS));
        }
        let _ = app.emit_to("pet", "pet-arrived", spot);
    });
    Ok(())
}

#[tauri::command]
fn pet_show(app: AppHandle, show: bool) -> Result<(), String> {
    let window = app.get_webview_window("pet").ok_or("no pet window")?;
    if show {
        window.show().map_err(|e| e.to_string())
    } else {
        window.hide().map_err(|e| e.to_string())
    }
}

// ── Voice bubble ──────────────────────────────────────────────────────
// A third small window ("bubble", bubble.html): the minimized voice session. The
// island page shows it while a voice session is live and the island is hidden,
// and sends it the latest voice_state (event "voice-state"). Click expands the
// island (bubble_expand); press-and-move drags it like the pet (bubble_drag_*),
// following the real cursor from a worker thread.
static BUBBLE_DRAG_FROM: Mutex<Option<(i32, i32)>> = Mutex::new(None);
static BUBBLE_DRAGGING: AtomicBool = AtomicBool::new(false);
static BUBBLE_PLACED: AtomicBool = AtomicBool::new(false); // placed once: later shows keep its spot

#[tauri::command]
fn bubble_show(app: AppHandle, show: bool) -> Result<(), String> {
    let window = app.get_webview_window("bubble").ok_or("no bubble window")?;
    if !show {
        return window.hide().map_err(|e| e.to_string());
    }
    if !BUBBLE_PLACED.swap(true, Ordering::SeqCst) {
        // First time: bottom-right of the work area, above the taskbar.
        if let Ok(Some(m)) = window.primary_monitor() {
            let wa = m.work_area();
            let size = window.outer_size().map_err(|e| e.to_string())?;
            let x = wa.position.x + wa.size.width as i32 - size.width as i32 - 24;
            let y = wa.position.y + wa.size.height as i32 - size.height as i32 - 24;
            let _ = window.set_position(PhysicalPosition::new(x, y));
        }
    }
    window.show().map_err(|e| e.to_string())
}

#[tauri::command]
fn bubble_expand(app: AppHandle) -> Result<(), String> {
    if let Some(w) = app.get_webview_window("bubble") {
        let _ = w.hide();
    }
    let _ = app.emit_to("island", "bubble-expand", ());
    Ok(())
}

#[tauri::command]
fn bubble_drag_begin(app: AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("bubble").ok_or("no bubble window")?;
    let at = window.outer_position().map_err(|e| e.to_string())?;
    let c = app.cursor_position().map_err(|e| e.to_string())?;
    let offset = (at.x - c.x.round() as i32, at.y - c.y.round() as i32);
    *BUBBLE_DRAG_FROM.lock().map_err(|e| e.to_string())? = Some(offset);
    if BUBBLE_DRAGGING.swap(true, Ordering::SeqCst) {
        return Ok(());
    }
    std::thread::spawn(move || {
        while BUBBLE_DRAGGING.load(Ordering::SeqCst) {
            if !left_button_down() {
                let _ = bubble_drag_end(app.clone());
                break;
            }
            let off = BUBBLE_DRAG_FROM.lock().ok().and_then(|o| *o);
            if let (Some((ox, oy)), Ok(c)) = (off, app.cursor_position()) {
                let _ = window.set_position(PhysicalPosition::new(c.x.round() as i32 + ox, c.y.round() as i32 + oy));
            }
            std::thread::sleep(Duration::from_millis(8));
        }
    });
    Ok(())
}

#[tauri::command]
fn bubble_drag_end(app: AppHandle) -> Result<(), String> {
    BUBBLE_DRAG_FROM.lock().map_err(|e| e.to_string())?.take();
    BUBBLE_DRAGGING.store(false, Ordering::SeqCst);
    let _ = app.emit_to("bubble", "bubble-dropped", ());
    Ok(())
}

// ── Hub shortcuts ─────────────────────────────────────────────────────
// Open a link in the user's default browser (never inside the island).
// Only plain http(s) URLs: a page that went wrong can't use this to start a
// program or open a local file. The URL is passed as one argument to the
// OS opener, never through a shell, so characters like & stay inside it.

const MAX_URL_LEN: usize = 2048;

fn check_external_url(url: &str) -> Result<&str, String> {
    let u = url.trim();
    if u.is_empty() || u.len() > MAX_URL_LEN {
        return Err("That link is empty or too long.".into());
    }
    if u.chars().any(|c| c.is_control() || c.is_whitespace() || c == '"') {
        return Err("A link can't contain spaces or quotes.".into());
    }
    let lower = u.to_ascii_lowercase();
    let rest = if let Some(r) = lower.strip_prefix("https://") {
        r
    } else if let Some(r) = lower.strip_prefix("http://") {
        r
    } else {
        return Err("Only http and https links can be opened.".into());
    };
    let host = rest.split(|c| c == '/' || c == '?' || c == '#').next().unwrap_or("");
    if host.is_empty() || host.contains('@') {
        return Err("That isn't a web address.".into());
    }
    Ok(u)
}

#[tauri::command]
fn open_external_url(url: String) -> Result<(), String> {
    let u = check_external_url(&url)?;
    #[cfg(target_os = "windows")]
    let mut cmd = {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        let mut c = std::process::Command::new("rundll32.exe");
        c.arg("url.dll,FileProtocolHandler").arg(u).creation_flags(CREATE_NO_WINDOW);
        c
    };
    #[cfg(target_os = "macos")]
    let mut cmd = {
        let mut c = std::process::Command::new("open");
        c.arg(u);
        c
    };
    #[cfg(all(unix, not(target_os = "macos")))]
    let mut cmd = {
        let mut c = std::process::Command::new("xdg-open");
        c.arg(u);
        c
    };
    cmd.spawn().map(|_| ()).map_err(|e| format!("Couldn't open the browser: {e}"))
}

#[cfg(test)]
mod tests {
    use super::{beside_panel, check_external_url, ease, over_pet};

    #[test]
    fn cursor_over_her_face() {
        let hit = [30.0, 84.0, 150.0, 204.0]; // the face in CSS px
        // window at (1700, 800), scale 1.25: the face spans x 1737.5..1887.5, y 905..1055
        assert!(over_pet((1800.0, 1000.0), (1700.0, 800.0), 1.25, hit));
        assert!(!over_pet((1720.0, 1000.0), (1700.0, 800.0), 1.25, hit)); // left of her
        assert!(!over_pet((1800.0, 850.0), (1700.0, 800.0), 1.25, hit)); // the bubble area
    }

    #[test]
    fn beside_the_terminal() {
        let work = [0, 0, 1920, 1032];
        // a maximised VS Code: no room outside, so inside the panel's right end, centred on it
        let (x, y) = beside_panel([352, 639, 1916, 1004], [-8, -8, 1928, 1040], work, 180, 210, 12);
        assert_eq!(x, 1916 - 180 - 12);
        assert_eq!(y, 639 + (1004 - 639 - 210) / 2);
        // a window with room on its right: just outside it, level with the panel
        let (x, y) = beside_panel([100, 600, 1200, 900], [90, 50, 1210, 920], work, 180, 210, 12);
        assert_eq!((x, y), (1222, 600 + (300 - 210) / 2));
        // a short panel near the bottom stays on screen
        let (_, y) = beside_panel([100, 1000, 1200, 1030], [90, 50, 1210, 1032], work, 180, 210, 12);
        assert_eq!(y, 1032 - 210);
    }

    #[test]
    fn glide_eases_out() {
        assert!(ease(0.0).abs() < 1e-6);
        assert!((ease(1.0) - 1.0).abs() < 1e-6);
        // fast start, gentle landing: well past halfway at a quarter of the time
        assert!(ease(0.25) > 0.6);
        let mut last = 0.0;
        for i in 1..=20 {
            let v = ease(i as f64 / 20.0);
            assert!(v >= last - 1e-9 && v <= 1.0 + 1e-9);
            last = v;
        }
    }

    #[test]
    fn accepts_web_links() {
        assert!(check_external_url("https://canvas.instructure.com").is_ok());
        assert!(check_external_url("http://example.com/a?b=1&c=2#x").is_ok());
    }

    #[test]
    fn rejects_everything_else() {
        for bad in [
            "", "file:///C:/Windows/System32/calc.exe", "javascript:alert(1)", "C:\\Windows\\notepad.exe",
            "https://", "https://user@evil.com", "https://a b.com", "ms-settings:privacy", "\"https://x.com\"",
        ] {
            assert!(check_external_url(bad).is_err(), "{bad} should be rejected");
        }
    }
}

// ── Desktop overlay (off unless LUMI_DESKTOP_OVERLAY=1) ─────────────────────
// A transparent, click-through window over the primary screen that draws the
// boxes and labels Lumi sends (modules/desktop_overlay.py, forwarded by the
// page as `overlay_show`). It must never take focus, so on Windows it gets
// WS_EX_NOACTIVATE before it is shown. The window is made only when the env
// switch is set, so the default app is unchanged.

fn overlay_enabled() -> bool {
    std::env::var("LUMI_DESKTOP_OVERLAY").map(|v| v.trim() == "1").unwrap_or(false)
}

#[cfg(windows)]
mod overlay_win {
    use std::ffi::c_void;

    extern "system" {
        fn FindWindowW(class: *const u16, name: *const u16) -> *mut c_void;
        fn GetWindowLongPtrW(hwnd: *mut c_void, index: i32) -> isize;
        fn SetWindowLongPtrW(hwnd: *mut c_void, index: i32, value: isize) -> isize;
    }

    const GWL_EXSTYLE: i32 = -20;
    const WS_EX_TRANSPARENT: isize = 0x0000_0020;
    const WS_EX_TOOLWINDOW: isize = 0x0000_0080;
    const WS_EX_NOACTIVATE: isize = 0x0800_0000;

    /// Find the overlay by its unique title and add the no-focus, click-through styles.
    pub fn no_activate(title: &str) -> bool {
        let wide: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
        unsafe {
            let hwnd = FindWindowW(std::ptr::null(), wide.as_ptr());
            if hwnd.is_null() {
                return false;
            }
            let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
            SetWindowLongPtrW(
                hwnd,
                GWL_EXSTYLE,
                ex | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW,
            );
            true
        }
    }
}

fn open_overlay(app: &tauri::App) {
    // Unique title: FindWindowW needs it to find this exact window.
    let title = format!("LumiDesktopOverlay-{}", std::process::id());
    let (x, y, w, h) = match app.get_webview_window("island").map(|w| w.primary_monitor()) {
        Some(Ok(Some(m))) => {
            let scale = m.scale_factor();
            let (p, s) = (m.position(), m.size());
            (p.x as f64 / scale, p.y as f64 / scale, s.width as f64 / scale, s.height as f64 / scale)
        }
        _ => (0.0, 0.0, 1920.0, 1080.0),
    };
    let built = tauri::WebviewWindowBuilder::new(app, "overlay", tauri::WebviewUrl::App("overlay.html".into()))
        .title(&title)
        .transparent(true)
        .decorations(false)
        .shadow(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(false)
        // WS_EX_NOACTIVATE through tao's own flags: tao rebuilds the extended style from its flags on
        // show() and other changes, which dropped the bit when it was only set by FFI (live test).
        .focusable(false)
        .resizable(false)
        .visible(false)
        .position(x, y)
        .inner_size(w, h)
        .build();
    match built {
        Ok(win) => {
            let _ = win.set_ignore_cursor_events(true);
            let _ = win.show();
            // After show(), so tao doesn't overwrite it: keeps the overlay out of Alt+Tab (TOOLWINDOW).
            #[cfg(windows)]
            {
                if !overlay_win::no_activate(&title) {
                    eprintln!("[island] overlay opened but not made no-focus");
                }
            }
        }
        Err(e) => eprintln!("[island] desktop overlay not opened: {e}"),
    }
}

/// The page passes one overlay event (a JSON string) to the overlay window.
#[tauri::command]
fn overlay_show(app: AppHandle, payload: String) {
    let _ = app.emit_to("overlay", "overlay-annotation", payload);
}

fn main() {
    tauri::Builder::default()
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, _shortcut, event| {
                    if event.state() == ShortcutState::Pressed {
                        open_capture(app);
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![
            fit,
            island_token,
            island_ws_url,
            set_capture_shortcut,
            read_capture_file,
            open_external_url,
            pet_move,
            pet_show,
            pet_hit,
            pet_drag_begin,
            pet_drag_end,
            bubble_show,
            bubble_expand,
            bubble_drag_begin,
            bubble_drag_end,
            overlay_show
        ])
        .setup(|app| {
            if let Some(window) = app.get_webview_window("island") {
                // The window keeps the island's widest size (island.js WIN_W) and
                // only its height changes, so re-centring never shifts the island.
                let _ = fit(window, 480.0, 8.0);
            }
            if overlay_enabled() {
                open_overlay(app);
            }
            if let Some(pet) = app.get_webview_window("pet") {
                let _ = pet.set_size(LogicalSize::new(PET_W, PET_H));
                let _ = pet.set_ignore_cursor_events(true);
                // Click-through except over her: follow the cursor a few times a second.
                let (handle, pet) = (app.handle().clone(), pet.clone());
                std::thread::spawn(move || {
                    let mut grabbable = false;
                    loop {
                        std::thread::sleep(Duration::from_millis(HOVER_MS));
                        let hit = PET_HIT.lock().ok().and_then(|h| *h);
                        let over = match (pet.is_visible(), hit, handle.cursor_position(), pet.outer_position(), pet.scale_factor()) {
                            (Ok(true), Some(hit), Ok(c), Ok(w), Ok(scale)) => {
                                PET_DRAGGING.load(Ordering::SeqCst)
                                    || over_pet((c.x, c.y), (w.x as f64, w.y as f64), scale, hit)
                            }
                            _ => false,
                        };
                        if over != grabbable && pet.set_ignore_cursor_events(!over).is_ok() {
                            grabbable = over;
                        }
                    }
                });
            }
            // The default key right away; the page re-registers the saved one.
            if let Err(e) = set_capture_shortcut(app.handle().clone(), String::new()) {
                eprintln!("[island] no Quick Capture hotkey: {e}");
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Lumi Island failed to start");
}
