"""The package is the product: the wheel that goes to PyPI installs, initialises a project in its own git repository, and
that project's full run is green. Built from this checkout with uv, installed into a throwaway venv, used in a
throwaway folder: nothing here touches this repository or the network beyond what uv needs to build."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
VERSION = (REPO / "VERSION").read_text().strip()


def engine_module(name: str):
    spec = importlib.util.spec_from_file_location(f"engine_{name}", REPO / "crissp/testsuite/lib" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cmd, cwd, env=None, check=True):
    done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if check and done.returncode != 0:
        raise AssertionError(f"{cmd} → {done.returncode}\n{done.stdout}\n{done.stderr}")
    return done


def stand_in_scanners(cache: Path) -> None:
    """The pinned scanners (lib/tools.py) as stand-ins in the crissp cache: the audit and the secrets scan run their
    real code in the project, but nothing is downloaded and no image is pulled."""
    spec = importlib.util.spec_from_file_location("tools_pins", REPO / "crissp/testsuite/lib/tools.py")
    tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tools)
    for name, answer in (("trivy", '{"Results": []}'), ("gitleaks", "[]")):
        binary = cache / "tools" / f"{name}-{tools.TOOLS[name]['version']}" / name
        binary.parent.mkdir(parents=True)
        binary.write_text(f"#!/bin/sh\necho \"$*\" >> {cache}/{name}.calls\necho '{answer}'\n")
        binary.chmod(0o755)


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    if not shutil.which("uv"):
        pytest.skip("uv is not installed")
    out = tmp_path_factory.mktemp("dist")
    run(["uv", "build", "--wheel", "--out-dir", str(out)], REPO)
    wheels = list(out.glob("crissp-*.whl"))
    assert len(wheels) == 1, wheels
    return wheels[0]


@pytest.fixture(scope="module")
def crissp(wheel, tmp_path_factory):
    venv = tmp_path_factory.mktemp("venv")
    run(["uv", "venv", "--quiet", str(venv)], REPO)
    run(["uv", "pip", "install", "--quiet", "--python", str(venv / "bin" / "python"), str(wheel)], REPO)
    return venv / "bin" / "crissp"


def test_the_wheel_carries_the_licences_and_the_engine_but_no_project_data(wheel):
    names = zipfile.ZipFile(wheel).namelist()
    dist = next(n.split("/")[0] for n in names if n.endswith(".dist-info/METADATA"))
    licences = {n.rsplit("/", 1)[-1] for n in names if n.startswith(f"{dist}/licenses/")}
    assert {"LICENSE", "NOTICE", "LICENSE-figtree.txt"} <= licences
    meta = zipfile.ZipFile(wheel).read(f"{dist}/METADATA").decode()
    assert "License-Expression: Apache-2.0" in meta and f"Version: {VERSION}" in meta
    assert "Requires-Dist" not in meta  # the engine is standard library only
    engine = "crissp/engine/"
    for needed in (
        "CRISSP.md",
        "check.sh",
        "check-all.sh",
        "testsuite/lib/check.py",
        "tool/server.py",
        "uxsuite/cli.py",
        "look/look.css",
        "template/crissp/CLAUDE.md",
        "deploy/helm/app/Chart.yaml",
        "deploy/terraform/main.tf",
        "deploy/check.sh",
        "testsuite/lib/workers.py",
        "testsuite/lib/pytest_plugin/crissp_timing.py",
        "testsuite/dashboard/workers.html",
        "testsuite/frontend-lint/package-lock.json",
        "testsuite/lib/frontend_lint.py",
        "testsuite/lib/tools.py",
        "testsuite/sast/python.yaml",
        "testsuite/sast/javascript.yaml",
        "standards/00-principles.md",  # E12-F1-05 (D-08): the standard ships with crissp
        "standards/thresholds.toml",
        "standards/templates/adr.md",
    ):
        assert engine + needed in names, needed
    for never in (
        "backlog/",
        "testsuite/results/",
        "uxsuite/results/",
        "testsuite/tests/",
        "testsuite/suites.json",
        "testsuite/sast/tests/",
        "testsuite/coverage-baseline.json",
        "testsuite/changes.json",
        "CLAUDE.md",
        "AGENTS.md",
    ):
        assert not any(n.startswith(engine + never) for n in names), never
    assert not any("__pycache__" in n for n in names)


def test_crissp_says_its_version(crissp, tmp_path):
    own = {k: v for k, v in os.environ.items() if k != "CRISSP_ROOT"}  # the project is the folder it runs in
    said = run([str(crissp), "--version"], tmp_path, own)
    assert said.stdout.strip() == f"crissp {VERSION}" and said.stderr == ""
    # F-170: in a project that pins another crissp, it says so loudly (on stderr: the hook compares stdout)
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": {"args": ["crissp==0.0.1", "mcp"]}}}))
    said = run([str(crissp), "--version"], tmp_path, own)
    assert said.stdout.strip() == f"crissp {VERSION}"
    assert f"!! crissp: crissp {VERSION} is running, but this project pins crissp==0.0.1" in said.stderr
    report = run([str(crissp), "version"], tmp_path, {**own, "CRISSP_OFFLINE": "1"}).stdout
    assert report.startswith(f"crissp {VERSION} (running: ") and "project pin: crissp==0.0.1" in report


def project_env(crissp, tmp_path) -> dict:
    """The environment a project's commands run in: a git identity, the pinned crissp first on PATH, no Vibe, the
    scanners as stand-ins in crissp's cache."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Example",
        "GIT_AUTHOR_EMAIL": "example@example.org",
        "GIT_COMMITTER_NAME": "Example",
        "GIT_COMMITTER_EMAIL": "example@example.org",
    }
    env.pop("CRISSP_ROOT", None)
    env["PATH"] = os.pathsep.join([str(crissp.parent), env.get("PATH", "")])  # F-50: the hook finds the pinned crissp
    env["VIBE_HOME"] = str(tmp_path / "vibe-home")  # F-24: no Vibe here, init writes the config and skips the trust
    env["CRISSP_CACHE"] = str(tmp_path / "cache")
    stand_in_scanners(tmp_path / "cache")
    return env


