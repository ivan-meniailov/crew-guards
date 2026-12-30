import json
import os
import subprocess
import time

import pytest

ERASES_APP = [
    "git checkout -- app.py",
    "git checkout app.py",
    "git checkout .",
    "git checkout HEAD app.py",
    "git checkout HEAD -- .",
    "git checkout -f",
    "git checkout -f main",
    "git switch --discard-changes main",
    "git restore app.py",
    "git restore --source=HEAD app.py",
    "git restore -s HEAD app.py",
    "git restore --staged --worktree app.py",
    "git reset --hard",
    "git reset --hard HEAD~0",
    "git checkout-index -f app.py",
    "git checkout-index -af",
    "git rm -f app.py",
    "git show HEAD:app.py > app.py",
    "cd src && git checkout -- ../app.py",
    "cd src && git -C .. checkout -- app.py",
    "for f in app.py; do git checkout -- $f; done",
    "git diff --name-only | xargs git checkout --",
    "pytest -q; git checkout -- app.py",
]


@pytest.mark.parametrize("command", ERASES_APP)
def test_refused_while_there_is_work_to_lose(repo, command):
    repo.write("app.py", "one\ntwo\n")
    refusal = repo.bash(command)
    assert refusal and "app.py (+1 -0)" in refusal


@pytest.mark.parametrize("command", ERASES_APP)
def test_the_same_commands_pass_on_a_clean_tree(repo, command):
    assert repo.bash(command) is None


@pytest.mark.parametrize("command", [
    "git checkout -b feature",
    "git checkout main",
    "git checkout -",
    "git checkout $branch",
    "git checkout -- src/api.py",
    "git checkout -p",
    "git restore --staged app.py",
    "git reset",
    "git reset --soft HEAD~0",
    "git rm --cached -f app.py",
    "git clean -n",
    "git show HEAD:app.py > /dev/null",
    "git show HEAD:app.py",
    "git log -- app.py",
    "echo 'git reset --hard'",
    "git reset --hard  # crew-guards: ok",
])
def test_ordinary_work_passes(repo, command):
    repo.write("app.py", "one\ntwo\n")
    assert repo.bash(command) is None


@pytest.mark.parametrize("command", [
    "git commit -m x; git reset --hard",  # the commit may fail: nothing is staged
    "git commit -a --dry-run; git reset --hard",
    "git commit -m x src/api.py && git reset --hard",
    "git stash push src/api.py && git reset --hard",
    "git commit -am x && git reset --hard HEAD~1",
])
def test_a_commit_in_the_same_line_is_no_proof_that_the_work_is_kept(repo, command):
    repo.write("app.py", "one\ntwo\n")
    repo.write("src/api.py", "one\ntwo\n")
    assert "app.py" in repo.bash(command)


@pytest.mark.parametrize("command", [
    "git reset --hard", "git checkout -f", "git checkout HEAD -- app.py", "git restore --staged --worktree app.py",
    "git restore -s HEAD -SW app.py", "git rm -f app.py",
])
def test_work_that_is_only_staged_is_seen(repo, command):
    repo.write("app.py", "one\ntwo\n")
    repo.git("add", "app.py")
    repo.write("app.py", "one\n")  # the file itself is back to the last commit
    assert "app.py" in repo.bash(command)


@pytest.mark.parametrize("command", ["git restore -s HEAD app.py", "git show HEAD:app.py > app.py"])
def test_staged_work_stays_when_only_the_file_is_written(repo, command):
    repo.write("app.py", "one\ntwo\n")
    repo.git("add", "app.py")
    repo.write("app.py", "one\n")
    assert repo.bash(command) is None


def test_staged_work_is_safe_from_a_plain_checkout_but_not_from_head(repo):
    repo.write("app.py", "one\ntwo\n")
    repo.git("add", "app.py")
    assert repo.bash("git checkout -- app.py") is None
    assert repo.bash("git checkout HEAD -- app.py")


def test_clean_counts_files_never_committed_but_not_ignored_ones(repo):
    repo.write(".gitignore", "build/\n")
    repo.git("add", ".gitignore")
    repo.git("commit", "-qm", "ignore")
    repo.write("build/out.txt", "x")
    assert repo.bash("git clean -fdx") is None
    repo.write("notes/idea.md", "x")
    assert repo.bash("git clean -f") is None  # without -d the directory stays
    assert "notes/" in repo.bash("git clean -fdx")


