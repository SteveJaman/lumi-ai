"""The website's Patch notes page is made from the release notes, so there is one text and not two."""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_patch_notes", ROOT / "scripts" / "build_patch_notes.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def test_the_page_is_in_step_with_the_notes():
    assert B.PAGE.read_text(encoding="utf-8") == B.page(), "run: python scripts/build_patch_notes.py"


def test_every_link_in_the_list_and_the_notes_leads_somewhere():
    page = B.page(drafts=True)
    ids = re.findall(r'id="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    assert not [h for h in re.findall(r'href="#([^"]+)"', page) if h not in ids]
    for path in re.findall(rf'{re.escape(B.REPO)}/blob/main/([^"#]+)', page):
        assert (ROOT / path).is_file(), path


def test_an_unreleased_version_stays_off_the_page(tmp_path):
    p = tmp_path / "RELEASE_NOTES_v9.0.0.md"
    p.write_text("# Lumi 9.0.0\nNot released yet\n\nSoon.\n", encoding="utf-8")
    assert B.read(p) is None and B.read(p, drafts=True)["version"] == "9.0.0"


def test_newest_first_and_only_that_one_is_open():
    vs = B.versions()
    assert [v["key"] for v in vs] == sorted((v["key"] for v in vs), reverse=True)
    assert B.page().count('<details class="rest">') == len(vs) - 1


def test_text_is_escaped_and_unknown_markup_is_refused():
    assert B.inline("**A** <b> `x<y` [g](../steam.md)") == \
        f'<strong>A</strong> &lt;b&gt; <code>x&lt;y</code> <a href="{B.REPO}/blob/main/docs/steam.md">g</a>'
    with pytest.raises(ValueError):
        B.body(["| a | table |"], "9.0.0")


def test_old_dev_log_links_still_arrive():
    old = (ROOT / "site" / "devlog" / "index.html").read_text(encoding="utf-8")
    assert "location.replace('../patch-notes/' + location.hash)" in old
    for v in ("1.10.4", "1.9.1", "1.0.0"):
        assert f'id="v{v}"' in B.page()
