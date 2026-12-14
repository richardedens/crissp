"""Test first (E11-F10-13), what reaches what: the project's sources at a commit, with changes laid over them, the
modules each file imports and the code its tests reach, round about; and a temporary worktree of a commit.

    Tree.at(root, commit)      the tracked Python, TypeScript and JavaScript files and package.json files of a commit,
                               read in one git cat-file run (an empty tree when the commit is none)
    tree.over(changes)         the same tree with the changes laid over it
    tree.tests()               its pytest, vitest and jest files
    tree.reached(starts)       every file the files in starts import, round about, themselves too: Python by its
                               dotted names (from a.b import c: a.b and a.b.c; a relative import from its folder), the
                               frontend by crissp's resolver (lib/arch_frontend.py: relative, @/ and ~/ imports); a
                               Python file loaded by a literal path (spec_from_file_location, runpy.run_path) too
    tree.package(rel)          the folder of the nearest package.json above a file ("" for none)
    worktree(root, commit)     a context: a temporary git worktree of the commit, removed afterwards, with nothing left
                               in the project (no hooks run)
    inside(tree, rel)          whether a path resolves inside the worktree (no symlink there leads out of it)
    outside(tree, rels)        the paths that do not
    lay(tree, files)           (path, bytes) each written into the worktree, never a path outside() names

git runs without git's own environment (lib/git_env.py), so a worktree made under the commit hook never touches the
hook's index or repository.

Standard library only.
"""

import ast
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_frontend
import test_first_cases
from git_env import without_git
from test_first_units import FRONTEND, text, tokens

PACKAGE = "package.json"


class TreeError(Exception):
    """A worktree of the commit could not be made."""