def test_a_worktree_with_work_in_it_is_not_removed(repo, tmp_path):
    repo.git("worktree", "add", "-q", str(tmp_path / "other"), "-b", "other")
    assert repo.bash("git worktree remove --force ../other") is None
    (tmp_path / "other" / "app.py").write_text("changed\n")
    assert "app.py" in repo.bash("git worktree remove --force ../other")


def test_the_user_can_switch_a_guard_off(repo):
    repo.write("app.py", "one\ntwo\n")
    assert repo.bash("git reset --hard", CREW_GUARDS_OFF="restore, stash") is None


# ── the agent insists: a copy first ──


def saved(repo) -> list[str]:
    return repo.git("for-each-ref", "--format=%(refname)", "refs/crew-guards/").split()


def test_a_marked_command_goes_on_and_everything_is_saved_first(repo):
    repo.write("app.py", "one\nstaged\n")
    repo.git("add", "app.py")
    repo.write("app.py", "one\nstaged\nnot staged\n")
    repo.write("new file.md", "never committed\n")
    before = repo.git("status", "--porcelain")
    command = "git reset --hard && git clean -fd  # crew-guards: ok"
    done = repo.hook({"tool_name": "Bash", "tool_input": {"command": command}})
    assert done.returncode == 0
    [copy] = saved(repo)
    assert copy in done.stdout and copy in json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert repo.git("status", "--porcelain") == before  # saving changes nothing
    repo.git("reset", "--hard", "-q")
    repo.git("clean", "-fdq")
    assert repo.git("show", copy + ":app.py") == "one\nstaged\nnot staged\n"
    assert repo.git("show", copy + "^2:app.py") == "one\nstaged\n"
    repo.git("checkout", copy, "--", "new file.md")
    assert (repo.path / "new file.md").read_text() == "never committed\n"


def test_nothing_is_saved_when_nothing_is_lost(repo):
    assert repo.bash("git reset --hard  # crew-guards: ok") is None
    repo.write("app.py", "changed\n")
    assert repo.bash("git add -A  # crew-guards: ok") is None
    assert saved(repo) == []


def test_a_removed_worktree_is_saved_too(repo, tmp_path):
    repo.git("worktree", "add", "-q", str(tmp_path / "other"), "-b", "other")
    (tmp_path / "other" / "app.py").write_text("changed\n")
    assert repo.bash("git worktree remove --force ../other  # crew-guards: ok") is None
    repo.git("worktree", "remove", "--force", str(tmp_path / "other"))
    assert repo.git("show", saved(repo)[0] + ":app.py") == "changed\n"


def test_no_copy_no_command(repo):
    repo.write("app.py", "changed\n")
    (repo.path / ".git" / "refs" / "crew-guards").write_text("in the way")
    done = repo.hook({"tool_name": "Bash", "tool_input": {"command": "git reset --hard  # crew-guards: ok"}})
    assert done.returncode == 2 and "could not be saved" in done.stderr


def old_copy(repo, name: str, days: float) -> str:
    made = f"{int(time.time() - days * 86400)} +0000"
    env = {**os.environ, "GIT_COMMITTER_DATE": made, "GIT_AUTHOR_DATE": made}
    commit = subprocess.run(["git", "commit-tree", "HEAD^{tree}", "-m", name], cwd=repo.path, env=env,
                            check=True, capture_output=True, text=True).stdout.strip()
    repo.git("update-ref", "refs/crew-guards/" + name, commit)
    return "refs/crew-guards/" + name


def test_old_copies_are_removed_when_a_new_one_is_made(repo):
    old_copy(repo, "old", 15)
    fresh = old_copy(repo, "fresh", 13)
    repo.write("app.py", "changed\n")
    assert repo.bash("git reset --hard  # crew-guards: ok") is None
    left = saved(repo)
    assert fresh in left and len(left) == 2


def test_old_copies_are_removed_when_the_session_ends_and_nothing_else_is(repo):
    old_copy(repo, "old", 15)
    repo.git("branch", "old-branch", "refs/crew-guards/old")
    assert repo.hook({"hook_event_name": "SessionEnd"}).returncode == 0
    assert saved(repo) == []
    assert "old-branch" in repo.git("branch")


