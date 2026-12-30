"""The five guards. Each takes what is about to happen and returns the refusal, or None.

They judge the state of the repository, not the name of the command: `git checkout -- app.py`
passes when `app.py` has nothing to lose.
"""

from __future__ import annotations

import os
import re

from crew_guards.repo import JUST_CLAIMED_S, NO_COMMIT, Ledger, Repo, Writer, answer, git
from crew_guards.shell import Command, is_dynamic

PASS = "If this is what you mean to do, repeat the command with the comment `# crew-guards: ok`."
KEPT = "A copy of the work is saved first."


def git_call(command: Command) -> tuple[str, str, list[str]] | None:
    """(directory, subcommand, arguments) of a git command; None when it is not one we can place."""
    if command.program != "git" or command.cwd is None:
        return None
    cwd, words = command.cwd, command.words[1:]
    while words and words[0].startswith("-"):
        option = words.pop(0)
        if option.startswith(("--git-dir", "--work-tree")):
            return None
        if option in ("-C", "-c", "--namespace", "--exec-path") and words:
            value = words.pop(0)
            if option == "-C":
                if is_dynamic(value):
                    return None
                cwd = os.path.join(cwd, os.path.expanduser(value))
    return (cwd, words[0], words[1:]) if words and os.path.isdir(cwd) else None


def _has(args: list[str], letters: str, *names: str) -> bool:
    """Is a flag given: one of `names`, or one of `letters` in a cluster like `-fd`?"""
    return any(a in names or (re.match(r"-[A-Za-z]", a) and set(a[1:]) & set(letters)) for a in args if a != "--")


def _split(args: list[str]) -> tuple[list[str], list[str], list[str] | None]:
    """(options, words before `--`, words after `--` or None when there is no `--`)."""
    after = None
    if "--" in args:
        at = args.index("--")
        args, after = args[:at], args[at + 1:]
    return [a for a in args if a.startswith("-") and a != "-"], \
        [a for a in args if not a.startswith("-") or a == "-"], after


def stash_push(args: list[str]) -> tuple[list[str], list[str]] | None:
    """(options, paths) when `git stash …` puts work away; None for its other actions."""
    if args and not args[0].startswith("-") and args[0] not in ("push", "save"):
        return None
    saving, args = args[:1] == ["save"], args[1:] if args[:1] in (["push"], ["save"]) else args[:]
    for flag in ("-m", "--message"):
        if flag in args:
            del args[args.index(flag):args.index(flag) + 2]
    options, words, after = _split(args)
    return options, [] if saving else words + (after or [])


def _paths(words: list[str]) -> list[str]:
    """Pathspecs git can be asked about; one unknown word makes it the whole checkout."""
    return [":/"] if any(is_dynamic(w) for w in words) else words


def _listed(files: list[str], shown: int = 8) -> str:
    more = f"\n  … and {len(files) - shown} more" if len(files) > shown else ""
    return "\n".join(f"  {name}" for name in files[:shown]) + more


# ── 1. restore: a command that throws away uncommitted work ─────────────────────────────────


def newly_added(command: Command) -> list[str]:
    """The files unknown to git that this `git add` makes known: from then on a reset deletes them."""
    call = git_call(command)
    if call is None or call[1] not in ("add", "stage"):
        return []
    options, words, after = _split(call[2])
    if _has(options, "nu", "--dry-run", "--update"):
        return []
    paths = _paths(words + (after or []))
    if not paths and (_has(options, "A", "--all") or any(o.startswith("--pathspec-from-file") for o in options)):
        paths = [":/"]
    return _unknown(call[0], paths, ignored=_has(options, "f", "--force"))


def _unknown(cwd: str, paths: list[str], ignored: bool) -> list[str]:
    flags = [] if ignored else ["--exclude-standard"]
    out = answer(cwd, "ls-files", "--others", "--full-name", "-z", *flags, "--", *paths) if paths else ""
    return [name for name in out.split("\0") if name]


def _lost_new(cwd: str, sub: str, args: list[str], added: list[str]) -> list[str]:
    """Which of the files added earlier in the line this command would delete."""
    options, words, after = _split(args)
    force = _has(options, "f", "--force")
    if (sub == "reset" and "--hard" in options) or (sub == "switch" and (force or "--discard-changes" in options)) \
            or (sub == "checkout" and force and after is None and len(words) < 2):
        return added
    if (sub == "rm" and force and "--cached" not in options) or (
            sub == "restore" and _has(options, "S", "--staged") and _has(options, "W", "--worktree")):
        named = set(_unknown(cwd, _paths(words + (after or [])), ignored=True))
        return [name for name in added if name in named]
    return []


