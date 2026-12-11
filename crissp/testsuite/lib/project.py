"""The project the testsuite works for, and what its parts are: one configuration, read by every guard.

The project is CRISSP_ROOT, or the current directory (crissp/check.sh, check-all.sh, test.sh and run.sh export
CRISSP_ROOT); never the place of this file, so the engine and a project's data may live apart. The configuration is
the project's crissp/testsuite/suites.json:

    product      the product's name (default: the folder's name); monogram: one or two letters for the top bar
    steps        [{key, label, dir, run, seconds, coverage, gate, sources, omit, fail_under, tests, full_only, when,
                   parallel, memory_mb}]
                 the suites of a run, in the order they run:
                   key        a short name (letters, digits, -): the step's log is results/<key>.log
                   label      what the run prints and the dashboard shows
                   dir        where the command runs, relative to the project (default ".")
                   run        the command (bash). It gets CRISSP_ROOT, RESULTS, STEP, JUNIT (results/<key>.xml),
                              COVERAGE_JSON (results/coverage-<key>.json), COVERAGE_FILE, TOOLS (the pinned test tools)
                              and the helper `covered <pytest arguments>`: pytest under coverage (lines and branches)
                              of `sources`, with the JUnit XML and the coverage JSON where the dashboard and the gate read
                              them (lib/steps.sh)
                   seconds    roughly how long it takes (crissp/check.sh --plan adds them up; default 10)
                   coverage   the step measures coverage (the dashboard shows it); gate: the coverage gate holds it
                   sources    what coverage measures, relative to the project; omit: patterns it leaves out;
                              fail_under: the step is red below this total (e.g. 100)
                   tests      where its test files are, for the dashboard (default: <dir>/tests)
                   full_only  only in the full run (a build, a browser check); when: the step exists only while this
                              path does (e.g. a script another part delivers)
                   parallel   its tests spread over the workers this machine has (lib/workers.py: the CPUs, the memory,
                              its test files): `covered` runs pytest-xdist, a test file stays on one worker, and coverage
                              measures every worker. memory_mb: what one worker needs (default 256)
                 The coverage gate (lib/gate.py) is a step of its own, `gate`, right after the last gated step.
    paths        [{match, steps}] what crissp/check.sh runs when a file changes (lib/impact.py): an exact path, a folder
                 ("…/") or a file name anywhere ("*/name"); the first rule that matches decides
    shared       [{match, why}] the product's shared ground: a change there needs the full run
    notes        [prefix] what needs no test besides Markdown, the backlog and docs/
    setup        {venvs: [dir], npm: [dir], needs: [{command, hint}]} what lib/setup_plan.py installs or asks for
    python       the product's one Python version, like "3.15" (F-173): Dockerfiles, requires-python, ruff target-version
                 and .python-version follow it (lib/guards.py checks it before every commit and in the full run)
    audit        {pip, npm, fs, config, dockerfiles, images, own_images, build_images, python, image_policy} what
                 lib/audit.py scans; image_policy {registries, digest}: where images may come from, in order, and
                 that each is pinned by digest (F-172)
    texts        the dashboard's texts for the product (e2e, journeys)
    complexity   {limits: {ccn, cognitive, nloc, ...}, on_touch: simpler|strict, steps: [{ceiling, by}]} crissp's limits
                 for readable code made stricter, never looser (lib/limits.py; the older audit.quality.complexity
                 tightens ccn the same way); steps, the deadlines for the old knots (E11-F6-02): past each date nothing
                 above its ceiling, and a step only comes down or forward
    architecture {backend, frontend, tests, layers, exclude} what lib/architecture.py maps (E11-F7): backend and
                 frontend, the folders of the Python and of the TypeScript/JavaScript (default app/backend and
                 app/frontend, D-02); tests, folders of tests outside them; layers [{match, layer}], a file's layer
                 where the names of its folders do not say it (match: a glob or a folder/; layer: one of LAYERS);
                 exclude, globs left out

    python3 crissp/testsuite/lib/project.py check     say what is wrong with the configuration (exit 1), or that it is fine
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limits  # E11-F1-01: crissp's limits for readable code; a project only makes them stricter

CONFIG = Path("crissp/testsuite/suites.json")
KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
PYTHON = re.compile(r"3\.\d+")  # suites.json python: the product's one Python, like 3.15 (F-173)
GATE = "gate"
GATE_LABEL = "Coverage gate (may only go up)"
STEP_KEYS = {
    "key",
    "label",
    "dir",
    "run",
    "seconds",
    "coverage",
    "gate",
    "sources",
    "omit",
    "fail_under",
    "tests",
    "full_only",
    "when",
    "parallel",
    "memory_mb",
}
TOP_KEYS = {
    "product",
    "python",
    "monogram",
    "steps",
    "paths",
    "shared",
    "notes",
    "setup",
    "audit",
    "texts",
    "complexity",
    "architecture",
    "$comment",
}
# The layers of the architecture map (E11-F7): the backend's, the frontend's, and other for what has no place.
LAYERS = ("route", "service", "domain", "repository", "screen", "component", "hook", "store", "api", "other")
ARCHITECTURE = {"backend": ["app/backend"], "frontend": ["app/frontend"], "tests": [], "exclude": []}


class ConfigError(ValueError):
    """The configuration is wrong; the message says where and what."""


# The guards' doors as scripts (a repository that carries the framework) and as the crissp command (an installed crissp:
# the project has no crissp/*.sh of its own). The crissp command sets CRISSP_COMMAND; then every message names the command.
DOORS = (
    ("crissp/check-all.sh", "crissp check-all"),
    ("crissp/check.sh", "crissp check"),
    ("crissp/deploy.sh", "crissp deploy"),
    ("crissp/test.sh --dashboard", "crissp dashboard"),
    ("crissp/test.sh --ux", "crissp ux"),
    ("crissp/ux.sh", "crissp ux"),
)


def speak(text: str, env=None) -> str:
    """text as the person reads it: with the crissp command's names when it runs as that command (CRISSP_COMMAND)."""
    env = os.environ if env is None else env
    if not env.get("CRISSP_COMMAND"):
        return text
    for script, command in DOORS:
        text = text.replace(script, command)
    return text


