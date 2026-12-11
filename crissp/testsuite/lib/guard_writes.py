"""What a simple shell command writes (F-192, F-196), split from lib/guards.py: the files it names that it writes,
read per command as lib/shellread.py hands them over (sed -i, perl -pi, tee, cp, mv, rm, git checkout/restore/apply,
find -delete and -exec, python -c and node -e that open a file to write, a reader's --output). A command not known
to only read writes what it names. The agents' guard and the tripwire judge those files (lib/guards.py: tricks).

    written(cmd)               every file a simple command writes, as it names them
    operands / git_globals     its arguments that are no option; git's -C folders, -c settings and subcommand

Standard library only.
"""

import itertools
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellread import SHELLS, Command, make, resolve  # F-192: one shell reader

READERS = {
    *("cat", "head", "tail", "less", "more", "ls", "grep", "egrep", "fgrep", "rg", "ag", "wc", "diff", "cmp", "file"),
    *("stat", "du", "df", "tree", "jq", "sort", "uniq", "cut", "tr", "nl", "column", "paste", "join", "comm", "fold"),
    *("echo", "printf", "test", "[", "[[", "true", "false", ":", "cd", "pushd", "popd", "pwd", "which", "type", "for"),
    *("basename", "dirname", "realpath", "readlink", "sha256sum", "sha1sum", "shasum", "md5", "md5sum", "xxd", "od"),
    *("hexdump", "strings", "sleep", "date", "printenv", "export", "set", "unset", "source", ".", "wait", "kill"),
    *("pkill", "ps", "pgrep", "lsof", "curl", "wget", "kubectl", "helm", "open", "case", "esac", "read", "local"),
    *("declare", "shift", "return", "exit", "break", "continue", "trap", "id", "whoami", "hostname", "uname", "fi"),
    *("done", "}", "yes", "seq", "expr", "mkdir", "gh", "crissp", "", "bc", "tput", "clear", "history", "ulimit"),
}
# a reader's options that write a file: (the option, the file after it or after its =)
READER_OUTPUT = {
    "sort": ("-o", "--output"),
    "curl": ("-o", "--output"),
    "wget": ("-O", "--output-document", "-o", "--output-file", "-a", "--append-output"),
    "less": ("-o", "-O", "--log-file", "--LOG-FILE"),
}
OUTPUT = ("--output", "--output-file", "--output-document", "--log-file")  # any command's
RUNS_MORE = ("--pre",)  # a reader's option that runs another command: what that writes is not known
CODE_FLAGS = ("-c", "-e", "--eval", "-p", "--print")
CODE_RUNNERS = {"node", "ruby", "deno", "bun"}
CODE_WRITES = re.compile(
    r"\bopen\([^)]*,\s*(?:mode\s*=\s*)?['\"][^'\"]*[wax+]|\.open\(\s*['\"][^'\"]*[wax+]|\.write_(?:text|bytes)\("
    r"|\bshutil\.(?:copy\w*|move|rmtree)\(|\bos\.(?:remove|unlink|rename|replace|truncate|rmdir)\("
    r"|\.(?:unlink|rename|touch|rmdir)\(|\b(?:write|append)FileSync\(|\bfs\.(?:writeFile|appendFile|rm|unlink|rename"
    r"|copyFile)\w*\("
)
LITERAL = re.compile(r"(['\"])([^'\"\n]+)\1")
GIT_GLOBAL = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")
GIT_PATHLESS = {
    *("diff", "log", "show", "status", "grep", "ls-tree", "ls-files", "blame", "rev-parse", "rev-list", "describe"),
    *("branch", "tag", "fetch", "remote", "config", "shortlog", "cat-file", "show-ref", "for-each-ref", "merge-base"),
    *("name-rev", "reflog", "worktree", "notes", "check-ignore", "check-attr", "var", "help", "version", "init"),
    *("clone", "push", "gc", "fsck", "format-patch", "range-diff", "whatchanged", "count-objects", "stash", "merge"),
    *("pull", "rebase", "cherry-pick", "revert", "switch", "bisect", "submodule", "sparse-checkout", "lfs", "reset"),
    *("add", "commit", ""),
}
APPLY_CHECKS = {"--check", "--stat", "--numstat", "--summary", "--cached"}


