"""pyproject.toml's install profiles stay in step with requirements.txt, and the files pip reads are UTF-8."""
import os
import re
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _name(req: str) -> str:
    """'discord.py>=2.7.0; sys_platform == "win32"' -> 'discord-py'."""
    return re.sub(r"[-_.]+", "-", re.split(r"[\s<>=!~;\[@]", req.strip(), maxsplit=1)[0]).lower()


def _requirements_txt():
    names = set()
    for line in open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            names.add(_name(line))
    return names


def _pyproject():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def test_every_requirement_is_in_some_profile_and_back():
    project = _pyproject()["project"]
    names = {_name(r) for r in project["dependencies"]}
    for extra, reqs in project["optional-dependencies"].items():
        names |= {_name(r) for r in reqs if not r.startswith("lumi-ai[")}
    wanted = _requirements_txt()
    assert wanted - names == set(), "in requirements.txt but no profile"
    # The profiles may add torch (gpu-cuda), the test-only packages (dev) and the optional wake
    # word engine (wake, lazily imported, not in the installers), nothing else.
    dev = {_name(r) for r in project["optional-dependencies"]["dev"]}
    assert names - wanted - dev - {"torch", "openwakeword"} == set(), "in a profile but not requirements.txt"


def test_profiles_from_the_plan_exist_and_all_covers_the_features():
    extras = _pyproject()["project"]["optional-dependencies"]
    for name in ("core", "voice", "discord", "avatar", "desktop", "gpu-cuda", "dev", "all"):
        assert name in extras, name
    assert extras["all"] == ["lumi-ai[voice,discord,avatar,desktop]"]


def test_windows_only_packages_carry_a_marker():
    project = _pyproject()["project"]
    reqs = project["dependencies"] + [r for v in project["optional-dependencies"].values() for r in v]
    for r in reqs:
        if _name(r) in ("pywinauto", "pycaw") or _name(r).startswith("winrt"):
            assert 'sys_platform == "win32"' in r, r


def test_the_version_comes_from_constants():
    pp = _pyproject()
    assert "version" in pp["project"]["dynamic"]
    assert pp["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "constants.LUMI_VERSION"}


def test_extras_loader_knows_every_feature_profile():
    from lumi_platform import extras
    profiles = _pyproject()["project"]["optional-dependencies"]
    assert set(extras.EXTRAS) <= set(profiles)


def test_requirement_files_are_utf8_without_machine_paths():
    for name in ("requirements.txt", "requirements.lock.txt", "pyproject.toml"):
        raw = open(os.path.join(ROOT, name), "rb").read()
        assert not raw.startswith((b"\xff\xfe", b"\xfe\xff")), f"{name} is UTF-16"
        text = raw.decode("utf-8")
        assert "file:///" not in text and "\n-e " not in text, name


def test_lock_file_marks_windows_only_packages():
    text = open(os.path.join(ROOT, "requirements.lock.txt"), encoding="utf-8").read()
    for pkg in ("pywin32==", "pypiwin32==", "comtypes=="):
        line = next(l for l in text.splitlines() if l.startswith(pkg))
        assert line.endswith('; sys_platform == "win32"'), line