class Speaking:
    """A stream that speak()s everything written to it: a guard wraps its stdout and stderr in it."""

    def __init__(self, stream, env=None) -> None:
        self._stream, self._env = stream, env

    def write(self, text: str) -> int:
        self._stream.write(speak(text, self._env))
        return len(text)

    def __getattr__(self, name):  # flush, isatty, fileno, …: the stream's own
        return getattr(self._stream, name)


def script(main) -> None:
    """Run a guard as a script: stdout and stderr speak the names a person can type (F-04), the exit is main's."""
    sys.stdout, sys.stderr = Speaking(sys.stdout), Speaking(sys.stderr)
    sys.exit(main(sys.argv))


def root(env=None) -> Path:
    """The project: CRISSP_ROOT, or the current directory."""
    env = os.environ if env is None else env
    return Path(env.get("CRISSP_ROOT") or os.getcwd()).resolve()


def results(project: Path) -> Path:
    return project / "crissp" / "testsuite" / "results"


def _texts(value, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise ConfigError(f"{where} must be a list of texts")
    return [x.strip() for x in value]


def _whole(value) -> bool:
    """A whole number of at least 1 (true and false are no numbers)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _percentage(value) -> bool:
    """None (no threshold), or a number from 0 to 100 (true and false are no numbers)."""
    if value is None:
        return True
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100


STEP_NUMBERS = {  # a step's numbers: field → (its default, what holds it, what it must be)
    "seconds": (10, _whole, "a whole number of at least 1"),
    "fail_under": (None, _percentage, "a percentage from 0 to 100"),
    "memory_mb": (256, _whole, "a whole number of at least 1"),
}
STEP_FLAGS = ("coverage", "gate", "full_only", "parallel")


def _step_key(raw, n: int) -> str:
    """The key of the n-th step: an object of known fields, its key a short name that is not the gate's."""
    where = f"suites.json: steps[{n}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be an object")
    unknown = sorted(set(raw) - STEP_KEYS)
    if unknown:
        raise ConfigError(f"{where}: unknown field(s) {', '.join(unknown)}")
    key = raw.get("key")
    if not isinstance(key, str) or not KEY.fullmatch(key) or key == GATE:
        raise ConfigError(f"{where}: key must be a short name of letters, digits and - (not {GATE!r})")
    return key


