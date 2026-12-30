"""Guards about several agents: one writer, sweep, stash."""

import json
import time

import pytest

from tests.conftest import Checkout


def writes(repo, name, agent=None, text="changed\n"):
    """An agent's edit: the hook allows it, then the file changes."""
    assert repo.edit(name, agent) is None
    repo.write(name, text)


def grow_old(repo, minutes):
    ledger = repo.path / ".git" / "crew-guards.json"
    data = json.loads(ledger.read_text())
    for record in data["writers"].values():
        record["seen"] -= minutes * 60
    for record in data["files"].values():
        record["at"] -= minutes * 60
    ledger.write_text(json.dumps(data))


# ── one writer ──


def test_a_second_agent_is_kept_out_of_a_file_in_work(repo):
    writes(repo, "app.py", "backend")
    refusal = repo.edit("app.py", "frontend")
    assert refusal and "backend" in refusal
    assert repo.edit("app.py", "backend") is None
    assert repo.edit("src/api.py", "frontend") is None


def test_two_agents_at_the_same_moment(repo):
    assert repo.edit("app.py", "backend") is None  # allowed, not on disk yet
    assert repo.edit("app.py", "frontend")


def test_the_file_is_free_after_a_commit(repo):
    writes(repo, "app.py", "backend")
    grow_old(repo, 1)
    repo.git("commit", "-qam", "done")
    assert repo.edit("app.py", "frontend") is None


def test_the_file_is_free_when_the_agent_ends(repo):
    writes(repo, "app.py", "backend")
    repo.ends("backend")
    assert repo.edit("app.py", "frontend") is None


def test_the_file_is_free_when_the_session_ends(repo):
    writes(repo, "app.py")
    assert repo.hook({"hook_event_name": "SessionEnd"}).returncode == 0
    assert repo.edit("app.py", "frontend") is None


def test_the_file_is_free_when_the_agent_has_been_silent(repo):
    writes(repo, "app.py", "backend")
    grow_old(repo, 29)
    assert repo.edit("app.py", "frontend")
    grow_old(repo, 2)
    assert repo.edit("app.py", "frontend") is None


def test_any_command_shows_the_agent_is_alive(repo):
    writes(repo, "app.py", "backend")
    grow_old(repo, 29)
    repo.bash("ls", "backend")
    grow_old(repo, 2)
    assert repo.edit("app.py", "frontend")


def test_a_session_hands_its_file_to_its_own_subagent(repo):
    writes(repo, "app.py")
    assert repo.edit("app.py", "backend") is None
    assert repo.edit("app.py")  # and waits until the subagent ends
    repo.ends("backend")
    assert repo.edit("app.py") is None


def test_the_command_in_the_refusal_frees_the_file(repo):
    import subprocess
    writes(repo, "app.py", "backend")
    command = repo.edit("app.py", "frontend").strip().splitlines()[-1]
    subprocess.run(command, shell=True, check=True)
    assert repo.edit("app.py", "frontend") is None


def test_a_new_file_in_a_new_directory(repo):
    writes(repo, "docs/new/page.md", "backend")
    assert repo.edit("docs/new/page.md", "frontend")


# ── sweep ──


@pytest.mark.parametrize("command", [
    "git add -A", "git add .", "git add --all; git commit -m wip", "git add -u", "git add src",
    "git add 'src/*'", "git add $files",
    "cd src && git add .", "git commit -am wip", "git commit -a -m wip", "git stash", "git stash -m wip",
])
def test_another_agents_work_is_not_swept_up(repo, command):
    writes(repo, "src/api.py", "backend")
    writes(repo, "app.py", "frontend")
    refusal = repo.bash(command, "frontend")
    assert refusal and "src/api.py" in refusal and "backend" in refusal
    assert "-- app.py`" in refusal or "-- ../app.py`" in refusal


@pytest.mark.parametrize("command", [
    "git add app.py && git commit -m mine", "git add -n .", "git add -p", "git commit -m 'git add -A'",
    "git add src/api.py", "git stash push -- app.py", "git status",
])
def test_naming_files_passes(repo, command):
    writes(repo, "src/api.py", "backend")
    writes(repo, "app.py", "frontend")
    assert repo.bash(command, "frontend") is None


def test_one_agent_alone_adds_everything(repo):
    writes(repo, "app.py")
    repo.write("made_by_a_script.txt", "x")
    assert repo.bash("git add -A && git commit -m all") is None


def test_the_lead_commits_everything_once_the_agents_are_done(repo):
    writes(repo, "app.py", "backend")
    assert repo.bash("git add -A")
    repo.ends("backend")
    assert repo.bash("git add -A") is None


def test_what_another_agent_staged_is_not_committed_with_mine(repo):
    writes(repo, "src/api.py", "backend")
    repo.git("add", "src/api.py")
    writes(repo, "app.py", "frontend")
    assert "src/api.py" in repo.bash("git add app.py && git commit -m mine", "frontend")
    assert repo.bash("git commit -m mine -- app.py", "frontend") is None


# ── stash ──


@pytest.fixture
def other(repo, tmp_path):
    """A second worktree on the branch `feature`, with its work in the shared stash."""
    repo.git("worktree", "add", "-q", str(tmp_path / "other"), "-b", "feature")
    other = Checkout(tmp_path / "other")
    other.write("app.py", "feature\n")
    other.git("stash")
    return other


@pytest.mark.parametrize("action", ["pop", "apply", "drop", "clear", "pop stash@{0}", "drop 0"])
def test_a_stash_from_another_worktree_is_left_alone(repo, other, action):
    assert "feature" in repo.bash("git stash " + action)


def test_your_own_stash_passes(repo, other):
    repo.write("app.py", "main\n")
    assert repo.bash("git stash") is None
    repo.git("stash")
    assert repo.bash("git stash pop") is None
    assert repo.bash("git stash pop stash@{1}")
    assert other.bash("git stash pop stash@{1}") is None
    assert repo.bash("git stash list") is None


def test_one_worktree_moves_a_stash_between_branches(repo):
    repo.write("app.py", "main\n")
    repo.git("stash")
    repo.git("checkout", "-qb", "feature")
    assert repo.bash("git stash pop") is None


# ── the hook itself ──


def test_outside_a_repository_nothing_is_judged(tmp_path):
    place = Checkout(tmp_path)
    assert place.bash("git reset --hard; git add -A") is None
    assert place.edit("a.txt") is None


def test_a_broken_guard_lets_the_command_through_and_says_so(repo):
    done = repo.hook({"tool_name": "Bash", "tool_input": "not an object"})
    assert done.returncode == 1 and "not judged" in done.stderr


def test_a_damaged_ledger_is_started_again(repo):
    (repo.path / ".git" / "crew-guards.json").write_text('{"writers": {"x"')
    writes(repo, "app.py", "backend")
    assert repo.edit("app.py", "frontend")


def test_the_ledger_is_not_in_the_work_tree(repo):
    writes(repo, "app.py", "backend")
    assert repo.git("status", "--porcelain").split() == ["M", "app.py"]


def test_a_command_is_judged_quickly(repo):
    started = time.monotonic()
    repo.bash("git status")
    assert time.monotonic() - started < 2