def operands(args: list[str], with_value: tuple = ()) -> list[str]:
    """The arguments that are no option (nor an option's value); after -- all of them."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return out + args[i + 1 :]
        if a.startswith("-") and a != "-":
            i += 2 if a in with_value else 1
            continue
        out.append(a)
        i += 1
    return [a for a in out if a != "-"]


def _flag_values(args: list[str], flags: tuple) -> list[str]:
    """The values of these options: -o FILE, --output FILE, --output=FILE, -sSo FILE, -oFILE."""
    out = []
    for i, a in enumerate(args):
        follows = args[i + 1 : i + 2]
        for flag in flags:
            short = len(flag) == 2 and a.startswith("-") and not a.startswith("--")
            if a == flag or (short and a.endswith(flag[1]) and flag[1] not in a[1:-1]):
                out += follows
            elif flag.startswith("--") and a.startswith(flag + "="):
                out.append(a[len(flag) + 1 :])
            elif short and a.startswith(flag) and len(a) > 2:
                out.append(a[2:])
    return out


def _in_place(args: list[str], code: str, with_value: tuple = ()) -> list[str]:
    """The files sed -i / perl -pi edit in place: its operands without the script (given by -e/-f or the first)."""
    kinds, files, i = set(), [], 0
    while i < len(args):
        kind, step = _sed_word(args, i, code, with_value)
        kinds.add(kind)
        files += [args[i]] if kind == "file" else []
        i += step
    if "inplace" not in kinds:
        return []
    return files if "script" in kinds else files[1:]


def _sed_word(args: list[str], i: int, code: str, with_value: tuple) -> tuple[str, int]:
    """What one of sed's or perl's arguments is (inplace, script, option, file) and how many words it takes."""
    a = args[i]
    letters = a[1:] if a.startswith("-") and not a.startswith("--") else ""
    if a.startswith("--in-place"):
        return "inplace", 1
    if a.startswith(("--expression", "--file")) or (letters and "i" not in letters and letters[-1] in code):
        return "script", 1 if "=" in a else 2
    if "i" in letters:
        return "inplace", 2 if a == "-i" and args[i + 1 : i + 2] == [""] else 1  # BSD sed: -i '' (no backup)
    if a in with_value:
        return "option", 2
    return ("option" if a.startswith("-") else "file"), 1


def _patch_text(path: str, cwd: Path) -> str:
    """A patch file's text; "" when it cannot be read."""
    try:
        return Path(resolve(path, cwd)).read_text(errors="replace")
    except OSError:
        return ""


def _patch_target(line: str) -> str | None:
    """The file a patch's +++ line names (its a/ or b/ taken off); None for another line or /dev/null."""
    name = line[4:].split("\t")[0].strip() if line.startswith("+++ ") else ""
    if not name or name == "/dev/null":
        return None
    return name[2:] if name.startswith(("a/", "b/")) else name


def _patched(paths: list[str], cwd: Path) -> list[str]:
    """The files a patch file names (+++ b/path)."""
    lines = (line for path in paths for line in _patch_text(path, cwd).splitlines())
    return [name for line in lines if (name := _patch_target(line)) is not None]


def git_globals(args: list[str]) -> tuple[list[str], list[str], list[str]]:
    """git's -C folders, what its -c set, and the subcommand with its arguments."""
    dirs, configs = [], []
    while args and args[0].startswith("-"):
        if args[0] in GIT_GLOBAL and len(args) > 1:
            dirs += [args[1]] if args[0] == "-C" else []
            configs += [args[1]] if args[0] == "-c" else []
            args = args[2:]
        else:
            args = args[1:]
    return dirs, configs, args


def _git_restore(rest: list[str], base: Path) -> list[str]:
    """git restore writes the work tree, unless it only restores the index (--staged without --worktree)."""
    short = "".join(a[1:] for a in rest if a.startswith("-") and not a.startswith("--"))
    staged_only = ("--staged" in rest or "S" in short) and "--worktree" not in rest and "W" not in short
    return [] if staged_only else operands(rest, ("-s", "--source"))


GIT_WRITERS = {
    "restore": _git_restore,
    "checkout": lambda rest, base: (
        rest[rest.index("--") + 1 :] if "--" in rest else operands(rest, ("-b", "-B", "--orphan"))
    ),
    "apply": lambda rest, base: [] if APPLY_CHECKS & set(rest) else _patched(operands(rest), base),
    "rm": lambda rest, base: [] if "--cached" in rest else operands(rest),
}
GIT_WRITERS["am"] = GIT_WRITERS["apply"]