def erased(command: Command, added: list[str] | None = None) -> tuple[str, list[str]] | None:
    """(a directory of the checkout, the work in it that this command would erase), or None.

    `added`: the new files that a `git add` earlier in the same line has made known to git.
    """
    call = git_call(command)
    if call is None:
        return None
    cwd, sub, args = call
    if command.writes and sub in ("show", "cat-file"):  # `git show HEAD:app.py > app.py`
        paths = [os.path.join(command.cwd or cwd, w) for w in command.writes if not is_dynamic(w)]
        lost = [line for path in paths if os.path.isfile(path) and Repo.at(os.path.dirname(path))
                for line in _changes(os.path.dirname(path), "HEAD", [path], index=False)]
    else:
        lost = _lost(cwd, sub, args)
        if added:
            lost = lost + [f"{name} (never committed)" for name in _lost_new(cwd, sub, args, added)]
    if not lost:
        return None
    removed = sub == "worktree"
    return os.path.join(cwd, _split(args)[1][1]) if removed else cwd, lost


def restore(command: Command, added: list[str] | None = None) -> str | None:
    found = erased(command, added)
    call = git_call(command)
    if found is None or call is None:
        return None
    sub, lost = call[1], found[1]
    return (f"`git {sub}` here would erase uncommitted changes that git cannot bring back:\n{_listed(lost)}\n"
            f"To undo one edit, edit it back. To set the work aside, commit it on a branch first.\n{PASS} {KEPT}")


def _lost(cwd: str, sub: str, args: list[str]) -> list[str]:
    options, words, after = _split(args)
    if _has(options, "p", "--patch"):
        return []
    if sub == "checkout":
        return _lost_by_checkout(cwd, options, words, after)
    if sub == "switch":
        return _changes(cwd, "HEAD", [":/"]) if _has(options, "f", "--force", "--discard-changes") else []
    if sub == "reset":
        return _changes(cwd, "HEAD", [":/"]) if "--hard" in options else []
    if sub == "restore":
        staged = _has(options, "S", "--staged")
        if staged and not _has(options, "W", "--worktree"):
            return []
        from_commit = staged or any(o.startswith(("-s", "--source")) for o in options)
        if any(o in ("-s", "--source") for o in options):
            words = words[1:]  # the value of the option
        paths = words + (after or [])
        if any(o.startswith("--pathspec-from-file") for o in options):
            paths = [":/"]
        return _changes(cwd, "HEAD" if from_commit else None, _paths(paths), index=staged) if paths else []
    if sub == "checkout-index":
        paths = [":/"] if _has(options, "a", "--all") else words + (after or [])
        return _changes(cwd, None, _paths(paths)) if _has(options, "f", "--force") and paths else []
    if sub == "rm":
        kept = "--cached" in options or not _has(options, "f", "--force")
        return [] if kept else _changes(cwd, "HEAD", _paths(words + (after or [])))
    if sub == "clean":
        if _has(options, "n", "--dry-run") or _has(options, "X") or not _has(options, "f", "--force"):
            return []
        flags = ["-d"] if _has(options, "d") else []
        out = answer(cwd, "clean", "-n", *flags, "--", *_paths(words + (after or [])))
        return [line.replace("Would remove ", "", 1) + " (never committed)" for line in out.splitlines()]
    if sub == "worktree" and words[:1] == ["remove"] and _has(options, "f", "--force") and len(words) > 1:
        path = os.path.join(cwd, words[1])
        other = None if is_dynamic(path) or not os.path.isdir(path) else Repo.at(path)
        return other.dirty() if other else []
    return []


def _lost_by_checkout(cwd: str, options: list[str], words: list[str], after: list[str] | None) -> list[str]:
    if "--ours" in options or "--theirs" in options:  # settling a merge conflict
        return []
    if any(o.startswith("--pathspec-from-file") for o in options):
        return _changes(cwd, "HEAD", [":/"])
    if after is None and words:
        if len(words) == 1 and is_dynamic(words[0]):  # `git checkout $branch`
            words, after = [], []
        elif git(cwd, "rev-parse", "--verify", "--quiet", "--end-of-options", words[0] + "^{commit}") is not None:
            words, after = words[:1], words[1:]
        else:
            words, after = [], words
    if after:
        return _changes(cwd, "HEAD" if words else None, _paths(after))
    return _changes(cwd, "HEAD", [":/"]) if _has(options, "f", "--force") else []


def _changes(cwd: str, against: str | None, paths: list[str], index: bool = True) -> list[str]:
    """Files under `paths` that differ from HEAD, or from the index when `against` is None.

    Against HEAD the index is looked at too: work may be staged while the file itself looks untouched.
    `index=False` is for a command that writes the file and leaves the index alone.
    """
    if not paths:
        return []
    if against and git(cwd, "rev-parse", "--verify", "--quiet", against) is None:
        against = NO_COMMIT
    found: dict[str, str] = {}
    for base in ([against], ["--cached", against]) if against and index else ([against] if against else [],):
        out = answer(cwd, "diff", "--numstat", "--no-renames", "--no-ext-diff", *base, "--", *paths)
        for line in out.splitlines():
            added, removed, name = line.split("\t", 2)
            found.setdefault(name, f"{name} (+{added} -{removed})")
    return list(found.values())


# ── 2. sweep: a commit that takes along what another agent is writing ───────────────────────


