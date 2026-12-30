# Instructions are not controls

*How I ran a team of AI agents, and what kept their work reliable.*

Open Claude Code and you have a capable agent with tools, permissions and a loop. It is easy to think the job is done.
It does not know what "finished" means in your company, who may change what, or which mistake was made here last week.
**That knowledge is the project's own harness, and you have to build it.**

The usual first attempt is a longer instruction file. It helps, until the agent is busy with something else. "Do not
restore a file that has uncommitted changes" was written down and broken four times. The agent knew the rule each time.
It was thinking about a test.

## The method

Every recurring mistake went through the same steps:

1. **Find it.** Look for the pattern, not the single failure: what did the agent believe when it went wrong?
2. **Ask why the instruction was not enough.** Usually the agent knew the rule and did not see that it applied.
3. **Pair the prompt with code.** The prompt explains the intent. The code checks it at the moment it matters, and the
   refusal says what to do instead.
4. **Add a skill when the task is a procedure.** A deploy or a review has steps, so the steps are written once and
   called by name.
5. **Test both sides.** The mistake is stopped, and ordinary work passes. A guard that gets in the way is soon ignored.

| Layer | What it is for | Example |
|---|---|---|
| Instructions | Intent and judgement | what the product promises, how to choose between two designs |
| Roles | Who may do what | a reviewer reads and does not write |
| Skills | Procedures | deploy, commit, write a task statement |
| Guards, before an action | Stop a known mistake | the five in this repository |
| Checks, after an action | Notice what was skipped | a commit with no review behind it |
| Watchers, on the clock | Notice silence | an agent that has been waiting for hours |
| Gates | Decide what "done" means | unsigned code cannot be committed |

By the end there were 32 defined roles and 79 hook entries on ten kinds of event.

## One task, from request to done

Agents are quick to say "done". So "done" was never the word of the agent that did the work.

| Step | What happens | What makes it hold |
|---|---|---|
| **1. Goal** | Work comes only from one agreed list. | One list, one owner for each task. |
| **2. Statement** | A separate agent turns the request into a precise statement: what changes, what does not, how we will know. | A role that writes code is not started without a statement, or a stated reason for having none. |
| **3. Work** | One role does it, tests first, inside its own part of the code. | Writing outside that part is refused. |
| **4. Review** | Four reviewers look independently: is it correct, is it simple, does it follow our rules, are its claims true. | They read the code and do not edit it. |
| **5. Signature** | A lead reviewer signs the exact contents of each file. | Change one byte and the signature no longer matches. |
| **6. Commit** | The commit is checked against the signatures. | Code nobody signed is refused by git itself. |
| **7. Close** | The task closes on proof: the signature and the commit. | A part of a task is recorded as a part. |

Lead reviewers recorded about 4,500 verdicts in three months. **Almost half came back with findings,** on work its author
had called finished.

## "The agents ignore my messages"

That is how it looked. An agent finished, and three hours later its notice had still not reached the coordinator.

Nobody was ignoring anything. Notices reached the coordinator only in the pauses between its
own turns, 446 times out of 446. While it was busy, it heard nobody.

- **A written outbox for every role.** Each entry has a number, an addressee and a kind: question, blocker, ready.
- **A new entry wakes its addressee.** Nobody has to remember to look.
- **"Read" is recorded by the system,** not reported by the reader.
- **A watcher runs on the clock.** One night everything stopped for six hours because an agent was waiting for a
  permission and nobody was there to give it. Watchers that react to events saw nothing: when everybody waits, there are
  no events.

Before you decide that someone ignores you, check that the message arrived. It is true of people as well.

## Talking to the outside world

The coordinator also worked with people: partners, a lawyer, contractors. It had two channels, kept apart on purpose.

| | The founder's mailbox (Gmail) | The agent's own mailbox (an email service for agents) |
|---|---|---|
| **Read** | yes | yes |
| **Send** | no: the access it was given is read-only | yes |
| **Signed as** | — | an AI assistant, "on behalf of" when it was |

So it could follow a conversation but could never write as me. Only the coordinator wrote to people; the other roles did
not. Client data was not allowed in a letter.

It is the same principle: "do not send from my account" is not a request, it is access that was never granted.

## What I would take to any team

1. A rule that people or agents must remember will be broken on a busy day. Put it where the work happens.
2. "Done" needs a second pair of eyes and a definition that can be checked.
3. Silence is a state. Measure it.
4. Give access that matches the job, instead of asking for restraint.
5. A good refusal explains the way forward.
