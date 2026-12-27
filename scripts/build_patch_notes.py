"""
Build the website's Patch notes page (site/patch-notes/index.html) from docs/releases/RELEASE_NOTES_v*.md.

    python scripts/build_patch_notes.py                   write the page
    python scripts/build_patch_notes.py --drafts out.html preview, with versions that aren't released yet

The release notes are the only text: never edit the page by hand. A note is

    # Lumi 1.10.4
    December 26, 2026            (anything else, such as "Not released yet", keeps it off the page)

    One or two sentences on the whole update.

    ## Game Room                 one heading per area; "Bug fixes" and "Known issues" last
    - **Name.** What it does.

Pictures on lines next to each other stand side by side. tests/test_patch_notes.py fails when the page is out of step.
"""

import html
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "docs" / "releases"
PAGE = ROOT / "site" / "patch-notes" / "index.html"
SITE = "https://stevejaman.github.io/lumi-ai/"
REPO = "https://github.com/SteveJaman/lumi-ai"
PICTURE = re.compile(r"!\[([^\]]*)\]\(\.\./\.\./site/(art/[\w/.-]+?)-1200\.webp\)$")


def link(url: str) -> str:
    """Where a link in the notes leads from the page: another version on it, or the file on GitHub."""
    m = re.match(r"RELEASE_NOTES_v([\d.]+)\.md$", url)
    if m:
        return f"#v{m.group(1)}"
    if re.match(r"https?://", url):
        return url
    if url.startswith("../"):
        return f"{REPO}/blob/main/docs/{url[3:]}"
    raise ValueError(f"a link the page can't follow: {url}")


def inline(text: str) -> str:
    out = []
    for part in re.split(r"(`[^`]+`)", text):
        if part.startswith("`"):
            out.append(f"<code>{html.escape(part[1:-1], quote=False)}</code>")
            continue
        part = html.escape(part, quote=False)
        part = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", part)
        out.append(part)
    # Links last, so their text may hold bold or code.
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{link(html.unescape(m.group(2)))}">{m.group(1)}</a>', "".join(out))


def picture(alt: str, name: str, half: bool) -> str:
    from PIL import Image
    with Image.open(ROOT / "site" / f"{name}-1200.webp") as im:
        w, h = im.size
    wide = "383px" if half else "780px"
    return (f'<img src="../{name}-1200.webp" srcset="../{name}-720.webp 720w, ../{name}-1200.webp 1200w" '
            f'sizes="(max-width: 700px) calc(100vw - 40px), {wide}" width="{w}" height="{h}" loading="lazy" decoding="async" alt="{html.escape(alt)}">')


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def body(lines: list, version: str) -> tuple:
    """(html, [(id, heading), ...])"""
    out, heads, i = [], [], 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
        elif line.startswith("## "):
            title = line[3:].strip()
            ident = f"v{version}-{slug(title)}"
            heads.append((ident, title))
            out.append(f'<h3 id="{ident}">{inline(title)}</h3>')
            i += 1
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"  <li>{inline(lines[i][2:].strip())}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
        elif line.startswith("!["):
            shots = []
            while i < len(lines) and lines[i].startswith("!["):
                m = PICTURE.match(lines[i].rstrip())
                if not m:
                    raise ValueError(f"{version}: a picture the page can't show: {lines[i]}")
                shots.append(m.groups())
                i += 1
            pics = [picture(alt, name, len(shots) > 1) for alt, name in shots]
            out.append(f'<div class="pair">{"".join(pics)}</div>' if len(pics) > 1 else pics[0])
        elif re.match(r"[#>|*]|\s", line):
            raise ValueError(f"{version}: the page doesn't know this kind of line: {line[:80]}")
        else:
            out.append(f"<p>{inline(line)}</p>")
            i += 1
    return "\n".join(out), heads


def read(path: Path, drafts: bool = False) -> dict | None:
    lines = path.read_text(encoding="utf-8").splitlines()
    m = re.match(r"# Lumi (\d+(?:\.\d+)+)$", lines[0])
    if not m:
        raise ValueError(f"{path.name}: the first line must be '# Lumi X.Y.Z'")
    version, when = m.group(1), lines[1].strip()
    try:
        day = datetime.strptime(when, "%B %d, %Y").date()
    except ValueError:
        if not (drafts and when == "Not released yet"):
            return None
        day = None
    text, heads = body(lines[2:], version)
    return {"version": version, "when": when, "day": day, "html": text, "heads": heads, "key": tuple(int(x) for x in version.split("."))}


def versions(drafts: bool = False) -> list:
    found = [read(p, drafts) for p in NOTES.glob("RELEASE_NOTES_v*.md")]
    return sorted((v for v in found if v), key=lambda v: v["key"], reverse=True)


RECENT = 5                 # versions in the side list before "Older versions"