def test_init_makes_a_crissp_project_that_is_green(crissp, tmp_path):
    project = tmp_path / "example"
    project.mkdir()
    env = project_env(crissp, tmp_path)
    said = run(
        [str(crissp), "init", "--yes", "--product", "Example", "--owner", "the product owner"], project, env
    ).stdout
    assert (project / ".git").is_dir() and "git init" in said
    for made in (
        "CLAUDE.md",
        "AGENTS.md",
        "CHANGELOG.md",
        "VERSION",
        ".gitignore",
        ".mcp.json",
        ".vibe/config.toml",
        "crissp/CRISSP.md",
        "crissp/standards/00-principles.md",  # E12-F1-05: the standard lands in every project
        "crissp/standards/thresholds.toml",
        "crissp/CLAUDE.md",
        "crissp/backlog/FINDINGS.md",
        "crissp/testsuite/suites.json",
        "crissp/uxsuite/team.json",
        "crissp/deploy/deploy.json",
        "crissp/deploy/helm/app/Chart.yaml",
        "crissp/deploy/terraform/main.tf",
        ".githooks/pre-commit",
        ".agents/skills/crissp/SKILL.md",
    ):
        assert (project / made).is_file(), made
    text = "".join(
        p.read_text()
        for p in project.rglob("*")
        if p.is_file() and ".git/" not in str(p) and p.suffix in {".md", ".json", ".yaml", ".tf", ""}
    )
    assert "{{PRODUCT}}" not in text and "{{OWNER}}" not in text and "Example" in text
    mcp = json.loads((project / ".mcp.json").read_text())["mcpServers"]["crissp"]
    assert mcp["command"] == "uvx" and mcp["args"] == [f"crissp=={VERSION}", "mcp"]  # the project pins its crissp
    vibe = (project / ".vibe" / "config.toml").read_text()  # F-24: the same server for Vibe
    assert 'name = "crissp"' in vibe and "uvx" in vibe and f"crissp=={VERSION}" in vibe
    assert f"cwd = {json.dumps(str(project.resolve()))}" in vibe  # F-100: names this folder, for Vibe's desktop app
    assert ".vibe/" in (project / ".gitignore").read_text().splitlines()  # F-100: so it stays out of git
    assert not (tmp_path / "vibe-home").exists()
    # F-170: a freshly brought-in project names no other crissp than this one, and no unpinned `uvx crissp <command>`
    files = [str(p.relative_to(project)) for p in project.rglob("*") if p.is_file() and ".git" not in p.parts]
    assert engine_module("pin").strays(project, VERSION, files) == []
    assert run(["git", "log"], project, env, check=False).returncode != 0  # nothing committed: the owner reviews first

    # a second init keeps what is there
    (project / "crissp" / "CLAUDE.md").write_text("ours\n")
    again = run([str(crissp), "init", "--yes", "--product", "Other"], project, env).stdout
    assert (project / "crissp" / "CLAUDE.md").read_text() == "ours\n" and "kept" in again

    # a tiny product, then the full run in its own repository
    backend = project / "app" / "backend"  # D-02: the default layout
    (backend / "tests").mkdir(parents=True)
    (backend / "example.py").write_text("def double(x):\n    return 2 * x\n")
    (backend / "tests" / "conftest.py").write_text('import sys\n\nsys.path.insert(0, ".")\n')
    (backend / "tests" / "test_example.py").write_text(
        "from example import double\n\n\ndef test_double():\n    assert double(2) == 4\n"
    )
    (backend / "tests" / "test_again.py").write_text(  # E1-F1-02: two files, so a machine with CPUs to spare uses xdist
        "from example import double\n\n\ndef test_double_zero():\n    assert double(0) == 0\n"
    )
    run(["git", "add", "-A"], project, env)
    adopted = run(["git", "commit", "-q", "-m", "CRISSP: adopt C.R.I.S.S.P."], project, env)  # the owner reviewed
    assert (
        "crissp hook: CRISSP: the backend's lint (ruff, with its security rules) passed"
        in adopted.stdout + adopted.stderr
    )  # F-50: git linted it first
    nothing = run([str(crissp), "deploy"], project, env, check=False)  # F-04: a project's guards speak `crissp …`
    said = nothing.stdout + nothing.stderr
    assert "crissp deploy --cluster" in said and ".sh" not in said, said
    full = run([str(crissp), "check-all"], project, env, check=False)
    said = full.stdout + full.stderr
    assert full.returncode == 0, said
    if (os.cpu_count() or 1) >= 3:  # E1-F1-02: CPUs to spare, so the backend's two files ran on two workers
        assert "2 workers)" in said, said
    assert (project / "crissp" / "testsuite" / "results").is_dir()
    audited = json.loads(
        (project / "crissp/testsuite/results/audit.json").read_text()
    )  # F-42: every project is audited
    assert "trivy config crissp/deploy/helm/app" in audited["scanned"] and "trivy fs app/backend" in audited["scanned"]
    assert "app/backend/requirements.txt" in audited["absent"]  # a place the tiny product has not got yet
    sast = json.loads((project / "crissp/testsuite/results/sast.json").read_text())  # F-44: the real Semgrep ran
    assert sast["scanned"] == ["semgrep app"] and sast["blocking"] == []
    assert json.loads((project / "crissp/testsuite/results/secrets.json").read_text())["scanned"] == [
        "gitleaks git history"
    ]
    assert "Green: crissp deploy may go." in said and "crissp/" + "check" not in said and ".sh" not in said, said
    # F-06: the first full run says plainly what is left: commit the baseline it wrote, then crissp check
    assert "This was the first full run" in said and "git add crissp/testsuite/coverage-baseline.json" in said, said
    run(["git", "add", "crissp/testsuite/coverage-baseline.json"], project, env)
    run(["git", "commit", "-q", "-m", "Coverage baseline"], project, env)
    moved = run([str(crissp), "check"], project, env, check=False)
    assert moved.returncode == 0 and "Certificate moved: green for this commit." in moved.stdout, (
        moved.stdout + moved.stderr
    )
    assert_a_knot_is_refused(project, env)


