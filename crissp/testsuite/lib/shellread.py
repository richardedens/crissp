"""One reader of shell commands, for the agents' guard and the tripwire (F-192, F-196: lib/guards.py,
lib/tripwire.py).

A command is read as bash reads it: its here-documents and substitutions ($( ), backticks, <( ), >( )) apart, then
its quotes, its simple commands (at ; && || | & and new lines), their redirections, the VAR=value before them, the
wrappers in front (sudo, env, timeout, uvx) and the folder a cd moved to. What it cannot read for sure (an unclosed
quote, substitution or here-document, a redirection to nothing) is None: the command is then judged whole, by the
patterns of lib/guards.py (when unsure, refuse).

    commands(command, cwd)   the simple commands of a shell command, in order, or None when unsure

Standard library only.
"""

import dataclasses
import os
import re
from pathlib import Path

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
MARK = "\x00"
HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([\w.-]+))")
REDIRECTS = ("&>>", "&>", ">>", ">|", ">&", "<>", "<&", "<<<", ">", "<")
WRITE_REDIRECTS = {"&>>", "&>", ">>", ">|", ">&", "<>", ">"}
OPS = ("&&", "||", ";;", "|&", ";&", ";", "|", "&", "(", ")")
ASSIGN = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.DOTALL)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time"}
# a wrapper runs the command after it: (the options that take a value)
WRAPPERS = {
    "sudo": ("-u", "-g", "-C", "-h", "-p", "-U"),
    "env": ("-u", "-C", "-S", "--unset", "--chdir"),
    "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "nice": ("-n", "--adjustment"),
    "nohup": (),
    "command": (),
    "builtin": (),
    "exec": ("-a",),
    "xargs": ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "--max-args", "--max-procs", "--delimiter"),
    "uvx": (
        "--from",
        "--with",
        "--with-requirements",
        "--with-editable",
        "--python",
        "-p",
        "--index",
        "--index-url",
        "--extra-index-url",
        "--directory",
        "--project",
        "--env-file",
        "-w",
    ),
}
UV_RUN = WRAPPERS["uvx"]


@dataclasses.dataclass
class Command:
    """One simple command: its words as typed, the command they run (name, args: after the wrappers), the variables
    it gets, where its redirections write, the folder it runs in, what it reads on stdin (a file or a here-document's
    body) and whether its output is piped into the next one."""

    words: list[str]
    name: str
    args: list[str]
    env: dict[str, str]
    targets: list[str]
    cwd: Path
    stdin: str | None = None
    body: str | None = None
    piped: bool = False


def make(words: list[str], cwd: Path, env: dict | None = None, **more) -> Command:
    head, args, extra = _unwrap(words)
    name = re.split(r"[=@<>!~\[]", os.path.basename(head))[0]  # uvx crissp==<version> runs crissp
    return Command(list(words), name, args, {**(env or {}), **extra}, more.pop("targets", []), cwd, **more)


def skip_options(words: list[str], with_value: tuple) -> list[str]:
    while words and words[0].startswith("-"):
        if words[0] == "--":
            return words[1:]
        words = words[2:] if words[0] in with_value else words[1:]
    return words


def _unwrap(words: list[str]) -> tuple[str, list[str], dict[str, str]]:
    """(the command a line runs, its arguments, the variables a wrapper set), past the keywords and wrappers."""
    env: dict[str, str] = {}
    while words:
        head = os.path.basename(words[0])
        if head in KEYWORDS:
            words = words[1:]
            continue
        if head == "uv" and words[1:2] == ["run"]:
            head, words = "uvx", words[1:]
        if head not in WRAPPERS:
            break
        words = skip_options(words[1:], WRAPPERS[head])
        while head == "env" and words and ASSIGN.match(words[0]):
            key, value = ASSIGN.match(words[0]).groups()
            env[key], words = value, words[1:]
        if head == "timeout":
            words = words[1:]  # the duration
    return (words[0] if words else ""), words[1:], env