@pytest.mark.parametrize("days, left", [("0", 1), ("20", 1), ("1", 0)])
def test_the_user_chooses_how_long_copies_are_kept(repo, days, left):
    old_copy(repo, "old", 15)
    repo.hook({"hook_event_name": "SessionEnd"}, CREW_GUARDS_KEEP_DAYS=days)
    assert len(saved(repo)) == left


# ── a new file that `git add` hands to git in the same line ──

NEW_FILE_LOST = [
    "git add new.txt && git reset --hard",
    "git add . && git reset --hard",
    "git add -A; git checkout -f",
    "git add --all && git switch --discard-changes main",
    "git add new.txt && git rm -f new.txt",
    "git add new.txt && git restore --staged --worktree new.txt",
    "git -C . add new.txt && git -C . reset --hard",
]


@pytest.mark.parametrize("command", NEW_FILE_LOST)
def test_a_new_file_added_in_the_same_line_is_seen(repo, command):
    repo.write("new.txt", "never committed\n")
    assert "new.txt" in repo.bash(command)


@pytest.mark.parametrize("command", NEW_FILE_LOST)
def test_git_really_erases_that_file_and_the_copy_holds_it(repo, command):
    repo.write("new.txt", "never committed\n")
    assert repo.bash(command + "  # crew-guards: ok") is None
    subprocess.run(command, shell=True, cwd=repo.path, check=True, capture_output=True)
    assert not (repo.path / "new.txt").exists()
    assert repo.git("show", saved(repo)[0] + ":new.txt") == "never committed\n"


@pytest.mark.parametrize("command", [
    "git reset --hard",  # git leaves a file it does not know
    "git add app.py && git reset --hard",
    "git add -u && git reset --hard",
    "git add -n new.txt && git reset --hard",
    "git add new.txt && git reset",
    "git add new.txt && git rm -f --cached new.txt",
    "git reset --hard && git add new.txt",
])
def test_a_new_file_that_stays_is_no_reason_to_refuse(repo, command):
    repo.write("new.txt", "never committed\n")
    assert repo.bash(command) is None
    subprocess.run(command, shell=True, cwd=repo.path, check=True, capture_output=True)
    assert (repo.path / "new.txt").exists()


def test_an_ignored_file_added_by_force_is_seen_and_saved(repo):
    repo.write(".gitignore", "*.log\n")
    repo.git("add", ".gitignore")
    repo.git("commit", "-qm", "ignore")
    repo.write("run.log", "kept by nobody\n")
    assert repo.bash("git add . && git reset --hard") is None
    assert "run.log" in repo.bash("git add -f run.log && git reset --hard")
    assert repo.bash("git add -f run.log && git reset --hard  # crew-guards: ok") is None
    assert repo.git("show", saved(repo)[0] + ":run.log") == "kept by nobody\n"


# ── a failure is said out loud ──


def test_a_git_that_gives_no_answer_is_not_taken_for_nothing_to_lose(repo):
    repo.write("app.py", "changed\n")
    (repo.path / ".git" / "index").write_bytes(b"broken")
    done = repo.hook({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}})
    assert done.returncode == 1 and "not judged" in done.stderr and "gave no answer" in done.stderr


def test_a_cleanup_that_fails_is_said_and_the_command_goes_on(repo):
    repo.write("app.py", "changed\n")
    done = repo.hook({"tool_name": "Bash", "tool_input": {"command": "git reset --hard  # crew-guards: ok"}},
                     CREW_GUARDS_KEEP_DAYS="two weeks")
    assert done.returncode == 0 and "were not removed" in json.loads(done.stdout)["systemMessage"]


def test_work_staged_before_the_first_commit_is_seen(repo):
    fresh = repo.path / "fresh"
    fresh.mkdir()
    subprocess.run("git init -q && echo idea > a.txt && git add a.txt", shell=True, cwd=fresh, check=True)
    assert "a.txt" in repo.bash("cd fresh && git reset --hard")


def test_a_file_written_outside_any_repository_is_no_failure(repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "copy.py"
    outside.write_text("old\n")
    done = repo.hook({"tool_name": "Bash", "tool_input": {"command": f"git show HEAD:app.py > {outside}"}})
    assert done.returncode == 0 and done.stderr == ""
