"""Package the Alt Rig models (Lumi and Lux) for sharing.

Reads the finished bundles in workshop/character_design/sheet_restart/cubism/runtime/ (kept on this PC, not in
git) and writes:
  site/models/Lumi-VTube-Studio.zip, Lux-VTube-Studio.zip   unzip into VTube Studio's Live2DModels
  site/try/avatar/{lumi,lux}/                               the same models for the website's live avatars

VTube Studio's save times, counters and pinned items are left out. Only the Alt Rig
models are packaged; the older models in VTube Studio are not.   Run: python scripts/build_model_packs.py
"""

import io
import json
import os
import shutil
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME = os.path.join(ROOT, "workshop", "character_design", "sheet_restart", "cubism", "runtime")
OUT = os.path.join(ROOT, "site", "models")
DEMO = os.path.join(ROOT, "site", "try", "avatar")
STAMP = (2026, 1, 1, 0, 0, 0)          # fixed, so a rebuild without changes gives the same zip


def vtube_settings(path: str) -> bytes:
    """The model's VTube Studio file without this PC's save history."""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    data.pop("ModelSaveMetadata", None)
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def files(who: str) -> dict:
    src = os.path.join(RUNTIME, f"{who} Alt Rig")
    out = {}
    for folder, _, names in os.walk(src):
        for name in sorted(names):
            if name == "items_pinned_to_model.json":
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, src).replace(os.sep, "/")
            if name.endswith(".vtube.json"):
                out[rel] = vtube_settings(path)
            else:
                with open(path, "rb") as f:
                    out[rel] = f.read()
    return out


def build(who: str) -> str:
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, f"{who}-VTube-Studio.zip")
    with open(os.path.join(OUT, "TERMS.txt"), encoding="utf-8") as f:
        terms = f.read().encode("utf-8")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, data in sorted({**files(who), "TERMS.txt": terms}.items()):
            info = zipfile.ZipInfo(f"{who} Alt Rig/{rel}", STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return out


def build_web(who: str) -> str:
    """One model for the web pages: only what they load, with the texture as WebP."""
    out = os.path.join(DEMO, who.lower())
    shutil.rmtree(out, ignore_errors=True)
    for rel, data in files(who).items():
        if rel == "icon.png" or rel.endswith(".vtube.json"):
            continue
        if rel.endswith(".png"):
            buf = io.BytesIO()
            Image.open(io.BytesIO(data)).save(buf, "WEBP", quality=92, alpha_quality=100, method=6)
            rel, data = rel[:-4] + ".webp", buf.getvalue()
        elif rel == f"{who}.model3.json":
            data = data.replace(b".png", b".webp")
        path = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    return out


if __name__ == "__main__":
    for name in ("Lumi", "Lux"):
        made = build(name)
        print(os.path.relpath(made, ROOT), os.path.getsize(made) // 1024, "KB")
        web = build_web(name)
        print(os.path.relpath(web, ROOT), sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(web) for f in fs) // 1024, "KB")
