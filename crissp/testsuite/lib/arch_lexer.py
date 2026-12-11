"""A small tokenizer for TypeScript, JavaScript and JSX (E11-F7-02): good enough for the architecture map's import and
export statements, JSX tags, route declarations and API call sites, without a TypeScript compiler (the engine stays on
the standard library).

    tokens(source, jsx=True) -> [Token(kind, value, line, attrs)]

Kinds: name (identifiers and keywords), string (its text without the quotes), template (the text between the
backticks, ${…} kept as written), number, regex, punct (one character, or => and ...), jsx (an opening tag: its name,
"" for a fragment, and attrs: a quoted value as text, a {…} value as the capitalised names in it, a bare attribute as
True) and jsxend (the end of an element; a self-closing tag gets one right away). Comments and JSX text are left out;
the tokens of a {…} in JSX are in the stream like any other.

Its limits, on purpose:
- "/" starts a regex and "<" a JSX tag when an expression may start there (after an operator, an opening bracket, a
  comma or a keyword like return); after a name, a closing bracket or a value it is an operator. Code that puts a
  regex right after a closing brace (`}\\n/re/.test(x)`) is read as a division.
- In a .ts file there is no JSX (tokens(..., jsx=False)): <T> is a generic or a type assertion there. In a .tsx file
  a generic arrow function is read as such only in the form TypeScript itself demands, <T,>() => or <T extends U>.
- No type information: what a name holds is not known, only how it is written.
- A string ends at the end of its line; an unclosed template, regex, comment or tag ends the input.
"""

from typing import NamedTuple

KEYWORDS = {"return", "case", "typeof", "void", "delete", "in", "of", "new", "await", "yield", "default", "else", "do"}
NOT_AFTER = {")", "]", "}"}  # after these an operator follows, never a regex or a tag
TAG = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_$.-:")
WORD = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_$")
SPACE = set(" \t\r\n")


class Token(NamedTuple):
    kind: str
    value: str
    line: int
    attrs: dict | None = None