def commands(command: str, cwd: Path) -> list[Command] | None:
    """The simple commands of a shell command, in order (a substitution's after its line), or None when crissp
    cannot read it for sure."""
    found = _heredocs(command)
    if found is None:
        return None
    text, bodies = found
    return _read(text, Path(cwd), Reading(bodies))


def _heredocs(command: str) -> tuple[str, list[str]] | None:
    """The command without its here-documents' bodies (each operator a mark), and the bodies."""
    lines, out, bodies = command.split("\n"), [], []
    i = 0
    while i < len(lines):
        found: list[tuple[bool, str]] = []

        def mark(m: re.Match, found=found) -> str:
            found.append((m.group(1) == "-", m.group(2) or m.group(3) or m.group(4) or ""))
            return f" {MARK}H{len(bodies) + len(found) - 1}{MARK} "

        out.append(HEREDOC.sub(mark, lines[i]))
        i += 1
        for strip, delimiter in found:
            body = []
            while i < len(lines) and (lines[i].lstrip("\t") if strip else lines[i]) != delimiter:
                body.append(lines[i])
                i += 1
            if i == len(lines):
                return None  # never closed: what follows could be a command
            bodies.append("\n".join(body))
            i += 1
    return "\n".join(out), bodies


def _scan(text: str, start: int = 0, quote: str = ""):
    """Each character bash acts on from start: (where, the character, the quote it is in: "", ' or \"), an escaped
    character (outside single quotes) passed over with its backslash."""
    i = start
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            i += 2
            continue
        yield i, c, quote
        if c in "'\"" and quote in ("", c):
            quote = "" if quote else c
        i += 1


def _closing(text: str, i: int) -> int | None:
    """Where the substitution that starts at i ends (its ) or backtick)."""
    if text[i] == "`":
        end = text.find("`", i + 1)
        return end if end >= 0 else None
    depth = 1
    for j, c, quote in _scan(text, i + 2):
        if quote or c not in "()":
            continue
        depth += 1 if c == "(" else -1
        if depth == 0:
            return j
    return None


def _starts_substitution(text: str, i: int, quote: str) -> bool:
    if quote == "'":
        return False
    return text[i] == "`" or text.startswith("$(", i) or (not quote and text.startswith(("<(", ">("), i))


def _next_substitution(text: str, start: int, quote: str) -> tuple[int, str] | None:
    """Where the next substitution from start begins, and the quote it is in."""
    return next(((i, q) for i, _, q in _scan(text, start, quote) if _starts_substitution(text, i, q)), None)


def _substitutions(text: str) -> tuple[str, list[str]] | None:
    """The text with each substitution a mark, and what they run."""
    out, subs, start, quote = [], [], 0, ""
    while (found := _next_substitution(text, start, quote)) is not None:
        begin, quote = found
        end = _closing(text, begin)
        if end is None:
            return None
        subs.append(text[begin + (1 if text[begin] == "`" else 2) : end])
        out += [text[start:begin], f"{MARK}S{len(subs) - 1}{MARK}"]
        start = end + 1
    return "".join([*out, text[start:]]), subs


def _quoted(text: str, i: int) -> tuple[str | None, int]:
    """A quoted part of a word (or one escaped character) and where the text goes on; None when it is not closed."""
    if text[i] == "\\":
        return text[i + 1 : i + 2], i + 2
    if text[i] == "'":
        end = text.find("'", i + 1)
        return (None, i) if end < 0 else (text[i + 1 : end], end + 1)
    out, j = [], i + 1
    while j < len(text) and text[j] != '"':
        if text[j] == "\\" and text[j + 1 : j + 2] in ('"', "\\", "$", "`", "\n"):
            out.append(text[j + 1].replace("\n", ""))
            j += 2
        else:
            out.append(text[j])
            j += 1
    return (None, j) if j >= len(text) else ("".join(out), j + 1)