def entry(v: dict, newest: bool) -> str:
    """The newest version in full; an older one as its summary, with everything else a click away."""
    when = f'<time datetime="{v["day"].isoformat()}">{v["when"]}</time>' if v["day"] else f'<span class="when">{v["when"]}</span>'
    text = v["html"]
    if not newest:
        summary, _, rest = text.partition("</p>\n")
        text = f'{summary}</p>\n<details class="rest">\n<summary>All changes in {v["version"]}</summary>\n{rest}\n</details>'
    return f'<article class="entry" id="v{v["version"]}">\n<h2>Lumi {v["version"]}</h2>\n<p class="date">{when}</p>\n{text}\n</article>'


def index(vs: list) -> str:
    rows = []
    for v in vs:
        parts = "".join(f'<li><a href="#{i}">{html.escape(t, quote=False)}</a></li>' for i, t in v["heads"])
        short = f'{v["day"]:%b} {v["day"].day}' if v["day"] else "Not out yet"
        rows.append(f'<li><a class="ver" href="#v{v["version"]}">{v["version"]}<span>{short}</span></a>' + (f"<ul>{parts}</ul>" if parts else "") + "</li>")
    older = f'<li><details class="older"><summary>Older versions</summary><ul>\n' + "\n".join(rows[RECENT:]) + "\n</ul></details></li>"
    return "\n".join(rows[:RECENT] + [older] * (len(rows) > RECENT))


def page(drafts: bool = False) -> str:
    vs = versions(drafts)
    about = "New features, changes and bug fixes in every version of Lumi."
    return f"""<!DOCTYPE html>
<!-- Made by scripts/build_patch_notes.py from docs/releases/. Edit the notes there, not this page. -->
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Patch notes: Project Lumi</title>
<meta name="description" content="{about} Newest: {vs[0]['version']}.">
<link rel="canonical" href="{SITE}patch-notes/">
<meta name="theme-color" content="#12151c">
<meta property="og:title" content="Project Lumi patch notes">
<meta property="og:description" content="{about}">
<meta property="og:image" content="{SITE}art/og.jpg">
<link rel="icon" type="image/png" sizes="16x16" href="../icon-16.png">
<link rel="icon" type="image/png" sizes="32x32" href="../icon-32.png">
<link rel="icon" type="image/png" sizes="48x48" href="../icon-48.png">
<link rel="icon" type="image/png" sizes="192x192" href="../icon-192.png">
<link rel="apple-touch-icon" href="../icon-180.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=M+PLUS+Rounded+1c:wght@500;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../site.css">
</head>
<body>
<a class="skip" href="#notes">Skip to content</a>

<header class="nav" id="nav">
  <div class="wrap">
    <a class="brand" href="../"><img src="../icon-brand-96.png" alt="" width="36" height="36"><span>Project Lumi</span></a>
    <button class="menu-btn" id="menu-btn" type="button" aria-expanded="false" aria-controls="nav-links">Menu</button>
    <nav class="nav-links" id="nav-links" aria-label="Main">
      <a href="../#lumi">Meet the sisters</a>
      <a href="../#features">Features</a>
      <a href="../models/">Models</a>
      <a href="../patch-notes/" aria-current="page">Patch notes</a>
      <a href="{REPO}/tree/main/docs" rel="noopener">Docs</a>
      <a class="btn sm" href="../#install">Download</a>
    </nav>
  </div>
</header>

<main id="main" class="patch wrap">
  <h1>Patch notes</h1>

  <details class="toc" id="toc" open>
    <summary>Jump to: <span id="toc-now">{vs[0]['version']}</span></summary>
    <nav aria-label="Versions">
      <ul>
{index(vs)}
      </ul>
    </nav>
  </details>

  <div class="notes-list" id="notes">
{chr(10).join(entry(v, v is vs[0]) for v in vs)}
    <p class="small all"><a href="{REPO}/blob/main/CHANGELOG.md" rel="noopener">Technical changelog on GitHub</a></p>
  </div>
</main>

<footer class="foot">
  <div class="wrap">
    <p><img class="foot-mark" src="../icon-brand-96.png" alt="" width="32" height="32" loading="lazy">Project Lumi, made by <a href="https://stevejaman.github.io" rel="author noopener">Anthony Nguyen</a>. The code is open source under the MIT license.</p>
    <nav aria-label="Footer">
      <a href="{REPO}" rel="noopener">GitHub</a>
      <a href="https://discord.gg/by3EZ8uAdx" rel="noopener">Discord</a>
      <a href="{REPO}/blob/main/SECURITY.md" rel="noopener">Security</a>
    </nav>
  </div>
</footer>

<script type="module" src="../nav.js"></script>
<script type="module" src="../patch-notes.js"></script>
</body>
</html>
"""


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--drafts":
        Path(sys.argv[2]).write_text(page(drafts=True), encoding="utf-8", newline="\n")
        return
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(page(), encoding="utf-8", newline="\n")
    print(f"{PAGE.relative_to(ROOT)}: {', '.join(v['version'] for v in versions())}")


if __name__ == "__main__":
    main()
