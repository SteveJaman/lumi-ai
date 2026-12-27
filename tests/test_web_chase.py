"""The web app's wake-up screen: Lux chases Lumi for her tablet (web/chase/)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_scene_loops_fits_every_screen_and_the_glass_falls_out():
    r = subprocess.run(["node", str(ROOT / "tests" / "chase.test.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]


def test_only_the_scene_and_its_pictures_ship():
    assert sorted(p.name for p in (WEB / "chase").iterdir()) == [
        "bay.webp", "chase.js", "climb.webp", "ending.js", "face.js", "impact.webp", "lumi.webp", "lux.webp", "scene.js"]
    imports = re.findall(r"from '([^']+)'", read("chase/chase.js") + read("chase/scene.js") + read("chase/ending.js"))
    assert imports == ["./scene.js", "./ending.js", "./ending.js", "./face.js"]


def test_the_flower_is_gone_everywhere():
    for name in ("index.html", "app.js", "style.css", "seasonal.css", "seasonal_manager.js", "themes/ds.css"):
        text = read(name)
        for old in ("lumi-boot__flower", "lumi-boot__petal", "lumi-boot__chibi", "lumi-boot__enter", "--bloom", "seasonal.welcome"):
            assert old not in text, (name, old)


def test_boot_screen_keeps_its_status_buttons_and_labels():
    html = read("index.html")
    boot = html[html.index('<div id="lumi-boot"'):html.index("socket.io.min.js")]
    for part in ('role="dialog"', 'aria-modal="true"', 'tabindex="-1"', 'role="status"', "lumi-boot__retry", "lumi-boot__skip",
                 'class="lumi-boot__scene" aria-hidden="true"'):
        assert part in boot, part


def test_a_missing_chase_never_stops_the_app():
    app = read("app.js")
    assert "import('./chase/chase.js').catch(() => null)" in app           # on the side, not a static import
    assert not re.search(r"^import .*chase", app, re.M)
    assert "prefers-reduced-motion" in read("chase/chase.js")


def test_skip_plays_the_ending_and_a_second_press_goes_straight_in():
    app = read("app.js")
    assert "bootEl('skip').addEventListener('click', () => finishBootLoader({ crash: true }))" in app
    assert "scene?.hurry()" in app and "export function hurry()" in read("chase/chase.js")


def test_the_wake_up_screen_can_be_turned_off_and_is_on_by_default():
    app, init, css = read("app.js"), read("theme-init.js"), read("style.css")
    assert "localStorage.getItem('lumi-intro') === '0'" in init                     # only an explicit off
    assert "input.checked = localStorage.getItem(INTRO_KEY) !== '0'" in app and "buildIntroField()" in app
    assert "const ctx = off ? null" in read("chase/chase.js")                        # off: its pictures aren't fetched
    assert 'html[data-no-intro] .lumi-boot:not([data-phase="offline"])' in css      # "Can't reach Lumi" still shows