def _operator(text: str, i: int) -> tuple[str, str] | None:
    redirect = next((r for r in REDIRECTS if text.startswith(r, i)), None)
    if redirect:
        return "redir", redirect
    op = next((o for o in OPS if text.startswith(o, i)), None)
    return ("op", op) if op else None


def _tokens(text: str) -> list[tuple[str, str]] | None:
    """The words ("w"), operators ("op": a new line is ;) and redirections ("redir") of a text, its quotes gone."""
    tokens: list[tuple[str, str]] = []
    word: list[str] | None = None
    i = 0
    while i < len(text):
        if text.startswith("\\\n", i):
            i += 2  # a line that goes on
            continue
        op = _operator(text, i) if text[i] not in "'\"\\" else None
        if _separates(text[i], op, word):
            _end_word(tokens, word, op)
            word, i = None, _after_separator(text, i, op, tokens)
            continue
        part, i = _word_part(text, i)
        if part is None:
            return None
        word = (word or []) + [part]
    _end_word(tokens, word, None)
    return tokens


def _separates(c: str, op: tuple[str, str] | None, word: list[str] | None) -> bool:
    """Whether a character ends a word: a space, a new line, an operator, or the # of a comment (at a word's start)."""
    return c in " \t\n" or op is not None or (c == "#" and word is None)


def _word_part(text: str, i: int) -> tuple[str | None, int]:
    """The part of a word at i (quoted, an escaped character, or one plain character; None when a quote is not
    closed) and where the text goes on."""
    return _quoted(text, i) if text[i] in "'\"\\" else (text[i], i + 1)


def _end_word(tokens: list, word: list[str] | None, op: tuple[str, str] | None) -> None:
    if word is not None and not (op and op[0] == "redir" and "".join(word).isdigit()):  # 2> : its file descriptor
        tokens.append(("w", "".join(word)))


def _after_separator(text: str, i: int, op: tuple[str, str] | None, tokens: list) -> int:
    """Where the text goes on after a space, an operator, a new line (a ;) or a comment."""
    if op:
        tokens.append(op)
        return i + len(op[1])
    if text[i] == "#":
        end = text.find("\n", i)
        return end if end >= 0 else len(text)
    if text[i] == "\n":
        tokens.append(("op", ";"))
    return i + 1


def _expand(word: str, scope: dict, cwd: Path) -> str:
    """$NAME and ${NAME} the command set before (and HOME, TMPDIR, USER, PWD), and a leading ~."""

    def value(m: re.Match) -> str:
        key = m.group(1) or m.group(2)
        if key in scope:
            return scope[key]
        if key == "PWD":
            return str(cwd)
        return os.environ.get(key, m.group(0)) if key in ("HOME", "TMPDIR", "USER") else m.group(0)

    word = VARIABLE.sub(value, word)
    if MARK in word:  # F-211: ~$(…) names a home bash finds only by running it: left as it is, never expanded
        return word
    return os.path.expanduser(word) if word.startswith("~") else word


@dataclasses.dataclass
class Reading:
    """What reading one command carries from simple command to simple command: its here-documents' bodies, the
    variables the line set (scope) and the ones it exported."""

    bodies: list[str]
    scope: dict = dataclasses.field(default_factory=dict)
    exported: dict = dataclasses.field(default_factory=dict)


def _redirected(op: str, target: str, targets: list[str], more: dict) -> None:
    """Where one redirection reads from (stdin) or writes to (targets); a >& to a file descriptor or - writes nothing."""
    if op == "<":
        more["stdin"] = target
    elif op in WRITE_REDIRECTS and not (op == ">&" and (target.isdigit() or target == "-")):
        targets.append(target)


