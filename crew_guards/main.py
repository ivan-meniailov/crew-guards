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
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crew_guards import guards, testdb  # noqa: E402
from crew_guards.repo import SAVED, Ledger, Repo, Writer  # noqa: E402
from crew_guards.shell import commands, is_marked  # noqa: E402

GUARDS = ("restore", "sweep", "stash", "one-writer", "test-database")


class NotKept(Exception):
    """A copy was needed and could not be made."""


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
            if kind == "SessionEnd":
                repo.drop_old_copies()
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
        if "restore" in on:
            _keep(text, cwd)
        return None
    added: dict[str, list[str]] = {}
    for command in commands(text, cwd):
        call = guards.git_call(command)
        repo = Repo.at(call[0] if call else command.cwd)
        if repo is None:
            continue
        why = None
        if call:
            if "restore" in on:
                why = guards.restore(command, added.get(repo.top))
                added.setdefault(repo.top, []).extend(guards.newly_added(command))
            if why is None and "stash" in on:
                why = guards.stash(command, repo)
            if why is None and "sweep" in on:
                with Ledger.open(repo.git_dir) as ledger:
                    why = guards.sweep(command, repo, ledger, me)
        elif "test-database" in on:
            with Ledger.open(repo.common_dir) as ledger:
                why = testdb.test_database(command, repo, ledger, me)
        if why:
            return why
    return None


def _keep(text: str, cwd: str) -> None:
    """The agent insists on a command that erases work: save a copy, say where, let it go on."""
    kept: dict[str, str] = {}
    trouble: list[str] = []
    added: dict[str, list[str]] = {}
    for command in commands(text, cwd):
        call = guards.git_call(command)
        here = Repo.at(call[0]) if call else None
        if here is None:
            continue
        found = guards.erased(command, added.get(here.top))
        added.setdefault(here.top, []).extend(guards.newly_added(command))
        repo = Repo.at(found[0]) if found else None
        if repo and repo.top not in kept:
            try:
                kept[repo.top] = repo.save(added.get(repo.top, []))
            except (OSError, subprocess.SubprocessError) as error:
                raise NotKept(error) from error
            try:
                repo.drop_old_copies()
            except Exception as error:  # tidying up must not stop the command, and must not fail in silence
                trouble.append(f"crew-guards: old copies in {repo.top} were not removed ({error})")
    if kept:
        said = "\n".join(f"crew-guards: the work in {top} was saved before this command. To get a file back: "
                         f"git checkout {SAVED}{name} -- <file>" for top, name in kept.items())
        said = "\n".join([said, *trouble])
        print(json.dumps({"systemMessage": said, "hookSpecificOutput": {
            "hookEventName": "PreToolUse", "additionalContext": said}}))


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
    except NotKept as error:  # the one thing worse than a stop: a promised copy that is not there
        print(f"crew-guards: refused, the work could not be saved first ({error})", file=sys.stderr)
        return 2
    except Exception as error:  # a broken guard must not stop the work
        print(f"crew-guards: not judged ({type(error).__name__}: {error})", file=sys.stderr)
        return 1
    if why:
        print(f"crew-guards: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
