"""What the guards know about a checkout: git's own answers, and who is editing which file.

The ledger is one small JSON file inside the checkout's git directory, so it is never committed
and each worktree has its own. A writer is a session or a subagent. A writer that has been silent
for `CREW_GUARDS_IDLE_MINUTES` (30 by default) no longer holds anything.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass

LEDGER = "crew-guards.json"
SAVED = "refs/crew-guards/"
NO_COMMIT = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # git's empty tree: a repository with no commit yet
AUTHOR = {"GIT_AUTHOR_NAME": "crew-guards", "GIT_AUTHOR_EMAIL": "crew-guards@localhost",
          "GIT_COMMITTER_NAME": "crew-guards", "GIT_COMMITTER_EMAIL": "crew-guards@localhost"}
JUST_CLAIMED_S = 10  # an edit that has been allowed but may not have reached the disk yet


def git(cwd: str, *args: str, env: dict[str, str] | None = None) -> str | None:
    """The output of a git command, or None when git refuses."""
    done = subprocess.run(["git", "--no-optional-locks", *args], cwd=cwd, capture_output=True, text=True,
                          errors="surrogateescape", timeout=8, env={**os.environ, **(env or {})})
    return done.stdout if done.returncode == 0 else None


def answer(cwd: str, *args: str, env: dict[str, str] | None = None) -> str:
    """The output of a git command that must answer: a refusal is not «nothing found»."""
    out = git(cwd, *args, env=env)
    if out is None:
        raise GitRefused(f"git {args[0]} gave no answer")
    return out


class GitRefused(OSError):
    pass


@dataclass(frozen=True)
class Writer:
    id: str
    session: str
    name: str

    @classmethod
    def of(cls, event: dict) -> Writer:
        session = event.get("session_id") or "unknown"
        return cls(event.get("agent_id") or session, session, event.get("agent_type") or "main session")


@dataclass(frozen=True)
class Repo:
    top: str
    git_dir: str
    common_dir: str

    @classmethod
    def at(cls, cwd: str | None) -> Repo | None:
        """The checkout that holds `cwd`; None outside one."""
        while cwd and not os.path.isdir(cwd):  # a new file's directory may not exist yet
            cwd = os.path.dirname(cwd)
        out = git(cwd, "rev-parse", "--show-toplevel", "--absolute-git-dir", "--git-common-dir") if cwd else None
        if not out:
            return None
        top, git_dir, common = out.splitlines()
        return cls(top, git_dir, os.path.realpath(os.path.join(cwd or "", common)))

    def name(self, path: str) -> str:
        return os.path.relpath(os.path.realpath(path), os.path.realpath(self.top))

    def dirty(self, *pathspecs: str, cwd: str | None = None, untracked: bool = True) -> list[str]:
        """Files with uncommitted changes, named from the top of the checkout."""
        out = answer(cwd or self.top, "status", "--porcelain", "-z", "--no-renames",
                  "--untracked-files=" + ("all" if untracked else "no"), "--", *pathspecs)
        return [entry[3:] for entry in out.split("\0") if entry]

    def save(self, also: list[str]) -> str:
        """Keep a copy of all uncommitted work, staged and not, new files included; its short name.

        The copy is an ordinary commit under `refs/crew-guards/`. The files, the index and the
        branches are not touched. What `.gitignore` names is not copied, except for the files in `also`.
        """
        with tempfile.TemporaryDirectory() as place:
            index = os.path.join(place, "index")
            if os.path.exists(os.path.join(self.git_dir, "index")):
                shutil.copy2(os.path.join(self.git_dir, "index"), index)
            own = {"GIT_INDEX_FILE": index, **AUTHOR}
            head = (git(self.top, "rev-parse", "--verify", "--quiet", "HEAD") or "").strip()
            parents = ["-p", head] if head else []
            staged = self._commit(own, parents, "crew-guards: what was staged")
            answer(self.top, "add", "--all", ".", env=own)
            if also:
                answer(self.top, "add", "--force", "--", *[":(top,literal)" + name for name in also], env=own)
            saved = self._commit(own, [*parents, "-p", staged], "crew-guards: work saved before it was erased")
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{saved[:8]}"
        answer(self.top, "update-ref", SAVED + name, saved)
        return name

    def drop_old_copies(self) -> None:
        """Remove the copies older than `CREW_GUARDS_KEEP_DAYS` (14 by default; 0 keeps them all)."""
        days = float(os.environ.get("CREW_GUARDS_KEEP_DAYS") or 14)
        if days <= 0:
            return
        listed = answer(self.top, "for-each-ref", "--format=%(committerdate:unix) %(refname)", SAVED)
        for made, ref in (line.split(" ", 1) for line in listed.splitlines()):
            if time.time() - int(made) > days * 86400:
                answer(self.top, "update-ref", "-d", ref)

    def _commit(self, env: dict[str, str], parents: list[str], message: str) -> str:
        tree = answer(self.top, "write-tree", env=env).strip()
        return answer(self.top, "commit-tree", tree, *parents, "-m", message, env=env).strip()

    def branch(self) -> str:
        return (git(self.top, "branch", "--show-current") or "").strip()

    def other_worktrees(self) -> list[tuple[str, str]]:
        """(path, branch) of every other worktree; the branch is empty on a detached HEAD."""
        found = []
        for block in (git(self.top, "worktree", "list", "--porcelain") or "").split("\n\n"):
            path = re.search(r"^worktree (.+)$", block, re.M)
            if path and os.path.isdir(path[1]) and os.path.realpath(path[1]) != os.path.realpath(self.top):
                branch = re.search(r"^branch refs/heads/(.+)$", block, re.M)
                found.append((path[1], branch[1] if branch else ""))
        return found


class Ledger:
    """Who edits what. Open it with `Ledger.open`, which holds a lock until the block ends."""

    def __init__(self, data: dict, now: float) -> None:
        self.data = data
        self.now = now
        self.writers: dict[str, dict] = data.setdefault("writers", {})
        self.files: dict[str, dict] = data.setdefault("files", {})
        self.runs: dict[str, dict] = data.setdefault("runs", {})
        idle = float(os.environ.get("CREW_GUARDS_IDLE_MINUTES") or 30) * 60
        for gone in [w for w, info in self.writers.items() if now - info["seen"] > idle]:
            self.release(gone)

    @classmethod
    @contextlib.contextmanager
    def open(cls, git_dir: str) -> Iterator[Ledger]:
        with open(os.path.join(git_dir, LEDGER), "a+", encoding="utf-8") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            file.seek(0)
            before = file.read()
            try:
                data = json.loads(before or "{}")
            except ValueError:  # cut short by a crash: start again, the next edits refill it
                data = {}
            ledger = cls(data, time.time())
            yield ledger
            after = json.dumps(ledger.data)
            if after != before:
                file.seek(0)
                file.truncate()
                file.write(after)

    def touch(self, writer: Writer) -> None:
        if writer.id in self.writers:
            self.writers[writer.id]["seen"] = self.now

    def claim(self, path: str, writer: Writer) -> None:
        self.writers[writer.id] = {"seen": self.now, "session": writer.session, "name": writer.name}
        self.files[path] = {"by": writer.id, "at": self.now}

    def release(self, writer_id: str) -> None:
        self.writers.pop(writer_id, None)
        for path in [p for p, held in self.files.items() if held["by"] == writer_id]:
            del self.files[path]

    def release_session(self, session: str) -> None:
        for writer_id in [w for w, info in self.writers.items() if info["session"] == session]:
            self.release(writer_id)

    def holder(self, path: str, writer: Writer) -> dict | None:
        """The other live writer that edited `path` last: its record, or None."""
        held = self.files.get(path)
        if held is None or held["by"] == writer.id or held["by"] not in self.writers:
            return None
        return {**self.writers[held["by"]], **held}