def _gathered(part: list[tuple[str, str]], cwd: Path, reading: Reading) -> tuple[list[str], list[str], dict] | None:
    """A simple command's words (expanded), the files its redirections write, and what it reads (stdin, a
    here-document's body); None when a redirection goes to nothing."""
    words, targets, more = [], [], {}
    i = 0
    while i < len(part):
        kind, value = part[i]
        if kind == "redir":
            if i + 1 == len(part) or part[i + 1][0] != "w":
                return None
            _redirected(value, _expand(part[i + 1][1], reading.scope, cwd), targets, more)
            i += 2
            continue
        heredoc = re.fullmatch(f"{MARK}H(\\d+){MARK}", value)
        if heredoc:
            more["body"] = reading.bodies[int(heredoc.group(1))]
        else:
            words.append(_expand(value, reading.scope, cwd))
        i += 1
    return words, targets, more


def _assignments(words: list[str]) -> dict[str, str]:
    """The VAR=value in front of a command, taken off its words."""
    env = {}
    while words and ASSIGN.match(words[0]):
        key, value = ASSIGN.match(words.pop(0)).groups()
        env[key] = value
    return env


def _simple(part: list[tuple[str, str]], cwd: Path, reading: Reading, piped: bool):
    """One simple command from its tokens: a Command, [] for none (a plain VAR=value), None when unsure."""
    gathered = _gathered(part, cwd, reading)
    if gathered is None:
        return None
    words, targets, more = gathered
    env = _assignments(words)
    if not words and not targets:
        reading.scope.update(env)
        return []
    return make(words, cwd, {**reading.exported, **env}, targets=targets, piped=piped, **more)


def _parts(tokens: list[tuple[str, str]]):
    part: list[tuple[str, str]] = []
    for kind, value in tokens:
        if kind == "op":
            yield part, value in ("|", "|&")
            part = []
        else:
            part.append((kind, value))
    yield part, False


def _line(tokens: list[tuple[str, str]], cwd: Path, reading: Reading) -> tuple[list[Command] | None, Path]:
    """The simple commands of one line (each followed by what its -c or eval runs), and the folder it ends in."""
    out: list[Command] = []
    for part, piped in _parts(tokens):
        cmd = _simple(part, cwd, reading, piped)
        if cmd is None:
            return None, cwd
        if not cmd:
            continue
        cwd, more = _follow(cmd, cwd, reading)
        if more is None:
            return None, cwd
        out += [cmd, *more]
    return out, cwd


def _read(text: str, cwd: Path, reading: Reading) -> list[Command] | None:
    """A line's simple commands, then its substitutions', read in the folder the line ends in."""
    found = _substitutions(text)
    tokens = _tokens(found[0]) if found else None
    if tokens is None:
        return None
    out, cwd = _line(tokens, cwd, reading)
    if out is None:
        return None
    for sub in found[1]:
        more = _read(sub, cwd, reading)
        if more is None:
            return None
        out += more
    return out


def _follow(cmd: Command, cwd: Path, reading: Reading) -> tuple[Path, list[Command] | None]:
    """What a command changes for the ones after it (export, cd), and what a shell's -c or eval runs."""
    if cmd.name == "export":
        for key, value in (ASSIGN.match(a).groups() for a in cmd.args if ASSIGN.match(a)):
            reading.scope[key] = reading.exported[key] = value
    if cmd.name in ("cd", "pushd") and cmd.args and known(cmd.args[-1]):
        cwd = Path(resolve(cmd.args[-1], cwd))
    inner = _inner(cmd)
    return cwd, ([] if inner is None else commands(inner, cwd))


def _inner(cmd: Command) -> str | None:
    """The command line a shell's -c or eval runs."""
    if cmd.name == "eval":
        return " ".join(cmd.args)
    if cmd.name in SHELLS and "-c" in cmd.args[:-1]:
        return cmd.args[cmd.args.index("-c") + 1]
    return None


def known(word: str) -> bool:
    return "$" not in word and MARK not in word


def resolve(target: str, cwd: Path) -> str:
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))
