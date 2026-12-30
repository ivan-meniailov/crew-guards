# crew-guards

**Helps several AI agents work on one project without destroying each other's work.**

crew-guards is a plugin for [Claude Code](https://code.claude.com). It checks an action before it runs. If the action would
erase or mix up someone's unfinished work, the agent is stopped and told what to do instead.

![Without crew-guards, two agents edit one file and the last save erases the other's work. With crew-guards, the second agent is blocked until the file is free, so the changes do not overwrite each other.](docs/two-agents.png)

<sub>An illustrative example of the one-writer guard, one of five.</sub>

## What it protects from

| What goes wrong | What the plugin does |
|---|---|
| **Work is erased.** An agent undoes its own test and erases other unfinished work with it. | Stops the command and lists what would be lost. |
| **Two agents write one file.** One overwrites the other. | Keeps the second agent out until the file is free. |
| **Work lands in the wrong place.** One agent records another agent's unfinished work as its own. | Suggests the same command with the agent's own files only. |
| **An agent takes work another one set aside.** | Checks whose work it is first. |
| **Tests fail at random.** Two test runs use the same database at once. | Lets one run at a time use it. |

Ordinary work passes. The plugin steps in only when there is something to lose.

## Install

```text
/plugin marketplace add ivan-meniailov/crew-guards
/plugin install crew-guards@crew-guards
```

There is nothing to set up. It needs git and Python 3.9 or later, on macOS or Linux, and sends nothing from your machine.

## Good to know

- It catches honest mistakes. It is not protection against hostile code, and it does not see every way to delete a file.
- Nobody has to approve anything. If an agent does mean to throw work away, it repeats the command with a special comment.
  The plugin saves a copy of the work first, then lets the command run, so the work can be brought back. Copies stay on
  this computer and are removed after 14 days.
- Where you can, give each agent its own copy of the project (a git worktree). The plugin covers what copies still share.

Every guard, the settings and the limits are in [Technical details](docs/details.md).

## Where it comes from

These guards come from my work on Ligra, an experimental conversational AI agent for sales, onboarding and support. In 2026
I ran a team of AI agents there that grew to 32 defined roles in one codebase. I set the goals, made the decisions and
answered for the result. The agents wrote the code. This repository was made the same way.

How the whole system worked is in **[Instructions are not controls](docs/harness.md)**.

[MIT](LICENSE) · Ivan Meniailov