def git(root: Path, *args: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    """git in the project, without git's own environment (F-228: under the commit hook GIT_INDEX_FILE would make a
    worktree add write the hook's index)."""
    argv = ["git", "-C", str(root), *args]
    return subprocess.run(argv, input=data, capture_output=True, env=without_git(os.environ), check=False)


def _source(rel: str) -> bool:
    return rel.endswith((".py", *FRONTEND)) or rel.rsplit("/", 1)[-1] == PACKAGE


def _batch(out: bytes, names: list[str]) -> dict[str, str]:
    """git cat-file --batch's answer: each object's header line, its bytes and a newline; "missing" for none."""
    found, at = {}, 0
    for name in names:
        end = out.index(b"\n", at)
        header = out[at:end].split()
        at = end + 1
        if header[-1] == b"missing":
            continue
        size = int(header[2])
        found[name] = text(out[at : at + size])
        at += size + 1
    return found


def _python_names(rel: str) -> set[str]:
    """The dotted names a Python file is imported by: every tail of its path (a/b/c.py: a.b.c, b.c, c)."""
    parts = rel.removesuffix(".py").split("/")
    parts = parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts
    return {".".join(parts[k:]) for k in range(len(parts))}


def _from(rel: str, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    folder = rel.split("/")[:-1]
    folder = folder[: len(folder) - (node.level - 1)] if node.level > 1 else folder
    return ".".join([*folder, *([node.module] if node.module else [])])


LOADERS = {"spec_from_file_location": 1, "run_path": 0}  # a call that loads a file by its path: the argument naming it


def _dotted(path: str) -> str:
    """The dotted name of a literal file path (lib/check.py: lib.check), as an import names it."""
    return ".".join(p for p in path.removesuffix(".py").split("/") if p not in ("", ".", ".."))


def _loaded(node: ast.Call) -> set[str]:
    """E11-F11-02 AC-13: the files a call loads by a literal path (importlib.util.spec_from_file_location,
    runpy.run_path), by their dotted names: reached as an import is, per file."""
    name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
    at = LOADERS.get(name)
    if at is None or len(node.args) <= at:
        return set()
    found = (n.value for n in ast.walk(node.args[at]) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return {_dotted(path) for path in found if path.endswith(".py")}


def _names(rel: str, node: ast.AST) -> set[str]:
    """The dotted names one node of a Python file brings in: an import, a from-import, a load by a literal path."""
    if isinstance(node, ast.Import):
        return {alias.name for alias in node.names}
    if isinstance(node, ast.ImportFrom):
        module = _from(rel, node)
        return {module, *(f"{module}.{alias.name}".strip(".") for alias in node.names)}
    return _loaded(node) if isinstance(node, ast.Call) else set()


def python_imports(rel: str, source: str) -> set[str]:
    """The dotted names a Python file imports, or loads by a literal path."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    return set().union(*(_names(rel, node) for node in ast.walk(tree)))


class Tree:
    """The project's sources at a commit: their text by path, and what each imports."""

    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = texts
        self.index: dict[str, set[str]] | None = None
        self.imported: dict[str, set[str]] = {}

    @classmethod
    def at(cls, root: Path, commit: str) -> "Tree":
        listed = git(root, "ls-tree", "-r", "-z", "--name-only", commit)
        names = [n for n in text(listed.stdout).split("\0") if n and _source(n)] if listed.returncode == 0 else []
        if not names:
            return cls({})
        done = git(root, "cat-file", "--batch", data="".join(f"{commit}:{n}\n" for n in names).encode())
        return cls(_batch(done.stdout, names))

    def over(self, changes) -> "Tree":
        texts = dict(self.texts)
        for rel, _, new in changes:
            texts.pop(rel, None)
            texts.update({rel: text(new)} if new is not None and _source(rel) else {})
        return Tree(texts)

    def tests(self) -> list[str]:
        return sorted(r for r in self.texts if test_first_cases.python_test(r) or test_first_cases.frontend_test(r))

    def package(self, rel: str) -> str:
        folders = rel.split("/")[:-1]
        found = ("/".join(folders[:k]) for k in range(len(folders), -1, -1))
        return next((f for f in found if (f + "/" if f else "") + PACKAGE in self.texts), "")

    def _python(self, rel: str) -> set[str]:
        if self.index is None:
            self.index = {}
            for path in (p for p in self.texts if p.endswith(".py")):
                for name in _python_names(path):
                    self.index.setdefault(name, set()).add(path)
        return {path for name in python_imports(rel, self.texts[rel]) for path in self.index.get(name, ())}

    def _frontend(self, rel: str) -> set[str]:
        files, base = set(self.texts), self.package(rel)
        found = (
            arch_frontend.resolve(spec, rel, base, files)
            for spec, _ in arch_frontend.statements(tokens(rel, self.texts[rel]))
        )
        return {target for kind, target in filter(None, found) if kind == "module"}

    def imports(self, rel: str) -> set[str]:
        if rel not in self.imported:
            reader = self._python if rel.endswith(".py") else self._frontend
            self.imported[rel] = reader(rel) if rel.endswith((".py", *FRONTEND)) else set()
        return self.imported[rel]

    def reached(self, starts) -> set[str]:
        seen, todo = set(), [s for s in starts if s in self.texts]
        while todo:
            rel = todo.pop()
            if rel not in seen:
                seen.add(rel)
                todo += sorted(self.imports(rel) - seen)
        return seen


@contextlib.contextmanager
def worktree(root: Path, commit: str) -> Iterator[Path]:
    """A temporary worktree of the commit (no hooks run), removed afterwards, its entry in .git pruned."""
    tmp = Path(tempfile.mkdtemp(prefix="crissp-test-first-"))
    where = tmp / "base"
    made = git(root, "-c", "core.hooksPath=/dev/null", "worktree", "add", "--detach", "--quiet", str(where), commit)
    try:
        if made.returncode:
            raise TreeError(f"no worktree of {commit}: {text(made.stderr).strip()[-300:]}")
        yield where
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        git(root, "worktree", "prune")


def inside(tree: Path, rel: str) -> bool:
    """Whether the path resolves inside the worktree, through every symlink on its way."""
    return (tree / rel).resolve().is_relative_to(tree.resolve())


def outside(tree: Path, rels: list[str]) -> set[str]:
    """The paths that resolve outside the worktree: a symlink at the commit leads them out of it (F-228)."""
    return {rel for rel in rels if not inside(tree, rel)}


def lay(tree: Path, files: list[tuple[str, bytes]]) -> None:
    """Each file written into the worktree; one whose path resolves outside it is never written (F-228)."""
    for rel, data in files:
        if not inside(tree, rel):
            continue
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_bytes(data)