def _step_values(raw: dict, where: str) -> dict:
    """A step's label and run (texts), its numbers and its flags checked; its numbers, the defaults filled in."""
    for field in ("label", "run"):
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise ConfigError(f"{where}: {field} must be a text")
    numbers = {field: raw.get(field, default) for field, (default, _, _) in STEP_NUMBERS.items()}
    for field, (_, holds, what) in STEP_NUMBERS.items():
        if not holds(numbers[field]):
            raise ConfigError(f"{where}: {field} must be {what}")
    for flag in STEP_FLAGS:
        if not isinstance(raw.get(flag, False), bool):
            raise ConfigError(f"{where}: {flag} must be true or false")
    return numbers


def _step(raw, n: int) -> dict:
    key = _step_key(raw, n)
    where = f"suites.json: step {key}"
    numbers = _step_values(raw, where)
    step = {
        "key": key,
        "label": raw["label"].strip(),
        "dir": str(raw.get("dir") or "."),
        "run": raw["run"].strip(),
        "seconds": numbers["seconds"],
        "gate": raw.get("gate", False),
        "full_only": raw.get("full_only", False),
        "parallel": raw.get("parallel", False),
        "memory_mb": numbers["memory_mb"],
        "sources": _texts(raw.get("sources", []), f"{where}: sources"),
        "omit": _texts(raw.get("omit", []), f"{where}: omit"),
        "fail_under": numbers["fail_under"],
        "when": raw.get("when") if isinstance(raw.get("when"), str) else None,
    }
    step["coverage"] = raw.get("coverage", False) or step["gate"]
    if step["coverage"] and not step["sources"]:
        raise ConfigError(f"{where}: a step that measures coverage names its sources")
    step["tests"] = _texts(raw["tests"], f"{where}: tests") if "tests" in raw else [f"{step['dir'].rstrip('/')}/tests"]
    return step


def _rules(value, where: str, field: str) -> list[dict]:
    if not isinstance(value, list):
        raise ConfigError(f"suites.json: {where} must be a list")
    out = []
    for n, rule in enumerate(value):
        if not isinstance(rule, dict) or not isinstance(rule.get("match"), str) or not rule["match"].strip():
            raise ConfigError(f"suites.json: {where}[{n}] needs a match (a path, a folder/ or */name)")
        out.append({"match": rule["match"].strip(), field: rule.get(field)})
    return out


def _python(data: dict) -> str | None:
    """suites.json python, like 3.15 (F-206: the venvs are made with it), or None when it names none."""
    value = str(data.get("python") or "")
    return value if PYTHON.fullmatch(value) else None


def _steps(data: dict) -> list[dict]:
    raw = data.get("steps", [])
    if not isinstance(raw, list):
        raise ConfigError("suites.json: steps must be a list")
    steps = [_step(one, n) for n, one in enumerate(raw)]
    keys = [s["key"] for s in steps]
    doubled = sorted({k for k in keys if keys.count(k) > 1})
    if doubled:
        raise ConfigError(f"suites.json: step {', '.join(doubled)} is named twice")
    return steps


def _paths(data: dict, keys: list[str]) -> list[dict]:
    """What crissp/check.sh runs per change: each rule names steps that exist."""
    paths = _rules(data.get("paths", []), "paths", "steps")
    for rule in paths:
        named = rule["steps"]
        if not isinstance(named, list) or not named or not all(isinstance(k, str) for k in named):
            raise ConfigError(f"suites.json: paths {rule['match']}: steps must name at least one step")
        unknown = [k for k in named if k not in keys]
        if unknown:
            raise ConfigError(f"suites.json: paths {rule['match']}: unknown step {', '.join(unknown)}")
    return paths


def _shared(data: dict) -> list[dict]:
    shared = _rules(data.get("shared", []), "shared", "why")
    for rule in shared:
        if not isinstance(rule["why"], str) or not rule["why"].strip():
            raise ConfigError(
                f"suites.json: shared {rule['match']}: why must say why a change there needs the full run"
            )
    return shared


def _setup(data: dict) -> dict:
    setup = data.get("setup", {})
    if not isinstance(setup, dict):
        raise ConfigError("suites.json: setup must be an object")
    needs = setup.get("needs", [])
    if not isinstance(needs, list) or not all(
        isinstance(x, dict) and isinstance(x.get("command"), str) and isinstance(x.get("hint"), str) for x in needs
    ):
        raise ConfigError("suites.json: setup.needs must be a list of {command, hint}")
    return {
        "venvs": _texts(setup.get("venvs", []), "suites.json: setup.venvs"),
        "npm": _texts(setup.get("npm", []), "suites.json: setup.npm"),
        "needs": needs,
    }


