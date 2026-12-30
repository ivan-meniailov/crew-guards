# crew-guards

**Several AI agents in one repository get in each other's way. `crew-guards` stops them before work is lost.**

An agent breaks a line on purpose to see a test fail, then puts the file back with `git checkout`. The file goes back
to the last commit, and 290 lines nobody had committed are gone. There is no error. The file still opens.

We had an instruction against it. Agents broke it four times. So the rule became a check that runs before the command:

```text
$ git checkout -- app.py

crew-guards: `git checkout` here would erase uncommitted changes that git cannot bring back:
  app.py (+4 -0)
To undo one edit, edit it back. To set the work aside, commit it on a branch first.
```

It is a plugin for [Claude Code](https://code.claude.com). The agent reads the refusal, sees the safe way, and carries on.

## The problems and the guards

| What goes wrong | What the guard does |
|---|---|
| **Work is erased.** `git checkout`, `reset --hard`, `clean` and their relatives drop changes that were never committed. | **`restore`** refuses while there is something to lose and lists it. On a clean file the same command passes. |
| **Work lands in the wrong commit.** One agent runs `git add -A` and takes along a thousand unfinished lines of another, under a message about something else. | **`sweep`** knows who is editing which file, and suggests the same command with the agent's own files. |
| **Two agents write one file.** The last save wins and the other's changes disappear without a word. | **`one-writer`** keeps the second agent out until the file is committed or the first one is done. |
| **An agent takes someone else's stash.** All git worktrees share one stash, so `git stash pop` may bring in another agent's work. | **`stash`** checks which branch the entry was made on. |
| **Tests fail at random.** Two test runs clean the same database under each other. We spent an hour looking for the bug in correct code. | **`test-database`** lets one run at a time use a database. |

There are many good plugins that block dangerous commands. This one is about something else: **agents that are each
doing the right thing, and together destroy work.** It judges the state of the repository, not the name of the command,
so ordinary work passes.

## Install

```text
/plugin marketplace add ivan-meniailov/crew-guards
/plugin install crew-guards@crew-guards
```

It needs git and Python 3.9 or later, on macOS or Linux. There are no other dependencies and nothing leaves your machine.

## Use

There is nothing to set up, and nobody has to sit and approve things. The guards decide by rules.

When an agent does mean to erase work, it repeats the command with the comment `# crew-guards: ok`. The plugin then
**saves a copy first and lets the command go on.** The copy holds everything that was not committed, new files included.
It is an ordinary commit under `refs/crew-guards/`, and your files and branches are not touched:

```text
git for-each-ref refs/crew-guards/              # the copies
git checkout refs/crew-guards/<name> -- app.py  # bring a file back
```

Copies older than 14 days are removed by themselves, when a new one is made and when a session ends.
If the copy cannot be made, the command is refused. Files named in `.gitignore` are not copied.

| Setting | Meaning |
|---|---|
| `CREW_GUARDS_OFF=stash,sweep` | Switch guards off by name. |
| `CREW_GUARDS_IDLE_MINUTES=30` | How long a silent agent keeps its files. |
| `CREW_GUARDS_KEEP_DAYS=14` | How long saved copies are kept. `0` keeps them all. |
| `.crew-guards.json` | Which commands share a test database: `{"tests": [{"command": "pytest .*integration", "database_env": "TEST_DATABASE_URL"}]}`. Without it, a pytest run counts when `TEST_DATABASE_URL` or `DATABASE_URL` is set. |

## How it works

- **One hook, before the tool runs.** Claude Code passes the command to `crew_guards/main.py`. Exit code 2 refuses, and the
  reason goes back to the agent.
- **A reader of shell commands, not a regex.** `echo "git add -A"` is not a commit, and `git add -A;git push` is one.
- **A ledger of who edits what** in the git directory of each checkout. It is never committed.
- **It fails open.** If a guard breaks, the command goes ahead and you see why it was not judged. There is one exception:
  a command that needs a copy first does not run without it.

## Scope

Give each agent its own git worktree when you can. These guards cover what worktrees still share, such as the stash and the
test database, and the times when agents do work in one checkout.

These guards catch honest mistakes. They are not a security boundary: an agent can still write a file from a script,
and the guards do not see that edit. Use permissions and a sandbox against hostile code.

## Development

```text
uv run pytest
uv run ruff check .
```

The tests run the real hook on real git repositories. Each dangerous command is tested twice: refused when there is work
to lose, allowed when there is not.

## Where it comes from

In 2026 I ran a product team of AI agents that grew to 32 defined roles in one codebase. I set the goals, made the decisions
and answered for the result. The agents wrote the code. These five guards are the part that helps any
such team. This repository was made the same way.

How the whole system worked is in **[Instructions are not controls](docs/harness.md)**.

[MIT](LICENSE) · Ivan Meniailov
