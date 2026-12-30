from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parent.parent / "crew_guards" / "main.py"


class Checkout:
    """A real git checkout, and the hook run on it the way Claude Code runs it."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True, text=True).stdout

    def write(self, name: str, text: str) -> None:
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def hook(self, event: dict, **env: str) -> subprocess.CompletedProcess:
        given = {"session_id": "lead", "cwd": str(self.path), "hook_event_name": "PreToolUse", **event}
        clean = {k: v for k, v in os.environ.items() if "DATABASE_URL" not in k and not k.startswith("CREW_GUARDS")}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(given), capture_output=True, text=True,
                              cwd=self.path, env={**clean, **env}, timeout=30)

    def bash(self, command: str, agent: str | None = None, **env: str) -> str | None:
        """The refusal of a Bash command, or None when it goes ahead."""
        return self._verdict({"tool_name": "Bash", "tool_input": {"command": command}}, agent, env)

    def edit(self, name: str, agent: str | None = None, **env: str) -> str | None:
        return self._verdict({"tool_name": "Edit", "tool_input": {"file_path": str(self.path / name)}}, agent, env)

    def ends(self, agent: str) -> None:
        assert self.hook({"hook_event_name": "SubagentStop", "agent_id": agent, "agent_type": agent}).returncode == 0

    def _verdict(self, event: dict, agent: str | None, env: dict[str, str]) -> str | None:
        if agent:
            event = {**event, "agent_id": agent, "agent_type": agent}
        done = self.hook(event, **env)
        assert done.returncode in (0, 2), done.stderr
        return done.stderr if done.returncode == 2 else None


@pytest.fixture(autouse=True)
def _own_git_config(tmp_path_factory, monkeypatch):
    """The machine's git settings stay out of the tests."""
    config = tmp_path_factory.mktemp("home") / "gitconfig"
    config.write_text("[user]\n\tname = Test\n\temail = test@example.com\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)


@pytest.fixture
def repo(tmp_path) -> Checkout:
    """`app.py` and `src/api.py` committed, nothing changed."""
    checkout = Checkout(tmp_path / "project")
    checkout.path.mkdir()
    checkout.git("init", "-q")
    checkout.write("app.py", "one\n")
    checkout.write("src/api.py", "one\n")
    checkout.git("add", ".")
    checkout.git("commit", "-qm", "start")
    return checkout
