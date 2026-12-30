import pytest

from crew_guards.shell import commands, is_marked


def words(text: str) -> list[list[str]]:
    return [c.words for c in commands(text, "/repo")]


@pytest.mark.parametrize("text, expected", [
    ("git add -A;git push", [["git", "add", "-A"], ["git", "push"]]),
    ("git add -A&&git push || true", [["git", "add", "-A"], ["git", "push"], ["true"]]),
    ('echo "git add -A; git push"', [["echo", "git add -A; git push"]]),
    ("echo 'a # b' # git add -A", [["echo", "a # b"]]),
    ("if true; then git add .; fi", [["true"], ["git", "add", "."], ["fi"]]),
    ("CI=1 sudo -u me timeout 60 git add .", [["git", "add", "."]]),
    ("bash -lc 'cd x && git add .'", [["cd", "x"], ["git", "add", "."]]),
    ("x=$(git stash pop)", [["git", "stash", "pop"]]),
    ('echo "$(git show "a b")"', [["git", "show", "a b"], ["echo", "$(…)"]]),
    ("git ls-files | xargs git checkout --", [["git", "ls-files"], ["git", "checkout", "--", "$(stdin)"]]),
    ("cat <<'EOF'\ngit add -A\nEOF\ngit push", [["cat"], ["git", "push"]]),
    ("git add \\\n  -A", [["git", "add", "-A"]]),
    ("make 2>&1 | tail", [["make"], ["tail"]]),
    ("git commit -m ''", [["git", "commit", "-m", ""]]),
])
def test_what_runs(text, expected):
    assert words(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("cd src && git add .", "/repo/src"),
    ("(cd src && ls); git add .", "/repo"),
    ("cd /other; git add .", "/other"),
    ('cd "$DIR" && git add .', None),
])
def test_where_it_runs(text, expected):
    assert commands(text, "/repo")[-1].cwd == expected


def test_output_files():
    assert commands("git show HEAD:a > a 2>/dev/null", "/repo")[0].writes == ["a", "/dev/null"]


def test_variables_reach_the_command():
    found = commands("export A=1; B=2; C=3 run", "/repo")
    assert found[-1].env == {"A": "1", "B": "2", "C": "3"}


@pytest.mark.parametrize("text, marked", [
    ("git reset --hard  # crew-guards: ok", True),
    ("git reset --hard  # fine", False),
    ("git commit -m '# crew-guards: ok'", False),
])
def test_marker(text, marked):
    assert is_marked(text) is marked


@pytest.mark.parametrize("text", [
    "'", '"', "$(", "`", "a <<EOF", ")", "(", "\\", ">", "a &", "<<", "case x in a) b;; esac",
])
def test_broken_text_is_read_without_a_crash(text):
    commands(text, "/repo")