def assert_a_knot_is_refused(project, env) -> None:
    """E11-F1-02: crissp's limits for readable code hold in every product: a function of complexity 16 is refused.
    E11-F2-01: the hook's own per-function judgement refuses it first (ruff's C901 says the same in the lint step,
    proven by test_run and by the planted knot every ruff run lints)."""
    branches = "".join(f'    if x == "{n}":\n        y += 1\n' for n in range(15))
    (project / "app/backend/knot.py").write_text(f"def knot(x):\n    y = 0\n{branches}    return y\n")
    run(["git", "add", "app/backend/knot.py"], project, env)
    knot = run(["git", "commit", "-q", "-m", "A knot"], project, env, check=False)
    said = knot.stdout + knot.stderr
    assert knot.returncode != 0 and "knot.py::knot is new and over the limit: cyclomatic complexity 16" in said, said


# E12-F1-06: a product upgrades to stricter limits without going red on old code

CONDITIONS = ["a", "b", "c", "d", "e", "f"] + [f"total > {n}" for n in range(1, 6)]


def route(conditions: list[str]) -> str:
    """A function of six parameters, one branch per condition: complexity 12 with eleven, within 15 and 6 before."""
    body = "".join(f"    if {c}:\n        total += 1\n" for c in conditions)
    return f"def route(a, b, c, d, e, f):\n    total = 0\n{body}    return total\n"


