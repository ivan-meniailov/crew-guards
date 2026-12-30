#!/usr/bin/env python3
"""The hook. Reads one Claude Code event on stdin and answers with an exit code.

    0  go ahead
    2  refused; the reason on stderr goes to the agent
    1  the guard itself failed: the command goes ahead, the user sees why it was not judged

    main.py release <file>…   free a file whose writer is gone
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crew_guards import guards, testdb  # noqa: E402
from crew_guards.repo import Ledger, Repo, Writer  # noqa: E402
from crew_guards.shell import commands, is_marked  # noqa: E402

GUARDS = ("restore", "sweep", "stash", "one-writer", "test-database")


def refusal(event: dict) -> str | None:
    """Why this event must not go ahead, or None."""
    off = {name.strip() for name in os.environ.get("CREW_GUARDS_OFF", "").split(",")}
    on = [name for name in GUARDS if name not in off]
    me, cwd = Writer.of(event), event.get("cwd") or os.getcwd()
    kind, given = event.get("hook_event_name"), event.get("tool_input") or {}

    if kind in ("SubagentStop", "SessionEnd"):
        repo = Repo.at(cwd)
        if repo:
            with Ledger.open(repo.git_dir) as ledger:
                ledger.release(me.id) if kind == "SubagentStop" else ledger.release_session(me.session)
        return None

    if event.get("tool_name") != "Bash":
        path = os.path.join(cwd, given.get("file_path") or given.get("notebook_path") or "")
        repo = Repo.at(os.path.dirname(os.path.realpath(path)))
        if repo is None or "one-writer" not in on:
            return None
        with Ledger.open(repo.git_dir) as ledger:
            return guards.one_writer(path, repo, ledger, me)

    return _bash(given.get("command") or "", cwd, me, on)


def _bash(text: str, cwd: str, me: Writer, on: list[str]) -> str | None:
    session_repo = Repo.at(cwd)
    if session_repo:
        with Ledger.open(session_repo.git_dir) as ledger:
            ledger.touch(me)
    if is_marked(text):
        return None
    saved = False  # an earlier `git commit` in the same line has already kept the work
    for command in commands(text, cwd):
        call = guards.git_call(command)
        repo = Repo.at(call[0] if call else command.cwd)
        if repo is None:
            continue
        why = None
        if call:
            if "restore" in on and not saved:
                why = guards.restore(command)
            if why is None and "stash" in on:
                why = guards.stash(command, repo)
            if why is None and "sweep" in on:
                with Ledger.open(repo.git_dir) as ledger:
                    why = guards.sweep(command, repo, ledger, me)
            saved = saved or call[1] == "commit" or (call[1] == "stash" and guards.stash_push(call[2]) is not None)
        elif "test-database" in on:
            with Ledger.open(repo.common_dir) as ledger:
                why = testdb.test_database(command, repo, ledger, me)
        if why:
            return why
    return None


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ["release"]:
            for path in argv[1:]:
                repo = Repo.at(os.path.dirname(os.path.realpath(path)))
                if repo:
                    with Ledger.open(repo.git_dir) as ledger:
                        ledger.files.pop(repo.name(path), None)
            return 0
        why = refusal(json.load(sys.stdin))
    except Exception as error:  # a broken guard must not stop the work
        print(f"crew-guards: not judged ({type(error).__name__}: {error})", file=sys.stderr)
        return 1
    if why:
        print(f"crew-guards: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
