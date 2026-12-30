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

The team grew from 3 defined roles in February to 32 in December, with 79 hook entries on ten kinds of event.

## One task, from request to done

Agents are quick to say "done". So "done" was never the word of the agent that did the work.

| Step | What happens | What makes it hold |
|---|---|---|
| **1. Goal** | Work comes only from one agreed list. | One list, one owner for each task. |
| **2. Statement** | A separate agent turns the request into a precise statement: what changes, what does not, how we will know. | A role that writes code is not started without a statement, or a stated reason for having none. |
| **3. Work** | One role does it, tests first, inside its own part of the code. | Writing outside that part is refused. |
| **4. Review** | Four reviewers look independently: is it correct, is it simple, does it follow our rules, are its claims true. | They read the code and do not edit it. |
| **5. Signature** | A lead reviewer signs the exact contents of each file. | Change one byte and the signature no longer matches. |
| **6. Commit** | The commit is checked against the signatures. | A local git hook refuses code nobody signed. It stops mistakes, not a determined person. |
| **7. Close** | The task closes on proof: the signature and the commit. | A part of a task is recorded as a part. |

Lead reviewers recorded about 4,500 verdicts in three months. **Almost half came back with findings,** on work its author
had called finished. One task could be reviewed several times.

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

Work should not stop because I am away from the computer. So the coordinator learned to use email. Most of its letters were
to me: a question that only I can decide, or a short report. It also wrote to a colleague who passed our legal questions to
a lawyer. It has two channels, kept apart on purpose.

| | My mailbox (Gmail) | The agent's own mailbox ([AgentMail](https://agentmail.to), an email service for agents) |
|---|---|---|
| **Read** | yes | yes |
| **Send** | no: the access it was given is read-only | yes |
| **Signed as** | — | an AI assistant writing on my behalf |

It can follow my correspondence and cannot write as me. "Do not send from my account" is not a request here, it is access
that was never granted. Two more rules: only the coordinator writes to people, and client data does not go into a letter.

**What it looks like in practice.** The agent sent the draft of this page to a reviewer. The reply had seven questions
about the numbers and the design. The agent checked the project's records and answered six of them, correcting three of
our own claims on the way. The seventh was how to describe the project in public. That was my decision, so it brought the
question to me.

That is the division I want: the agent carries the conversation, and the decisions that are mine come to me.

## Running the cloud from the command line

The agents did not only write the code. They also ran it: the product on Google Cloud and the website on Cloudflare. They
worked through the command-line tools, `gcloud` and `wrangler`, and not by clicking in a web console. A command can be
checked before it runs, repeated and reviewed. A click cannot.

| Where | What the agents did there | What kept it safe |
|---|---|---|
| **Google Cloud** (`gcloud`) | Built and released the product, ran scheduled jobs, read logs, managed secrets, set up alerts. | A release follows one written procedure: tests on a clean copy, release, then a health check that names the running version. |
| **Cloudflare** (`wrangler`) | Published the website. | One script checks the pages and then publishes them. Nobody calls `wrangler` by hand. |

- **The agent has its own account.** My sign-in expired and needed a browser, so work stopped when I was away. A sign-in
  that never expires for the owner was too great a risk. The agent got a separate account, and its rights were added one
  at a time.
- **The setup is kept as files.** Service settings and almost a hundred alert rules are in the repository, so a change is
  reviewed like code.
- **Money needs my word.** A command that can raise the bill, such as a bigger machine or a higher quota, is refused until
  I agree in writing. One letter opens one change.

## Personal data: from a law to a mechanism

The product was built to talk to people in Europe, the UK and the US, so several privacy laws would apply from
the first real visitor. It had no real users yet, and we built the protection before they came. A privacy
policy is an instruction too: it says what should happen. We wanted the system to make it happen.

We put the requirements on one map: GDPR and its UK version, the transparency rules of the EU AI Act, the cookie rules, US
state privacy laws and the US rules for email. Every requirement got one of three answers: **code that does it, a written
procedure, or a recorded decision to wait, with the reason and the event that ends the wait.**

| The promise | What makes it true |
|---|---|
| **"You can have a copy of your data."** | One command finds a person across the database and writes one file, with the raw data and an explanation of how it is used. |
| **"You can have it deleted."** | The operator first sees what will go and confirms by typing the name of the right client. The database part is deleted together or not at all. |
| **"We can show that we did it."** | Every export and deletion leaves a record. It holds a fingerprint of the email address, not the address. |
| **"We do not keep data longer than needed."** | A job runs every day and removes what has expired. |
| **"You know you are talking to an AI."** | Code adds the notice to the first reply. The model is not asked to remember it. |
| **"This is the policy we approved."** | A scheduled check compares the legal pages on the live site with the approved text. |

- **A document may promise only what the system does.** One agent drafted the legal texts, the coordinator checked them
  against the product, and questions of law went through a colleague to an outside lawyer.
- **Known gaps are written down** in the risk assessment. A copy of a calendar event, for example, was still a manual step.
- **Deletion was tried on the live system with test data,** not only in tests. More than 800 tests cover export, deletion and retention, because
  deleting a person is the one operation nobody can undo.

This is engineering, not a legal opinion. A lawyer says whether a company complies. The system shows whether its promises
are kept.

## What I would take to any team

1. A rule that people or agents must remember will be broken on a busy day. Put it where the work happens.
2. "Done" needs a second pair of eyes and a definition that can be checked.
3. Silence is a state. Measure it.
4. Give access that matches the job, instead of asking for restraint.
5. A good refusal explains the way forward.