EARLIER = {  # the baselines an earlier crissp wrote, at its limits (complexity 15, 6 parameters, files 500): no record
    "crissp/testsuite/lint-baseline.json": {"folders": {"app/backend": {"functions": {}}}},
    "crissp/testsuite/quality-baseline.json": {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0},
    "crissp/testsuite/clean-paths.json": {"clean": ["app"]},
}


def a_product_from_before_the_stricter_limits(project, env) -> None:
    """Its history: the code and the baselines, committed when nothing in them was over crissp's limits."""
    backend = project / "app" / "backend"
    (backend / "tests").mkdir(parents=True)
    (backend / "routes.py").write_text(route(CONDITIONS))
    (backend / "big.py").write_text("".join(f"def size_{n}(x):\n    return x + {n}\n\n\n" for n in range(225)))
    (backend / "tests" / "conftest.py").write_text('import sys\n\nsys.path.insert(0, ".")\n')
    (backend / "tests" / "test_routes.py").write_text(
        "from big import size_1\nfrom routes import route\n\n\ndef test_route():\n"
        "    assert route(1, 1, 1, 1, 1, 1) == 11 and size_1(1) == 2\n"
    )
    for rel, data in EARLIER.items():
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text(json.dumps(data, indent=1) + "\n")
    run(["git", "init", "-q"], project, env)
    run(["git", "add", "-A"], project, env)
    run(["git", "commit", "-q", "-m", "The product, its baselines from an earlier crissp"], project, env)


def refused(project, env, message: str) -> str:
    """Commit what is staged; it must be refused. What the hook said."""
    done = run(["git", "commit", "-q", "-m", message], project, env, check=False)
    run(["git", "reset", "-q", "--hard"], project, env)
    assert done.returncode != 0, done.stdout + done.stderr
    return done.stdout + done.stderr