class _Lexer:
    def __init__(self, source: str, jsx: bool) -> None:
        self.src, self.jsx, self.i, self.line, self.out = source, jsx, 0, 1, []
        self.first = {'"': self._string, "'": self._string, "`": self._template, "/": self._slash, "<": self._angle}

    def _peek(self, ahead: int = 0) -> str:
        at = self.i + ahead
        return self.src[at] if at < len(self.src) else ""

    def _emit(self, kind: str, value: str, attrs: dict | None = None) -> Token:
        self.out.append(Token(kind, value, self.line, attrs))
        return self.out[-1]

    def _advance(self, end: int) -> None:
        """Move to end, counting the lines passed."""
        self.line += self.src.count("\n", self.i, end)
        self.i = end

    def run(self) -> list[Token]:
        while self.i < len(self.src):
            self._step()
        return self.out

    def _step(self) -> None:
        c = self._peek()
        if c in SPACE:
            self._advance(self.i + 1)
        elif c in self.first:
            self.first[c]()
        elif c in WORD:
            self._word()
        else:
            self._punct()

    def _scan(self, start: int, chars: set) -> int:
        end = start
        while end < len(self.src) and self.src[end] in chars:
            end += 1
        return end

    def _word(self) -> None:
        end = self._scan(self.i, WORD | {"."} if self._peek().isdigit() else WORD)
        self._emit("number" if self._peek().isdigit() else "name", self.src[self.i : end])
        self.i = end

    def _punct(self) -> None:
        size = next((len(p) for p in ("...", "=>") if self.src.startswith(p, self.i)), 1)
        self._emit("punct", self.src[self.i : self.i + size])
        self.i += size

    def _string(self) -> None:
        quote, end = self._peek(), self.i + 1
        while end < len(self.src) and self.src[end] not in (quote, "\n"):
            end += 2 if self.src[end] == "\\" else 1
        self._emit("string", self.src[self.i + 1 : end])
        self._advance(min(end + (self.src[end : end + 1] == quote), len(self.src)))

    def _template(self) -> None:
        end, depth = self.i + 1, 0
        while end < len(self.src) and (self.src[end] != "`" or depth):
            if self.src[end] == "\\":
                end += 1
            elif self.src.startswith("${", end):
                depth += 1
            elif self.src[end] == "}" and depth:
                depth -= 1
            end += 1
        self._emit("template", self.src[self.i + 1 : end])
        self._advance(min(end + 1, len(self.src)))

    def _expression_start(self) -> bool:
        """Whether an expression may start here: then / is a regex and < a JSX tag."""
        prev = self.out[-1] if self.out else None
        if prev is None:
            return True
        if prev.kind == "punct":
            return prev.value not in NOT_AFTER
        return prev.kind == "name" and prev.value in KEYWORDS

    def _slash(self) -> None:
        after = self._peek(1)
        if after == "/":
            end = self.src.find("\n", self.i)
            self._advance(len(self.src) if end < 0 else end)
        elif after == "*":
            end = self.src.find("*/", self.i + 2)
            self._advance(len(self.src) if end < 0 else end + 2)
        elif self._expression_start():
            self._regex()
        else:
            self._punct()

    def _regex(self) -> None:
        end, in_class = self.i + 1, False
        while end < len(self.src) and self.src[end] != "\n":
            c = self.src[end]
            end += 2 if c == "\\" else 1
            if c == "/" and not in_class:
                break
            in_class = (in_class or c == "[") and c != "]"
        end = self._scan(min(end, len(self.src)), set("dgimsuvy"))
        self._emit("regex", self.src[self.i : end])
        self.i = end

    def _angle(self) -> None:
        after = self._peek(1)
        if self.jsx and self._expression_start() and (after in WORD or after == ">"):
            self._element()
        else:
            self._punct()

    # JSX

    def _element(self) -> None:
        """A JSX element from its <: the tag, its attributes, and its children up to the closing tag."""
        start = self.i
        end = self._scan(self.i + 1, TAG)
        name, rest = self.src[self.i + 1 : end], self.src[end:].lstrip()
        if name and rest.startswith((",", "extends ")):  # <T,>() => in a .tsx file: no tag
            self.i = start
            self._punct()
            return
        self.i = end
        tag = self._emit("jsx", name, {})
        closed = self._attributes(tag.attrs)
        if closed == "/>":
            self._emit("jsxend", name)
        elif closed == ">":
            self._children()

    def _skip_space(self) -> None:
        self._advance(self._scan(self.i, SPACE))

    def _tag_end(self) -> str | None:
        """The end of an opening tag when it is here (/>, >, or "" at the end of the input), else None."""
        self._skip_space()
        for end in ("/>", ">"):
            if self.src.startswith(end, self.i):
                self.i += len(end)
                return end
        return "" if self.i >= len(self.src) else None

    def _attributes(self, attrs: dict) -> str:
        while (end := self._tag_end()) is None:
            if self._peek() == "{":  # {...props}
                self._container()
                continue
            stop = self._scan(self.i, WORD | {"-", ":"})
            name, self.i = self.src[self.i : stop], max(stop, self.i + 1)
            self._skip_space()
            if self._peek() == "=":
                self._advance(self.i + 1)
                self._skip_space()
                attrs[name] = self._value()
            else:
                attrs[name] = True
        return end

    def _value(self):
        quote = self._peek()
        if quote and quote in "\"'":
            end = self.src.find(quote, self.i + 1)
            end = len(self.src) if end < 0 else end
            text = self.src[self.i + 1 : end]
            self._advance(min(end + 1, len(self.src)))
            return text
        start = len(self.out)
        self._container()
        named = [t.value for t in self.out[start:] if t.kind in ("jsx", "name") and t.value[:1].isupper()]
        return list(dict.fromkeys(named))

    def _container(self) -> None:
        """A {…} in JSX: its tokens, up to its closing brace."""
        self._punct()
        depth = 0
        while self.i < len(self.src) and depth >= 0:
            before = len(self.out)
            self._step()
            depth += self._brace(before)

    def _brace(self, before: int) -> int:
        """How the one step since `before` changed the depth of braces: +1 for {, -1 for }."""
        last = self.out[-1] if len(self.out) == before + 1 else None
        return {"{": 1, "}": -1}.get(last.value, 0) if last and last.kind == "punct" else 0

    def _children(self) -> None:
        while self.i < len(self.src):
            c = self._peek()
            if c == "{":
                self._container()
            elif c == "<" and self._peek(1) == "/":
                self._closing()
                return
            elif c == "<":
                self._element()
            else:
                self._advance(self.i + 1)

    def _closing(self) -> None:
        end = self.src.find(">", self.i)
        end = len(self.src) if end < 0 else end
        self._emit("jsxend", self.src[self.i + 2 : end].strip())
        self._advance(min(end + 1, len(self.src)))


def tokens(source: str, jsx: bool = True) -> list[Token]:
    """The tokens of a TypeScript or JavaScript source; jsx: whether <Tag> is JSX (.tsx, .jsx, .js), not a generic."""
    return _Lexer(source, jsx).run()
