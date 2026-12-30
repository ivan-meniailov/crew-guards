# Instructions are not controls

*How I ran a team of AI agents, and what helped keep their work reliable.*

Capable agents do not become a reliable team by themselves. I designed how mine worked: who does what, who checks it, what
counts as done, and which rules are enforced by code. The aim was work I could predict and check, not only code written
faster.

It grew inside Ligra, an experimental conversational AI agent for sales, onboarding and support. Ligra ran in production
with test conversations. But a model did not take the same document apart into the same facts twice: one price list,
read ten times, gave between 22 and 35 facts. No product I reviewed solved this, and an agent that quotes prices to
buyers cannot stand on such a base, so work on the product stopped in December 2026. The way of working is what stayed,
and tools like crew-guards come from it.

Open Claude Code and you have a capable agent with tools, permissions and a loop. It is easy to think the job is done.
It does not know what "finished" means in your company, who may change what, or which mistake was made here last week.
**That knowledge is the project's own harness, and you have to build it.**

The usual first attempt is a longer instruction file. It helps, until the agent is busy with something else. "Do not
restore a file that has uncommitted changes" was written down and broken four times. The rule was in the instructions
each time, and the agent was busy with a test.

Then the rule became a guard, on 16 August. The project records show no work lost through a git command after that day. In
the last three days of work the guard refused 55 commands. It does not see everything: on 21 August a script of our own
damaged files twice, and git had no part in it.

## The method

Every recurring mistake went through the same steps:

1. **Find it.** Look for the pattern, not the single failure: what did the agent believe when it went wrong?
2. **Ask why the instruction was not enough.** Usually the agent knew the rule and did not see that it applied.
3. **Pair the prompt with code.** The prompt explains the intent. The code checks it at the moment it matters, and the
   refusal says what to do instead.
4. **Add a skill when the task is a procedure.** A deploy or a review has steps, so the steps are written once and
   called by name.
5. **Test both sides.** The mistake is stopped, and ordinary work passes. A guard that gets in the way is soon ignored.

Not everything earned its place. I switched off an extra AI critic because it made too much noise, and removed four roles
that nobody used any more.

| Layer | What it is for | Example |
|---|---|---|
| Instructions | Intent and judgement | what the product promises, how to choose between two designs |
| Roles | Who may do what | a reviewer reads and does not write |
| Skills | Procedures | deploy, commit, write a task statement |
| Guards, before an action | Stop a known mistake | the five in this repository |
| Checks, after an action | Notice what was skipped | a commit with no review behind it |
| Watchers, on the clock | Notice silence | an agent that has been waiting for hours |
| Gates | Decide what "done" means | unsigned code is refused at the commit |

The team grew from 3 defined roles in February to 32 in December, with 79 hook entries on ten kinds of event. A role is
a job description, not an agent that is always running: in a typical hour about eight of them were active. A hook entry
is one registered check, not a separate guard.

## One task, from request to done

Agents are quick to say "done". So "done" was never the word of the agent that did the work.

![One task from goal to close. Findings from four independent reviews return the task to work.](one-task.png)

| Step | What happens | What makes it hold |
|---|---|---|
| **1. Goal** | Work comes only from one agreed list. | One list, one owner for each task. |
| **2. Statement** | A separate agent turns the request into a precise statement: what changes, what does not, how we will know. | A role that writes code is not started without a statement, or a stated reason for having none. |
| **3. Work** | One role does it, tests first, inside its own part of the code. | Writing outside that part is refused. |
| **4. Review** | Four reviewers look independently: is it correct, is it simple, does it follow our rules, are its claims true. | They read the code and do not edit it. |
| **5. Signature** | A lead reviewer signs the exact contents of each file. | Change one byte and the signature no longer matches. |
| **6. Commit** | The commit is checked against the signatures. | A local git hook refuses code nobody signed. It stops mistakes, not a determined person. |
| **7. Close** | The task closes on proof: the signature and the commit. | A part of a task is recorded as a part. |

Between 17 September and 24 December, lead reviewers recorded about 4,500 verdicts. **49% came back with findings,** on
work its author had called finished. One task could be reviewed several times. A verdict is one review, not one bug.

## "The agents ignore my messages"

That is how it looked. An agent finished, and three hours later its notice had still not reached the coordinator.

Nobody was ignoring anything. We measured two working sessions. Notices reached the coordinator only in the pauses
between its own turns, 446 times out of 446. While it was busy, it heard nobody.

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

**What it looks like in practice.** The agent sent the draft of this page to a collaborator who reviews the project
documentation. The reply had seven questions about the numbers and the design. The agent checked the project's records
and answered six of them, correcting three of our own claims on the way. The seventh was how to describe the project in
public. That was my decision, so it brought the question to me.

That is the division I want: the agent carries the conversation, and the decisions that are mine come to me.

## Running the cloud from the command line

The agents did not only write the code. They also ran it: the product on Google Cloud and the website on Cloudflare. They
worked through the command-line tools, `gcloud` and `wrangler`, and not by clicking in a web console. A command is
easy to check before it runs, to repeat and to review. With clicks in a console that takes much more work.

| Where | What the agents did there | What kept it safe |
|---|---|---|
| **Google Cloud** (`gcloud`) | Built and released the product, ran scheduled jobs, read logs, managed secrets, set up alerts. | A release follows one written procedure: tests on a clean copy, release, then a health check that names the running version. |
| **Cloudflare** (`wrangler`) | Published the website. | One script checks the pages and then publishes them. Nobody calls `wrangler` by hand. |

- **The agent has its own account.** My sign-in expired and needed a browser, so work stopped when I was away. A sign-in
  that never expires for the owner was too great a risk. The agent got a separate account, and its rights were added one
  at a time.
- **The setup is kept as files.** Service settings and almost a hundred alert rules are kept in the project repository, so a change is
  reviewed like code.
- **Money needs my word.** A command that can raise the bill, such as a bigger machine or a higher quota, is refused until
  I agree in writing. One letter opens one change.

## Personal data: from a law to a mechanism

The product was built to talk to people in Europe, the UK and the US, so we planned for
the requirements of those markets. Which of them apply depends on the company and on the visitor. The product had no real
users yet, and we built the protection before they came. A privacy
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

## From AI experiments to business operations

Little of this is about code. One owner for each task, a result that can be checked, access that fits the job, a second
pair of eyes, a signal when work stops: a sales team or a support desk needs the same. My background is management and
sales. I worked on these questions with people first, running a regional
operation of around 400 people in financial services, and only then with agents.

What stayed with me is the experience: how to lead a team of AI agents, how to test what AI promises, and how to tell when a
technology is not ready. Choosing a model is the smaller part of bringing AI into a company. The larger part is deciding who
answers for what when people and AI work together.
