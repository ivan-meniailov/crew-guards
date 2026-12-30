# crew-guards: technical details

For a short introduction and installation, see the [README](../README.md).

## The case it started from

An agent breaks a line on purpose to see a test fail, then puts the file back with `git checkout`. The file goes back to
the version git last recorded, and 290 lines nobody had committed are gone. There is no error. The file still opens.

There was an instruction against it. Agents broke it four times. So the rule became a check that runs before the command.
A small example, shortened:

```text
$ git checkout -- app.py

crew-guards: `git checkout` here would erase uncommitted changes that git cannot bring back:
  app.py (+4 -0)
To undo one edit, edit it back. To set the work aside, commit it on a branch first.
```

## The problems and the guards

| What goes wrong | What the guard does |
|---|---|
| **Work is erased.** `git checkout`, `reset --hard`, `clean` and their relatives drop changes that were never committed. | **`restore`** refuses while there is something to lose and lists it. On a clean file the same command passes. |
| **Work lands in the wrong commit.** One agent runs `git add -A` and takes along a thousand unfinished lines of another, under a message about something else. | **`sweep`** knows who is editing which file, and suggests the same command with the agent's own files. |
| **Two agents write one file.** The last save wins and the other's changes disappear without a word. | **`one-writer`** keeps the second agent out until the file is committed or the first one is done. |
| **An agent takes someone else's stash.** All git worktrees share one stash, so `git stash pop` may bring in another agent's work. | **`stash`** checks which branch the entry was made on. |
| **Tests fail at random.** Two test runs clean the same database under each other. An hour went into looking for a bug in correct code. | **`test-database`** lets one run at a time use a database. |

Many good plugins block dangerous commands, and some coordinate agents. This one is built around one case: **agents that
are each doing the right thing, and together destroy work.** It judges the state of the repository, not the name of the
command, so ordinary work passes.

## Settings

There is nothing to set up, and nobody has to sit and approve things.

When an agent does mean to erase work, it repeats the command with the comment `# crew-guards: ok`. The plugin then
**saves a copy first and lets the command go on.** The copy holds everything that was not committed, new files included.
It is an ordinary commit under `refs/crew-guards/`, and your files and branches are not touched:

```text
git for-each-ref refs/crew-guards/              # the copies
git checkout refs/crew-guards/<name> -- app.py  # bring a file back
```

Files named in `.gitignore` are neither protected nor copied, unless the same line adds them with `git add -f`. If the
copy cannot be made, the command is refused. Keep files with passwords in `.gitignore`: otherwise a copy of them stays in
your local git.

After 14 days a copy is let go, when a new one is made and when a session ends. This removes its name (the git ref). Git
deletes the data itself later, in its own cleanup, so this is housekeeping and not a secure erase.

| Setting | Meaning |
|---|---|
| `CREW_GUARDS_OFF=stash,sweep` | Switch guards off by name. |
| `CREW_GUARDS_IDLE_MINUTES=30` | How long a silent agent keeps its files. |
| `CREW_GUARDS_KEEP_DAYS=14` | How long saved copies are kept. `0` keeps them all. |
| `.crew-guards.json` | Which commands share a test database: `{"tests": [{"command": "pytest .*integration", "database_env": "TEST_DATABASE_URL"}]}`. Without it, a pytest run counts when `TEST_DATABASE_URL` or `DATABASE_URL` is set. |

## How it works

- **One hook, before the tool runs.** Claude Code passes the command to `crew_guards/main.py`. Exit code 2 refuses, and the
  reason goes back to the agent.
- **A reader of shell commands, not a regex.** `echo "git add -A"` only prints text, and `git add -A;git push` is two commands, each read on its own.
- **A ledger of who edits what** in the git directory of each checkout. It is never committed.
- **It fails open.** If a guard breaks, the command goes ahead and you see why it was not judged.
  A question git did not answer is never taken for "nothing to lose". There is one exception:
  a command that needs a copy first does not run without it.

## Scope

Give each agent its own git worktree when you can. These guards cover what worktrees still share, such as the stash and
the test database, and the times when agents do work in one checkout.

These guards catch honest mistakes. They are not a security boundary: they judge git commands and the edits Claude Code
makes with its own tools. A script, an `rm` or a git alias passes unseen. The comment that lets a command through is an
exit, not a lock: an agent can add it by itself, and only erased work is copied first. Use permissions and a sandbox
against hostile code.

To see whether a test run is live, the plugin reads the list of your running processes and their environment. It sends
nothing from your machine.

## Development

```text
uv run pytest
uv run ruff check .
```

The tests run the real hook on real git repositories. Each dangerous command is tested twice: refused when there is work
to lose, allowed when there is not.