def _object(data: dict, field: str, default):
    value = data.get(field, default)
    if value is None and default is None:
        return None
    if not isinstance(value, dict):
        raise ConfigError(f"suites.json: {field} must be an object")
    return value


def _complexity(data: dict, audit: dict | None) -> dict:
    """crissp's limits for readable code, made stricter by the project (E11-F1-01: never looser)."""
    quality = (audit or {}).get("quality", {})
    if not isinstance(quality, dict):
        raise ConfigError("suites.json: audit.quality must be an object")
    try:
        return limits.parse(data.get("complexity"), legacy_ccn=quality.get("complexity"))
    except limits.LimitsError as e:
        raise ConfigError(f"suites.json: complexity: {e}") from None


def _architecture(data: dict) -> dict:
    """What lib/architecture.py maps (E11-F7), every default filled in."""
    value = _object(data, "architecture", {})
    unknown = sorted(set(value) - {*ARCHITECTURE, "layers"})
    if unknown:
        raise ConfigError(f"suites.json: architecture: unknown field(s) {', '.join(unknown)}")
    out = {
        key: _texts(value.get(key, default), f"suites.json: architecture.{key}")
        for key, default in ARCHITECTURE.items()
    }
    out["layers"] = _rules(value.get("layers", []), "architecture.layers", "layer")
    wrong = [rule["match"] for rule in out["layers"] if rule["layer"] not in LAYERS]
    if wrong:
        raise ConfigError(f"suites.json: architecture.layers {wrong[0]}: layer must be one of {', '.join(LAYERS)}")
    return out


def parse(data) -> dict:
    """The configuration checked, with every default filled in; raises ConfigError with what is wrong."""
    if not isinstance(data, dict):
        raise ConfigError("suites.json must hold one JSON object")
    unknown = sorted(set(data) - TOP_KEYS)
    if unknown:
        raise ConfigError(f"suites.json: unknown field(s) {', '.join(unknown)}")
    steps = _steps(data)
    audit = _object(data, "audit", None)
    product = data.get("product")
    return {
        "product": product.strip() if isinstance(product, str) and product.strip() else None,
        "python": _python(data),
        "monogram": data.get("monogram") if isinstance(data.get("monogram"), str) else None,
        "steps": steps,
        "paths": _paths(data, [s["key"] for s in steps]),
        "shared": _shared(data),
        "notes": _texts(data.get("notes", []), "suites.json: notes"),
        "setup": _setup(data),
        "audit": audit,
        "texts": _object(data, "texts", {}),
        "complexity": _complexity(data, audit),
        "architecture": _architecture(data),
    }


def load(project: Path) -> dict:
    """The project's configuration (suites.json), checked; its product named after the folder when it has no name."""
    path = project / CONFIG
    try:
        data = json.loads(path.read_text())
    except OSError:
        raise ConfigError(
            f"{CONFIG} is missing: describe the product's parts there "
            "(crissp/template/crissp/testsuite/suites.json is a start)"
        ) from None
    except json.JSONDecodeError as e:
        raise ConfigError(f"{CONFIG} is not valid JSON: {e}") from None
    conf = parse(data)
    conf["product"] = conf["product"] or project.name
    conf["monogram"] = conf["monogram"] or conf["product"][:1].upper()
    return conf


def gate_step(gated: list[str]) -> dict:
    return {
        "key": GATE,
        "label": GATE_LABEL,
        "dir": ".",
        "run": "",
        "seconds": 2,
        "gate": False,
        "coverage": False,
        "full_only": False,
        "parallel": False,
        "memory_mb": 256,
        "sources": [],
        "omit": [],
        "fail_under": None,
        "tests": [],
        "when": None,
        "suites": gated,
    }


def steps(conf: dict, project: Path) -> list[dict]:
    """The steps of a full run in their order: the configured ones that exist now (`when`), and the coverage gate right
    after the last gated one."""
    present = [s for s in conf["steps"] if not s["when"] or (project / s["when"]).exists()]
    gated = [s["key"] for s in present if s["gate"]]
    if not gated:
        return present
    last = max(i for i, s in enumerate(present) if s["gate"])
    return [*present[: last + 1], gate_step(gated), *present[last + 1 :]]


def main(argv: list[str]) -> int:
    if argv[1:] != ["check"]:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        conf = load(root())
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{conf['product']}: " + ", ".join(s["key"] for s in steps(conf, root())))
    return 0


if __name__ == "__main__":  # pragma: no cover — run as a script; main() is tested
    sys.exit(main(sys.argv))
