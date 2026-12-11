"""The rules a project lives by (F-172, F-173), split from lib/guards.py: the one Python version and the image policy,
and the rules every agent is told. lib/guards.py checks them before every commit (commit_problems), the audit step in
the full run, and the crissp tool's images and brief read them.

    python / python_problems  F-173: the one Python version (suites.json `python`): the Dockerfiles' python images,
                              pyproject.toml's requires-python and ruff target-version and .python-version follow it.
    image_problems / advice   F-172: every image a Dockerfile (FROM) or a compose file or chart values (image:) names
                              is pinned by digest (@sha256:...) and comes from a registry the project allows, in its
                              order (audit.image_policy.registries: Docker Hardened Images, dhi.io, first; then the
                              official images). A floating tag (python:3.15-slim, postgres:18-alpine, :latest) is
                              refused, with the image to use instead.
    reachable                 whether dhi.io answers here.
    rules                     what the crissp tools, AGENTS.md and the skill tell every agent, from the same values.

Standard library only.
"""

import fnmatch
import json
import re
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

# limits here; audit imported when it is needed (audit imports lib/guards.py, which imports this module)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import limits  # E11-F4-01: the one table of the limits every agent is told

SUITES = "crissp/testsuite/suites.json"
DHI = "dhi.io"
OFFICIAL = "docker.io/library"
DEFAULT_REGISTRIES = [DHI, OFFICIAL]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
DHI_PROBE = "https://dhi.io/v2/"
VERSION = re.compile(r"^3\.\d+$")


# --- F-173: the one Python version ---