def sweep(command: Command, repo: Repo, ledger: Ledger, me: Writer) -> str | None:
    call = git_call(command)
    if call is None or call[1] not in ("add", "stage", "commit", "stash"):
        return None
    cwd, sub, args = call
    taken = _taken(repo, cwd, sub, args)
    theirs = {name: held for name in taken if (held := ledger.holder(name, me))}
    if not theirs:
        return None
    who = ", ".join(sorted({held["name"] for held in theirs.values()}))
    mine = [name for name in repo.dirty() if ledger.files.get(name, {}).get("by") == me.id]
    advice = "Name your own files instead"
    if mine:
        paths = " ".join(_quoted(os.path.relpath(os.path.join(repo.top, name), cwd)) for name in mine[:20])
        advice += f": `git {'add' if sub == 'stage' else 'stash push' if sub == 'stash' else sub} -- {paths}`"
    return (f"`git {sub}` here would take files that another agent ({who}) is still working on:\n"
            f"{_listed(sorted(theirs))}\n{advice}.\n{PASS}")


def _taken(repo: Repo, cwd: str, sub: str, args: list[str]) -> list[str]:
    options, words, after = _split(args)
    paths = words + (after or [])
    if sub == "stash":
        push = stash_push(args)
        if push is None or push[1] or _has(push[0], "p", "--patch"):
            return []
        return repo.dirty(untracked=_has(push[0], "ua", "--include-untracked", "--all"))
    if sub == "commit":
        if _commit_all(options):
            return repo.dirty(untracked=False)
        if after or "--dry-run" in options:
            return []
        staged = answer(repo.top, "diff", "--cached", "--name-only", "--no-renames", "-z")
        return [name for name in staged.split("\0") if name]
    if _has(options, "npi", "--dry-run", "--patch", "--interactive"):
        return []
    if not paths:
        everything = _has(options, "Au", "--all", "--update")
        return repo.dirty(untracked=not _has(options, "u", "--update")) if everything else []
    wide = [p for p in paths if is_dynamic(p) or p.startswith(":") or re.search(r"[*?\[]", p)
            or os.path.isdir(os.path.join(cwd, p))]
    return repo.dirty(*_paths(wide), cwd=cwd) if wide else []


def _commit_all(options: list[str]) -> bool:
    """`-a`, `--all`, or an `a` in a cluster such as `-am`, before a letter that takes a value."""
    return any(o == "--all" or re.match(r"-[eiopqsvz]*a", o) for o in options)


def _quoted(path: str) -> str:
    return path if re.fullmatch(r"[\w@%+=:,./-]+", path) else "'" + path.replace("'", "'\\''") + "'"


# ── 3. stash: the stack is shared by every worktree ─────────────────────────────────────────


def stash(command: Command, repo: Repo) -> str | None:
    call = git_call(command)
    if call is None or call[1] != "stash" or call[2][:1] not in (["pop"], ["apply"], ["drop"], ["clear"]):
        return None
    action, wanted = call[2][0], [a for a in call[2][1:] if not a.startswith("-")]
    listed = answer(repo.top, "stash", "list", "--format=%gd%x09%gs")
    entries = [line.split("\t", 1) for line in listed.splitlines()]
    if action != "clear":
        name = wanted[0] if wanted else "stash@{0}"
        name = f"stash@{{{name}}}" if name.isdigit() else name
        entries = [entry for entry in entries if entry[0] == name]
    elsewhere = {branch: path for path, branch in repo.other_worktrees()}
    here, instead = repo.branch(), "pop" if action == "clear" else action
    for name, subject in entries:
        made_on = re.match(r"(?:WIP on|On) (.+?):", subject)
        branch = "" if made_on is None or made_on[1] == "(no branch)" else made_on[1]
        if made_on and branch != here and branch in elsewhere:
            return (f"`git stash {action}` would touch {name}, which was made on `{branch or 'a detached HEAD'}`: "
                    f"that work belongs to the worktree {elsewhere[branch]}.\nAll worktrees share one stash. "
                    f"Find yours with `git stash list` and name it: `git stash {instead} stash@{{N}}`."
                    f"\n{PASS}")
    return None


# ── 4. one writer: two agents in one file ───────────────────────────────────────────────────


def one_writer(path: str, repo: Repo, ledger: Ledger, me: Writer) -> str | None:
    """Refuse the edit, or record that this file is now `me`'s."""
    name = repo.name(path)
    held = ledger.holder(name, me)
    # A session may hand its own file down to a subagent; the way back waits until the subagent ends.
    handed_down = held is not None and held["by"] == me.session
    if held and not handed_down and (ledger.now - held["at"] < JUST_CLAIMED_S or repo.dirty(":/" + name)):
        minutes = int((ledger.now - held["at"]) // 60)
        return (f"{name} is being edited by another agent ({held['name']}, last edit {minutes} min ago) and is not "
                f"committed yet. Two writers in one file lose each other's changes.\nWork on another file, or wait: "
                f"the file is free once it is committed or that agent ends. If that agent is gone, free it now:\n"
                f"  python3 {_quoted(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'main.py'))} "
                f"release {_quoted(os.path.join(repo.top, name))}")
    ledger.claim(name, me)
    return None