def _git_writes(cmd: Command) -> list[str]:
    dirs, configs, args = git_globals(cmd.args)
    sub, rest = (args[0], args[1:]) if args else ("", [])
    if configs:
        paths = operands(rest)  # -c may set a pager, an editor or a filter: what that writes is not known
    elif sub in GIT_WRITERS:
        paths = GIT_WRITERS[sub](rest, Path(resolve(os.path.join(".", *dirs), cmd.cwd)))
    else:
        paths = [] if sub in GIT_PATHLESS else operands(rest)
    return [os.path.join(*dirs, p) for p in paths]


def _find_writes(cmd: Command) -> list[str]:
    args = cmd.args
    starts = list(itertools.takewhile(lambda a: not a.startswith(("-", "(", "!")), args)) or ["."]
    named = _flag_values(args, ("-name", "-iname"))[:1]
    files = [f"{s}/*{named[0].lstrip('*') if named else ''}" for s in starts]  # find crissp/backlog -name '*.md'
    out = files if "-delete" in args else []
    for i, a in enumerate(args):
        if a in ("-exec", "-execdir", "-ok", "-okdir"):
            end = next((j for j in range(i + 1, len(args)) if args[j] in (";", "+")), len(args))
            inner = args[i + 1 : end]
            out += written(make([w for w in inner if w != "{}"] + (files if "{}" in inner else []), cmd.cwd))
    return out


def _copies(cmd: Command) -> list[str]:
    """cp, install, ln, rsync: the last operand, or every file into -t's folder."""
    into = _flag_values(cmd.args, ("-t", "--target-directory"))
    ops = operands(cmd.args, ("-m", "-o", "-g", "-t", "--target-directory", "-S", "--suffix", "-e"))
    if into:
        return [os.path.join(into[0], os.path.basename(op)) for op in ops]
    return ops[-1:]


def _code_writes(cmd: Command) -> list[str]:
    """What python -c / node -e (or a here-document fed to them) writes: the paths its code names, when it writes."""
    code = next((cmd.args[i + 1] for i, a in enumerate(cmd.args[:-1]) if a in CODE_FLAGS), None)
    script = next((a for a in cmd.args if not a.startswith("-") or a == "-"), None)
    if code is None and script in (None, "-"):
        code = cmd.body
    if code is None:
        return []  # a script or a module: what it writes is not known from the line (the commit's guard holds it)
    return [m.group(2) for m in LITERAL.finditer(code)] if CODE_WRITES.search(code) else []


WRITERS = {
    "sed": lambda c: _in_place(c.args, "ef", ("-l", "--line-length")),
    "perl": lambda c: _in_place(c.args, "eE", ("-I", "-M", "-m")),
    "awk": lambda c: (
        [a for a in operands(c.args, ("-F", "-v", "-f"))[1:] if a != "inplace"] if "inplace" in c.args else []
    ),
    "dd": lambda c: [a[3:] for a in c.args if a.startswith("of=")],
    "patch": lambda c: (
        operands(c.args, ("-p", "-d", "-i", "-o", "-r", "-B"))
        + _patched([c.stdin or "/nowhere", *_flag_values(c.args, ("-i",))], c.cwd)
    ),
    "git": _git_writes,
    "find": _find_writes,
    "docker": lambda c: [op for op in operands(c.args)[-1:] if ":" not in op] if c.args[:1] == ["cp"] else [],
    "eval": lambda c: [],
    **dict.fromkeys(("cp", "install", "ln", "rsync", "scp"), _copies),
    **{name: (lambda c: operands(c.args, ("-s", "--size"))) for name in ("tee", "mv", "truncate", "touch", "shred")},
    **{name: (lambda c: [p for op in operands(c.args) for p in (op, f"{op}/*")]) for name in ("rm", "unlink", "rmdir")},
    **{name: (lambda c: operands(c.args)[1:]) for name in ("chmod", "chown", "chgrp")},
    **{name: (lambda c: [] if "-c" in c.args else operands(c.args)) for name in SHELLS},
}
WRITERS["gawk"] = WRITERS["awk"]


def written(cmd: Command) -> list[str]:
    """Every file a simple command writes, as it names them (resolved against its folder by the caller)."""
    out = list(cmd.targets) + _flag_values(cmd.args, OUTPUT)
    if cmd.name in WRITERS:
        return out + WRITERS[cmd.name](cmd)
    if cmd.name.startswith("python") or cmd.name in CODE_RUNNERS:
        return out + _code_writes(cmd)
    if cmd.name in READERS and not any(a.startswith(RUNS_MORE) for a in cmd.args):
        return out + _flag_values(cmd.args, READER_OUTPUT.get(cmd.name, ()))
    return out + operands(cmd.args)  # a command not known to only read: what it names may be written