def test_a_product_upgrades_to_stricter_limits_and_stays_green(crissp, tmp_path):
    project = tmp_path / "upgraded"
    project.mkdir()
    env = project_env(crissp, tmp_path)
    a_product_from_before_the_stricter_limits(project, env)
    run([str(crissp), "init", "--yes", "--product", "Upgraded", "--owner", "the product owner"], project, env)
    run(["git", "add", "-A"], project, env)
    run(["git", "commit", "-q", "-m", "CRISSP: adopt C.R.I.S.S.P."], project, env)

    repaired = run([str(crissp), "repair", "--yes"], project, env).stdout
    assert "was taken at looser limits" in repaired, repaired
    lint = json.loads((project / "crissp/testsuite/lint-baseline.json").read_text())["folders"]["app/backend"]
    assert lint["functions"]["routes.py::route"] == {"C901": 1, "PLR0913": 1, "PLR0917": 1}, lint
    assert lint["limits"]["functions"]["ccn"] == 10 and lint["limits"]["functions"]["params"] == 4
    run(["git", "add", "-A"], project, env)
    run(["git", "commit", "-q", "-m", "crissp repair --yes: the lint baseline at the stricter limits"], project, env)
    full = run([str(crissp), "check-all"], project, env, check=False)
    said = full.stdout + full.stderr
    assert full.returncode == 0, said
    quality = json.loads((project / "crissp/testsuite/quality-baseline.json").read_text())
    assert quality["complex"] == {"app/backend/routes.py::route": 12} and quality["limits"]["ccn"] == 10
    assert quality["long_files"] == {"app/backend/big.py": 450}
    assert json.loads((project / "crissp/testsuite/clean-paths.json").read_text())["clean"] == []
    run(["git", "add", "-A"], project, env)
    upgraded = run(["git", "commit", "-q", "-m", "Upgraded: what is over the stricter limits, held"], project, env)
    assert upgraded.returncode == 0  # the gate takes the take-in as stricter: its limits came down

    (project / "app/backend/routes.py").write_text(route([*CONDITIONS, "total > 6"]))
    run(["git", "add", "-A"], project, env)
    assert "Touched it, so leave it simpler" in refused(project, env, "The route grew")
    branches = "".join(f"    if x > {n}:\n        y += 1\n" for n in range(10))
    (project / "app/backend/tax.py").write_text(f"def tax(x):\n    y = 0\n{branches}    return y\n")
    run(["git", "add", "-A"], project, env)
    assert "tax.py::tax is new and over the limit: cyclomatic complexity 11" in refused(project, env, "A new knot")
    baseline = project / "crissp/testsuite/quality-baseline.json"
    raised = json.loads(baseline.read_text())
    raised["limits"]["ccn"] = 20
    baseline.write_text(json.dumps(raised, indent=1) + "\n")
    run(["git", "add", "-A"], project, env)
    said = refused(project, env, "Raised by hand")
    assert "crissp/testsuite/quality-baseline.json changed (a baseline (it may only get stricter))" in said, said


def test_mcp_answers_for_the_project_it_is_started_in(crissp, tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "CRISSP_ROOT"}  # as Claude Code starts it: in the project
    env["VIBE_HOME"] = str(tmp_path / "vibe-home")  # F-24: keep the trust file out of a real ~/.vibe
    run([str(crissp), "init", "--yes", "--product", "Example", "--no-git"], project, env)
    (project / "crissp" / "backlog" / "FINDINGS.md").write_text(
        (project / "crissp" / "backlog" / "FINDINGS.md").read_text() + "| F-01 | here | only in this project | E1 |\n"
    )
    hello = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "backlog", "arguments": {"id": "F-01"}},
            }
        )
        + "\n"
    )
    out = subprocess.run(
        [str(crissp), "mcp"], cwd=project, env=env, input=hello, capture_output=True, text=True, timeout=30, check=False
    )
    assert "only in this project" in out.stdout, out.stdout + out.stderr  # this project's backlog, not another's


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-q"]))
