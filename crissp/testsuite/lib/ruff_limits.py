"""crissp's limits as ruff's rules (E11-F1-02): what every Python lint adds, crissp's own and every product's.

    python3 crissp/testsuite/lib/ruff_limits.py [<folder>]      ruff's arguments for the folder, one per line

The rules: complexity (C90), pylint's refactoring rules (PLR0, PLR1, PLR5: branches, statements, arguments, returns,
simpler forms; not PLR2's magic numbers, which a test compares with), returns (RET), flake8-pie (PIE) and commented-out
code (ERA), on top of the project's own selection. Four pylint rules are in ruff's preview: nested blocks, public methods,
locals and positional arguments; preview is on with explicit-preview-rules, so no other preview rule comes along (D-07).
The thresholds are lib/limits.py's hard limits for the project (its suites.json may make them stricter), passed as
--config overrides: the ruff configuration ruff finds for the folder (.ruff.toml, ruff.toml, pyproject.toml) may make one
stricter, never looser (D-04). The folder is the current directory unless named; the project is CRISSP_ROOT, else the
current directory. Standard library only.
"""

import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limits
import project

RULES = ("C90", "PLR0", "PLR1", "PLR5", "RET", "PIE", "ERA")
PREVIEW = ("PLR1702", "PLR0904", "PLR0914", "PLR0917")  # D-07: selected by their full code, the only preview rules
SETTINGS = {  # a limit in lib/limits.py → ruff's setting for it ([lint.<section>] <key>)
    "ccn": ("mccabe", "max-complexity"),
    "branches": ("pylint", "max-branches"),
    "statements": ("pylint", "max-statements"),
    "params": ("pylint", "max-args"),
    "positional": ("pylint", "max-positional-args"),
    "returns": ("pylint", "max-returns"),
    "nesting": ("pylint", "max-nested-blocks"),
    "public_methods": ("pylint", "max-public-methods"),
    "locals": ("pylint", "max-locals"),
}
CONFIGS = (".ruff.toml", "ruff.toml", "pyproject.toml")  # ruff's own order within one folder


def ruff_table(path: Path) -> dict | None:
    """The ruff configuration in a file, or None: no file, not TOML (ruff says so itself), a pyproject.toml without
    [tool.ruff]."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    if path.name == "pyproject.toml":
        data = data.get("tool", {}).get("ruff")
    return data if isinstance(data, dict) else None


def configuration(folder: Path, root: Path) -> dict:
    """The ruff configuration ruff uses for the folder: the first file with one, from the folder up to the project."""
    for where in (folder, *folder.parents):
        found = (ruff_table(where / name) for name in CONFIGS)
        table = next((t for t in found if t is not None), None)
        if table is not None:
            return table
        if where == root:
            break
    return {}


def own_value(table: dict, section: str, key: str) -> int | None:
    """The configuration's own number for a setting: [lint.<section>], or ruff's older top-level [<section>]."""
    lint = table.get("lint")
    for where in (lint if isinstance(lint, dict) else {}, table):
        part = where.get(section)
        value = part.get(key) if isinstance(part, dict) else None
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    return None


def thresholds(conf: dict, table: dict) -> dict[str, int]:
    """Each ruff setting at the stricter of the project's hard limit and the ruff configuration's own value."""
    out = {}
    for name, (section, key) in SETTINGS.items():
        own = own_value(table, section, key)
        hard = limits.hard(conf, name)
        out[f"lint.{section}.{key}"] = min(hard, own) if own else hard
    return out


def args(conf: dict, table: dict) -> list[str]:
    """ruff's arguments: the rules on top of the selection, preview for the four, and every threshold."""
    overrides = {"lint.preview": "true", "lint.explicit-preview-rules": "true"}
    overrides |= {k: str(v) for k, v in thresholds(conf, table).items()}
    return [
        "--extend-select",
        ",".join(RULES + PREVIEW),
        *(a for k, v in overrides.items() for a in ("--config", f"{k} = {v}")),
    ]


def project_limits(root: Path) -> dict:
    """The limits that hold for the project; crissp's own when its suites.json cannot be read (the run says why)."""
    try:
        return project.load(root)["complexity"]
    except project.ConfigError:
        return limits.parse(None)


def main(argv: list[str], env: dict, cwd: Path) -> int:
    if len(argv) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(env.get("CRISSP_ROOT") or cwd).resolve()
    folder = Path(argv[0]).resolve() if argv else cwd.resolve()
    print("\n".join(args(project_limits(root), configuration(folder, root))))
    return 0


if __name__ == "__main__":  # run by lib/steps.sh (ruff_check); main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ), Path.cwd()))
