"""Reads a Bash command line the way the guards need it: which programs run, where, on what.

A regex over the raw text is the obvious approach and the wrong one. It takes `echo "git add -A"`
for a commit and misses `git add -A;git push`. This is a small scanner instead. It knows quotes,
comments, separators, subshells, redirections and here-documents, and it follows `cd`.
It does not run anything and does not expand variables: a word it cannot know keeps its `$`.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time"}
WRAPPERS = {"command", "builtin", "exec", "nohup", "sudo", "env", "nice", "stdbuf", "timeout", "xargs"}
SHELLS = {"bash", "sh", "zsh", "dash"}
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
MARKER = re.compile(r"crew-guards:\s*ok\b")
STDIN = "$(stdin)"  # what xargs appends: unknown, like any other expansion


@dataclass
class Command:
    """One simple command. `cwd` is None once a `cd` went somewhere this reader cannot know."""

    words: list[str]
    writes: list[str] = field(default_factory=list)  # targets of `>` and `>>`
    env: dict[str, str] = field(default_factory=dict)
    nested: list[str] = field(default_factory=list)  # the text of each `$(…)`
    cwd: str | None = None

    @property
    def program(self) -> str:
        return os.path.basename(self.words[0]) if self.words else ""


def is_dynamic(word: str) -> bool:
    return "$" in word or "`" in word


def is_marked(text: str) -> bool:
    """Does the command carry the comment `# crew-guards: ok`? Quoted text is not a comment."""
    return any(MARKER.search(comment) for comment in _Scanner(text).run().comments)


def commands(text: str, cwd: str | None, env: dict[str, str] | None = None) -> list[Command]:
    """Every simple command of `text`, in order, with the directory it runs in."""
    found: list[Command] = []
    env = dict(env or {})
    outer: list[tuple[str | None, dict[str, str]]] = []
    for item in _Scanner(text).run().items:
        if item == "(":
            outer.append((cwd, dict(env)))
        elif item == ")":
            if outer:
                cwd, env = outer.pop()
        elif isinstance(item, Command):
            for nested in item.nested:  # command substitutions run first
                found += commands(nested, cwd, env)
            _unwrap(item)
            item.cwd = cwd
            if not item.words:
                env.update(item.env)
                continue
            item.env = {**env, **item.env}
            if item.program in ("cd", "pushd"):
                cwd = _changed(cwd, item.words[1:])
            elif item.program == "export":
                env.update(w.split("=", 1) for w in item.words[1:] if ASSIGNMENT.match(w))
            inner = _carried(item)
            if inner is not None:
                found += commands(inner, cwd, item.env)
            else:
                found.append(item)
    return found


def _changed(cwd: str | None, args: list[str]) -> str | None:
    paths = [a for a in args if not a.startswith("-") or a == "-"]
    target = paths[0].replace("${HOME}", "~").replace("$HOME", "~") if paths else "~"
    target = os.path.expanduser(target)
    if target == "-" or is_dynamic(target) or (cwd is None and not os.path.isabs(target)):
        return None
    return os.path.normpath(os.path.join(cwd or "/", target))


def _unwrap(command: Command) -> None:
    """Drop what stands before the program: `if`, `VAR=x`, `sudo`, `timeout 60`, `xargs`…"""
    words = command.words
    while words:
        head = os.path.basename(words[0])
        if words[0] in KEYWORDS:
            words.pop(0)
        elif ASSIGNMENT.match(words[0]):
            name, value = words.pop(0).split("=", 1)
            command.env[name] = value
        elif head in WRAPPERS and len(words) > 1:
            words.pop(0)
            while words and words[0].startswith("-"):
                takes_value = head in ("xargs", "sudo", "nice", "timeout") and re.fullmatch(r"-[ILnPsEdugk]", words[0])
                words.pop(0)
                if takes_value and words:
                    words.pop(0)
            if head == "timeout" and words:
                words.pop(0)
            if head == "xargs":
                words.append(STDIN)
        else:
            return


def _carried(command: Command) -> str | None:
    """The command line inside `bash -c '…'` or `eval …`."""
    if command.program == "eval":
        return " ".join(command.words[1:])
    if command.program in SHELLS:
        for at, word in enumerate(command.words[1:], 1):
            if re.fullmatch(r"-[a-z]*c", word) and at + 1 < len(command.words):
                return command.words[at + 1]
            if not word.startswith("-"):
                break
    return None


class _Scanner:
    """One pass over the text; `items` holds commands and the parentheses around subshells."""

    def __init__(self, text: str) -> None:
        self.text = text.replace("\\\n", "")
        self.at = 0
        self.items: list[Command | str] = []
        self.comments: list[str] = []
        self.words: list[str] = []
        self.writes: list[str] = []
        self.nested: list[str] = []
        self.word: str | None = None
        self.redirect: str | None = None
        self.heredocs: list[tuple[str, bool]] = []

    def run(self) -> _Scanner:
        text = self.text
        while self.at < len(text):
            char = text[self.at]
            if char in " \t":
                self._end_word()
            elif char == "\n":
                self._end_command()
                self._skip_heredocs()
                continue
            elif char == "#" and self.word is None:
                end = text.find("\n", self.at)
                end = len(text) if end < 0 else end
                self.comments.append(text[self.at:end])
                self.at = end
                continue
            elif char in "();":
                self._end_command()
                if char != ";":
                    self.items.append(char)
            elif char in "<>":
                self._redirection()
                continue
            elif char == "&" and text[self.at + 1:self.at + 2] == ">":  # `&> file`
                self._end_word()
            elif char in "&|":
                self._end_command()
            else:
                self._word_part(char)
                continue
            self.at += 1
        self._end_command()
        return self

    def _add(self, part: str) -> None:
        self.word = (self.word or "") + part

    def _word_part(self, char: str) -> None:
        text = self.text
        if char == "'":
            end = text.find("'", self.at + 1)
            end = len(text) if end < 0 else end
            self._add(text[self.at + 1:end])
            self.at = end + 1
        elif char == '"':
            self.at += 1
            self._add("")
            while self.at < len(text) and text[self.at] != '"':
                if text[self.at] == "\\" and text[self.at + 1:self.at + 2] in ('"', "\\", "$", "`"):
                    self._add(text[self.at + 1])
                    self.at += 2
                else:
                    self._plain_or_expansion()
            self.at += 1
        elif char == "\\":
            self._add(text[self.at + 1:self.at + 2])
            self.at += 2
        else:
            self._plain_or_expansion()

    def _plain_or_expansion(self) -> None:
        text = self.text
        if text.startswith("$(", self.at):
            end = _closing(text, self.at + 2)
            self._add("$(…)")
            if not text.startswith("$((", self.at):
                self.nested.append(text[self.at + 2:end])
            self.at = end + 1
        elif text[self.at] == "`":
            end = text.find("`", self.at + 1)
            end = len(text) if end < 0 else end
            self._add("$(…)")
            self.nested.append(text[self.at + 1:end])
            self.at = end + 1
        else:
            self._add(text[self.at])
            self.at += 1

    def _redirection(self) -> None:
        text = self.text
        if self.word is not None and self.word.isdigit():  # the `2` of `2>file`
            self.word = None
        self._end_word()
        operator = re.compile(r"<<<|<<-?|<>|>>|>\||[<>]&|[<>]").match(text, self.at)
        assert operator is not None
        self.redirect = operator.group()
        self.at = operator.end()

    def _end_word(self) -> None:
        if self.word is None:
            return
        word, self.word = self.word, None
        if self.redirect is None:
            self.words.append(word)
            return
        kind, self.redirect = self.redirect, None
        if kind.startswith(">") and kind != ">&":
            self.writes.append(word)
        elif kind in ("<<", "<<-"):
            self.heredocs.append((word, kind == "<<-"))

    def _end_command(self) -> None:
        self._end_word()
        self.redirect = None
        if self.words or self.writes or self.nested:
            self.items.append(Command(self.words, self.writes, nested=self.nested))
        self.words, self.writes, self.nested = [], [], []

    def _skip_heredocs(self) -> None:
        """Step over the line break and every here-document body that starts after it."""
        self.at += 1
        for end_word, strip_tabs in self.heredocs:
            while self.at < len(self.text):
                end = self.text.find("\n", self.at)
                end = len(self.text) if end < 0 else end
                line = self.text[self.at:end]
                self.at = end + 1
                if (line.lstrip("\t") if strip_tabs else line) == end_word:
                    break
        self.heredocs = []


def _closing(text: str, at: int) -> int:
    """Where the `)` of a `$(` stands, quotes skipped."""
    depth, quote = 1, ""
    while at < len(text):
        char = text[at]
        if char == "\\" and quote != "'":
            at += 1
        elif quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in "()":
            depth += 1 if char == "(" else -1
            if depth == 0:
                return at
        at += 1
    return len(text)
