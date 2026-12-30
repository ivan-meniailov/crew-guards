"""Guard 5, test database: two test runs that use one database at the same time.

Tests clean the tables between cases, so two runs wipe each other's rows. The failures differ from
run to run and look like bugs in the code. Whether a run is live is asked of the process table.

Out of the box a run counts when it is pytest and its database is named by `TEST_DATABASE_URL` or
`DATABASE_URL`. `.crew-guards.json` at the top of the repository widens that:

    {"tests": [{"command": "pytest .*integration", "database_env": "TEST_DATABASE_URL"}]}

A run that matches such a rule and names no database uses the default one of its repository.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit

from crew_guards.repo import Ledger, Repo, Writer
from crew_guards.shell import SHELLS, Command

DEFAULT_ENV = ("TEST_DATABASE_URL", "DATABASE_URL")
RUNNERS = {"uv", "poetry", "pdm", "hatch", "pipenv", "rye", "coverage"}
STARTING_S = 15  # a run that was allowed but may not be in the process table yet


def rules(repo: Repo) -> list[dict]:
    path = os.path.join(repo.top, ".crew-guards.json")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as file:
        return json.load(file).get("tests", [])


def is_pytest(words: list[str]) -> bool:
    at = next((i for i, w in enumerate(words) if os.path.basename(w) in ("pytest", "py.test")), None)
    if at is None:
        return False
    program = os.path.basename(words[0])
    return at == 0 or program.lower().startswith("python") or (program in RUNNERS and "run" in words[1:at])


def database(url: str) -> str:
    """Host, port and name: what makes two addresses one database. Never the password."""
    parts = urlsplit(url)
    host = parts.hostname or "localhost"
    host = "localhost" if host in ("127.0.0.1", "::1", "0.0.0.0") else host
    return f"{host}:{parts.port or 'default'}{parts.path}"


def used_by(words: list[str], env: dict[str, str], repo: Repo | None, configured: list[dict]) -> str | None:
    """The database this command would use, or None when it is no test run we can judge."""
    for rule in configured:
        if re.search(rule["command"], " ".join(words)):
            url = env.get(rule.get("database_env", DEFAULT_ENV[0]))
            return database(url) if url else f"the default test database of {repo.common_dir if repo else '?'}"
    url = next((env[name] for name in DEFAULT_ENV if env.get(name)), None)
    return database(url) if url and is_pytest(words) else None


def test_database(command: Command, repo: Repo, ledger: Ledger, me: Writer) -> str | None:
    configured = rules(repo)
    mine = used_by(command.words, {**os.environ, **command.env}, repo, configured)
    if mine is None:
        return None
    started = ledger.runs.get(mine)
    if started and started["by"] != me.id and ledger.now - started["at"] < STARTING_S:
        where = "was started by another agent a moment ago"
    else:
        pid = _live(mine, configured)
        if pid is None:
            ledger.runs = ledger.data["runs"] = {mine: {"by": me.id, "at": ledger.now}}
            return None
        where = f"is running as process {pid}"
    shown = mine if ":" in mine else "the default test database"
    return (f"Another test run on the same database ({shown}) {where}. Two runs wipe each other's rows, and the "
            f"failures look like bugs in the code.\nWait for it to end, or give this run a database of its own.")


def _live(wanted: str, configured: list[dict]) -> int | None:
    table = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True,
                           errors="replace", timeout=5).stdout
    for line in table.splitlines():
        pid, _, text = line.strip().partition(" ")
        words = text.split()
        if not words or os.path.basename(words[0]).lstrip("-") in SHELLS or int(pid) == os.getpid():
            continue
        if not is_pytest(words) and not any(re.search(rule["command"], text) for rule in configured):
            continue
        cwd = _cwd(pid) if configured else None
        if used_by(words, _environment(pid), Repo.at(cwd) if cwd else None, configured) == wanted:
            return int(pid)
    return None


def _environment(pid: str) -> dict[str, str]:
    """The variables a process was started with; only the owner's processes can be read."""
    if sys.platform == "darwin":
        parts = subprocess.run(["ps", "-Eww", "-o", "command=", "-p", pid], capture_output=True, text=True,
                               errors="replace", timeout=5).stdout.split()
    else:
        try:
            with open(f"/proc/{pid}/environ", encoding="utf-8", errors="replace") as file:
                parts = file.read().split("\0")
        except OSError:
            parts = []
    return dict(part.split("=", 1) for part in parts if "=" in part)


def _cwd(pid: str) -> str | None:
    if sys.platform != "darwin":
        try:
            return os.readlink(f"/proc/{pid}/cwd")
        except OSError:
            return None
    out = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"], capture_output=True, text=True,
                         timeout=5).stdout
    return next((line[1:] for line in out.splitlines() if line.startswith("n")), None)
