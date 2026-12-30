"""The guard on the shared test database, with real processes in the process table."""

import contextlib
import json
import os
import subprocess
import sys

import pytest

from crew_guards.testdb import database, is_pytest

URL = "postgresql://me:secret@localhost:5432/app_test"


@contextlib.contextmanager
def running(repo, name="pytest", **env):
    """A live process that looks like a test run."""
    script = repo.path / ".git" / name
    script.write_text("import time\nprint('up', flush=True)\ntime.sleep(60)\n")
    process = subprocess.Popen([sys.executable, str(script), "tests/integration"], cwd=repo.path, text=True,
                               stdout=subprocess.PIPE, env={**os.environ, **env})
    assert process.stdout.readline() == "up\n"
    try:
        yield process
    finally:
        process.kill()
        process.wait()


def test_a_second_run_on_the_same_database_waits(repo):
    with running(repo, TEST_DATABASE_URL=URL) as process:
        refusal = repo.bash("uv run pytest -q", TEST_DATABASE_URL=URL.replace("localhost", "127.0.0.1"))
        assert refusal and str(process.pid) in refusal and "localhost:5432/app_test" in refusal
        assert "secret" not in refusal
        assert repo.bash(f"TEST_DATABASE_URL={URL}_2 pytest -q", TEST_DATABASE_URL=URL) is None
        assert repo.bash("pytest -q") is None  # names no database
    assert repo.bash("pytest -q", TEST_DATABASE_URL=URL) is None


def test_two_runs_started_at_the_same_moment(repo):
    assert repo.bash("pytest", "backend", TEST_DATABASE_URL=URL) is None
    assert repo.bash("pytest", "frontend", TEST_DATABASE_URL=URL)
    assert repo.bash("pytest", "backend", TEST_DATABASE_URL=URL) is None


def test_a_project_rule_covers_runs_that_name_no_database(repo):
    repo.write(".crew-guards.json", json.dumps({"tests": [{"command": "pytest .*integration"}]}))
    with running(repo):
        assert "default test database" in repo.bash("pytest tests/integration")
        assert repo.bash("pytest tests/unit") is None


@pytest.mark.parametrize("words, expected", [
    ("pytest -q", True), ("python -m pytest", True), ("python3.12 /venv/bin/pytest", True), ("uv run pytest", True),
    ("uv add pytest", False), ("grep -r pytest .", False), ("vim tests/pytest", False),
])
def test_what_counts_as_a_run(words, expected):
    assert is_pytest(words.split()) is expected


def test_one_database_under_two_addresses():
    assert database("postgres://a@127.0.0.1:5432/x") == database("postgresql+asyncpg://b:c@localhost:5432/x")
    assert database("postgres://a@localhost:5432/x") != database("postgres://a@localhost:5433/x")
