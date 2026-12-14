"""Which files the quality step measures (lib/quality.py), picked from what is tracked under suites.json's paths.

- The code: every file of a code suffix, without tests, vendored code and suites.json's `exclude` globs. Complexity,
  cognitive complexity, duplication and length are measured over it.
- The test files (E11-F1-07, D-23, D-24): every file of a code suffix that the test globs name, without vendored code.
  They are measured for their length only, and suites.json's `exclude` does not keep them out: it is for code.

Pure, apart from tracked() (git ls-files, or every file without git). Standard library only.
"""

import fnmatch
import subprocess
from pathlib import Path

CODE = {
    ".py",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".vue",
    ".svelte",
    ".go",
    ".java",
    ".kt",
    ".cs",
    ".rb",
    ".php",
    ".rs",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".swift",
    ".scala",
    ".lua",
}
TESTS = ("*/tests/*", "*/test/*", "*/__tests__/*", "*/test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*")
VENDORED = ("*/node_modules/*", "*/dist/*", "*/build/*", "*/vendor/*", "*.min.js")
EXCLUDE = (*TESTS, *VENDORED, "*/migrations/*")  # what the code leaves out, before suites.json's own globs


def paths(conf: dict) -> list[str]:
    return conf.get("paths") or ["app"]


def _matches(file: str, globs) -> bool:
    return any(fnmatch.fnmatch("/" + file, g) for g in globs)


def under(file: str, conf: dict) -> bool:
    """A file under the paths."""
    return any(file == p or file.startswith(p.rstrip("/") + "/") for p in paths(conf))


def tracked(root: Path, conf: dict) -> list[str]:
    """Every tracked file under the paths (every file there without git)."""
    here = [p for p in paths(conf) if (root / p).exists()]
    if not here:
        return []
    if not (root / ".git").exists():
        return [str(f.relative_to(root)) for p in here for f in (root / p).rglob("*") if f.is_file()]
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", *here], cwd=root, capture_output=True, text=True, check=False
    ).stdout
    return [f for f in out.split("\0") if f]


def code_files(found: list[str], conf: dict) -> list[str]:
    """The code among the files found: no tests, no vendored code, nothing suites.json's exclude names."""
    skip = EXCLUDE + tuple(conf.get("exclude", []))
    return sorted(f for f in set(found) if Path(f).suffix in CODE and not _matches(f, skip))


def is_test(file: str) -> bool:
    """A test file: code that the test globs name, not vendored."""
    return Path(file).suffix in CODE and _matches(file, TESTS) and not _matches(file, VENDORED)


def test_files(found: list[str], conf: dict) -> list[str]:
    """The test files among the files found under the paths; suites.json's exclude does not keep one out (D-24)."""
    return sorted(f for f in set(found) if is_test(f) and under(f, conf))


def files(root: Path, conf: dict) -> list[str]:
    """The code to measure: tracked files (every file without git) under the paths, without tests and vendored code."""
    return code_files(tracked(root, conf), conf)