def load(root: Path) -> dict:
    try:
        data = json.loads((Path(root) / SUITES).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


PYTHON = "3.15"  # a fresh project's one Python, the newest stable CPython (not the one crissp runs on: uvx picks 3.12)


def python(root: Path) -> str | None:
    """The project's Python version (suites.json `python`, like 3.15), or None when it names none."""
    value = str(load(root).get("python") or "")
    return value if VERSION.match(value) else None


def _minor(text: str) -> str | None:
    m = re.search(r"(?<![\d.])(3\.\d+)", text)
    return m.group(1) if m else None


def python_problems(root: Path, conf: dict, image_list: list[str]) -> list[str]:
    """Every place that names another Python than the project's: a python image, pyproject.toml (requires-python,
    [tool.ruff] target-version), .python-version, and the audit's own audit.python."""
    want = python(root)
    if want is None:
        return []
    root = Path(root)
    out = [
        f"{image}: Python {_minor(tag)}, the project's is {want}"
        for image, name, tag in ((i, *split(i)[1:3]) for i in image_list)
        if name.rsplit("/", 1)[-1] == "python" and _minor(tag or "") not in (None, want)
    ]
    for pyproject in _own(root, "pyproject.toml"):
        out += _pyproject_problems(root, pyproject, want)
    for pin in _own(root, ".python-version"):
        have = pin.read_text().strip()
        if have and _minor(have) != want:
            out.append(f"{pin.relative_to(root)}: {have!r}, the project's Python is {want}")
    if conf.get("python") and str(conf["python"]) != want:
        out.append(f"{SUITES}: audit.python {conf['python']!r}, the project's Python is {want} (`python`)")
    return [f"{line} ({SUITES} `python`: one version everywhere)" for line in out]


def _own(root: Path, name: str) -> list[Path]:
    """The project's own files of this name: not in node_modules or a dot folder (.venv, .tox, .git)."""
    return [
        p
        for p in sorted(root.glob(f"**/{name}"))
        if "node_modules" not in p.parts and not any(part.startswith(".") for part in p.relative_to(root).parts[:-1])
    ]


def _pyproject_problems(root: Path, pyproject: Path, want: str) -> list[str]:
    try:
        data = tomllib.loads(pyproject.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return []
    rel, out = pyproject.relative_to(root), []
    needs = str((data.get("project") or {}).get("requires-python") or "")
    if needs and _minor(needs) != want:
        out.append(f"{rel}: requires-python {needs!r}, the project's Python is {want}")
    target = str(((data.get("tool") or {}).get("ruff") or {}).get("target-version") or "")
    if target and target != "py" + want.replace(".", ""):
        out.append(f"{rel}: [tool.ruff] target-version {target!r}, the project's Python is {want}")
    return out


# --- F-172: the images ---


def split(image: str) -> tuple[str, str, str | None, str | None]:
    """(registry, repository, tag, digest) of an image as Docker reads it: python:3.15 is docker.io, library/python."""
    rest, _, sha = image.partition("@")
    first = rest.split("/", 1)[0]
    if "/" in rest and ("." in first or ":" in first or first == "localhost"):
        registry, rest = rest.split("/", 1)
    else:
        registry = "docker.io"
    name, _, tag = rest.rpartition(":") if ":" in rest.rsplit("/", 1)[-1] else (rest, "", "")
    if registry == "docker.io" and "/" not in name:
        name = "library/" + name
    return registry, name, tag or None, sha or None


def allowed(image: str, registries: list[str]) -> bool:
    registry, name = split(image)[:2]
    where = f"{registry}/{name}"
    return any(where == r or where.startswith(r.rstrip("/") + "/") or fnmatch.fnmatch(where, r) for r in registries)


def policy(conf: dict) -> dict:
    """audit.image_policy. F-181: a project without one, or with one that is not an object, has the default (dhi.io,
    then the official images, by digest): the policy cannot be switched off by leaving it out (crissp repair writes it)."""
    found = conf.get("image_policy")
    if not isinstance(found, dict):
        found = {}
    registries = found.get("registries")
    return {
        "registries": [str(r) for r in registries]
        if isinstance(registries, list) and registries
        else DEFAULT_REGISTRIES,
        "digest": found.get("digest", True) is not False,
    }


def advice(image: str, registries: list[str], dhi: bool | None = None) -> str:
    """The image to use instead: Docker's hardened one when dhi.io is allowed (and not known unreachable), else the
    official one; always a version tag pinned by digest, with the command that prints the digest."""
    registry, name, tag, _ = split(image)
    short, tag = name.removeprefix("library/"), tag if tag and tag != "latest" else "<version>"
    if DHI in registries and dhi is not False and registry in ("docker.io", DHI):
        target, first = f"{DHI}/{short}:{tag}", "after `docker login dhi.io` (a free Docker account), "
    else:
        target = f"{short}:{tag}" if registry == "docker.io" else f"{registry}/{name}:{tag}"
        first = "dhi.io does not answer here, so the official image: " if dhi is False else ""
    return f"use {target}@sha256:<digest> ({first}`docker buildx imagetools inspect {target}` prints it)"


def found(root: Path, conf: dict) -> tuple[list[str], set[str]]:
    """(every image the audit's places name, the ones a compose file builds itself): the audit's own reading."""
    import audit  # the audit's parsers: imported here, so audit can import this module

    built = set()
    for name in conf.get("images", []):
        path = Path(root) / name
        if path.is_file():
            built |= set(audit.built_here(path.read_text()).values())
    return audit.images(Path(root), conf), built


def image_problems(
    root: Path, conf: dict, image_list: list[str], built: set[str], *, dhi: bool | None = None
) -> list[str]:
    """Every image that is not pinned by digest, or comes from a registry the project does not allow; the images a
    compose file builds itself (built) are the product's own."""
    rules = policy(conf)
    out = []
    for image in image_list:
        if image in built or image == "scratch":
            continue
        checks = (rules["digest"] and not DIGEST.search(image), not allowed(image, rules["registries"]))
        reasons = ("not pinned by digest", f"not from {', '.join(rules['registries'])}")
        why = [w for w, bad in zip(reasons, checks, strict=True) if bad]
        if why:
            out.append(f"image {image}: {' and '.join(why)}: {advice(image, rules['registries'], dhi)}")
    return out


def _open_dhi(timeout: int):
    """dhi.io's registry API, opened: a fixed https address, never another scheme."""
    return urllib.request.urlopen(DHI_PROBE, timeout=timeout)


def reachable(opener=_open_dhi) -> bool:
    """Whether dhi.io answers at all (401 is an answer: it wants a login)."""
    try:
        with opener(timeout=5):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


# --- what every agent is told ---


def rules(root: Path) -> list[str]:
    """The rules every agent gets (the crissp tools' brief and instructions, AGENTS.md and the skill say the same)."""
    want = python(root)
    return [
        f"Python {want} everywhere: Dockerfiles, requires-python, ruff target-version, .python-version (suites.json "
        "`python`); a commit with another is refused."
        if want
        else "Python: the project names none yet (suites.json `python`); ask the product owner which one.",
        "Base images: Docker Hardened Images (dhi.io) first, else the official image; always a version tag pinned by "
        "digest (@sha256:...), never a floating tag or latest. The crissp tool `images` gives the one to use.",
        "crissp's own files (crissp/CRISSP.md, .githooks/pre-commit, .agents/skills/crissp/SKILL.md, the deploy chart's "
        "templates) are never edited: the product's settings go in its own files (deploy.json, values.yaml, "
        "suites.json). A commit that changes them is refused; `crissp repair --yes` puts crissp's back.",
        "Ask the product owner first, every time: docker compose down -v, docker rmi or a volume prune (they delete "
        "data), and accepting a CVE (one entry per CVE, with its own why and the image it holds for).",
        limits.readable_code(),
    ]
