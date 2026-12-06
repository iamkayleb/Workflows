# It Worked, and It Was Too Slow

The local automation layer · 3–15 November 2026 · `iamkayleb/bukay`

For two weeks I stopped using the cloud pipeline and built my own. A single
Python supervisor on a Windows laptop, started at logon, that cut a git
worktree, ran an agent CLI against one issue, checked whether anything had
actually landed on disk, and opened a pull request if it had. It replaced
thirty-one GitHub Actions workflows with about a thousand lines of my own code,
and it cost nothing to run because every agent was on a flat-rate subscription.

It found twenty-eight defects. Seven were in the product, which four months of
automated rounds had never surfaced. Twenty-one were in the harness I had just
written, and three of those were caused by the fix for the one before. Six of
fourteen nights produced nothing at all, every one of them because of something
I had built rather than anything an agent did.

Then I retired it, on 15 November, while it was working. This is why I built it,
what it taught me, and why working was not enough.

## Why I stopped trusting the cloud pipeline

The evaluation that preceded this had run for six weeks across three agent
lanes, raised two hundred and two issues and merged two hundred and ninety-five
pull requests. By any throughput measure it was a success. Then I tried to use
what it had built.

`POST /api/services` returned 500 on every request. The route wrote `priceKobo`
and `bufferMinutes` to Prisma and neither is a column — six files carried the
same two wrong names, all written in a single bot commit on 26 June, before the
evaluation even began. It survived fifteen rounds on all three lanes because the
route contained a type assertion that disabled compiler checking on the create
call, and every test replaced Prisma with a mock that happily accepted a column
which does not exist. The compiler could have caught it and the cast silenced
it. The tests could have caught it and the mock accepted it.

`main` did not build. A page exported four helper names alongside its default,
which the App Router forbids, and it did so because a test wanted to import
them. Four hundred and thirteen tests passed. Ninety-three per cent of declared
files were present. The application did not compile, and nothing in the
evaluation had ever asked whether it did.

The worst of them was quieter. The merchant dashboard never read the session.
`resolveTenant()` supported sessions and not one caller passed one, so
resolution always fell through to a header that does not exist in ordinary use,
and `/calendar` answered *"Unable to determine your business"* to a correctly
signed-in merchant. The screens were not badly built. They were correctly built
and permanently disconnected from the thing that says who is looking at them.
And the seeded demo tenant had no user who could sign in at all, which made
every *a merchant signs in and sees X* criterion unperformable as written.

Two more things pushed me over. Thirty-one workflows were still live, all
watching the same issues and all holding metered API keys, and the metered spend
for that evaluation came to $43.66 — not ruinous, but spent on output nobody had
checked. And the pipeline had never run on my own entitlement: CI wrote a
`CODEX_AUTH_JSON` secret into the container, a credential belonging to some
other account. *"We ran Codex for fifteen rounds"* turned out to mean *"a secret
ran Codex for fifteen rounds"*, and nothing had ever checked whose.

So I wanted three things the cloud pipeline could not give me: work that ran on
credentials I owned, a human who could actually open the application, and a
round that refused to call itself complete without a commit behind it.

## What it was

The shape was deliberately small. A supervisor process started at logon ran a
tick every few minutes. Each tick asked a guard what to do, cut a fresh git
worktree, handed one issue to one agent CLI, and then — the part that mattered
most — ran `git log` before opening anything. The worker's own header says why:

> In the evaluation the pipeline marked tasks complete in thirteen seconds with
> no implementing commit, three times, on two lanes. An agent's account of what
> it did is not evidence. `git log` is.

I chose one long-running process over scheduled tasks for a reason that sounds
trivial and is not. The laptop sleeps. Wall-clock scheduling is fiction on a
machine with a lid — a task set for 02:00 fires into a closed one, or not at
all. A single loop started at logon simply works whenever the machine is awake,
which was the only thing that was ever reliably true.

Alongside it sat `checkup.py`, written after the fourth night lost, which
answered *why did nothing run last night* in one screen; and `uicheck.mjs`, a
small helper for performing a UI acceptance criterion by hand. That second one
exists because of a rule I had written for myself — a UI round needs a criterion
a person performs — and the realisation that the rule is worth nothing if
performing it is so awkward that nobody does. Which is precisely how three lanes
had shipped a sign-in nobody could use.

## What it found by running the thing it had built

The harness defects are the honest part of this log, and there were three times
as many of them as product defects.

The first round produced nothing because `codex.CMD` is a batch wrapper, so
`cmd.exe` cut my multi-line prompt down to its first sentence. The agent
received *"You are implementing one GitHub issue in this repository,
unattended"* and nothing else, went looking for the issue on GitHub, hit the
sandbox's network block, and correctly refused to invent requirements. The probe
I had written to catch exactly this had passed, because the probe's prompt is a
single line. A test that does not resemble the real thing passes for the wrong
reason.

The next round the agent wrote twelve correct files and could not save one. A
git worktree keeps its index under the main repository's `.git/worktrees/`,
outside the sandbox's writable roots, so `git add` failed with permission
denied. I fixed that by having the harness commit instead, which is where
bookkeeping belongs anyway — and in the same run the cleanup step removed the
worktree and destroyed all twelve files and eighteen thousand tokens of work.
One fix, immediately, caused the next defect. That happened three times in
fourteen days.

The entry I find hardest to look at is the probe. It asked the agent to reply
`PROBE_OK` and then searched the output for `PROBE_OK`. Codex echoes the prompt
in its transcript, so a dead agent — one rejecting the model with a 400 — was
reported as working. It is the same defect as the Prisma mock that accepts a
column which is not there: a check that cannot fail for the reason it exists. I
had written the product's version of that bug into my own diagnostic tool
within the same fortnight.

Two more are worth naming because they cost whole nights. The lock file asked
how old it was rather than whether a process was alive, so a restart left a
recent timestamp over a dead process and the next logon refused to start for up
to six hours. And Task Scheduler ships with *"Start the task only if the computer
is on AC power"* ticked by default, with a child setting that stays enforced
even when greyed out and cannot be cleared without an elevated shell — on a
laptop, which is the only kind of machine that setting matters on.

## The night four components all reported success

This is the sharpest instance of the pattern the whole log circles.

Nothing had run for a day. Task Scheduler reported the task `Status: Running`.
`schtasks /run` reported `SUCCESS: Attempted to run the scheduled task`. And
there was no `python.exe` running `supervisor.py` anywhere on the machine.

The scheduler was holding a dead instance, which is both why it refused to start
a new one and why its refusal was reported as success. Then the diagnostic tool
I had written to catch exactly this joined in: it crashed on a cp1252 console,
and before that it had reported *"no supervisor started line at all"* because it
did not read the rotated log.

Four components, four honest answers, one dead system. Not one of them lied.

## The tooling built to diagnose it had the same defect

The least comfortable entry in the log, and the one I would keep if I could keep
only one.

The patch scripts I shipped during that fortnight failed in the way everything
else in the log fails. One searched for `def die(msg` where the real signature
was `def die(message`, did not match, and **silently fell back to appending at
the end of the file** — producing code that parses perfectly and raises
`NameError` at runtime, because the definition had landed after
`if __name__ == "__main__"`. Another reported *"could not find X — is this the
current file?"* when the only thing wrong was that the patch had already been
applied, so three of those in one message read as three failures and were three
successes.

A patch script whose failure mode is *quietly do the wrong thing* is the same
defect as the mock, and as the probe. By the end I had written that bug three
times in three different tools, each time while fixing an instance of it
somewhere else. The replacement refuses rather than guessing, and compiles the
result before it writes it.

## When the rails assumed compliance

One finding sits outside every pattern, and it changed how I think about agent
instructions.

The prompt said plainly: do not commit, do not push, do not open a pull request,
do not merge — the harness does all of that. Cursor opened one anyway, with its
own title and the repository's pull-request template. The harness's own
`POST /pulls` then failed with HTTP 422 and the round died at the last step with
the work already pushed; and because the agent's body carried no `Closes #547`,
GitHub never linked the pull request to its issue, so the issue stayed open and
labelled and would have been handed to an agent a second time.

Everything else in that log is a check that could not fail or a premise that had
expired. This was different. *Deterministic rails, agent judgment* only holds if
the rails verify rather than trust their own instructions. The fix was not a
sterner prompt. It was a harness that looks for an existing pull request before
creating one.

A related finding is worth putting beside it. Claude ran with
`--permission-mode acceptEdits`, which forbids command execution; Codex ran with
`--sandbox workspace-write`, which permits it. In consecutive rounds on the same
day Claude reported *"none of the acceptance criteria are verified"* and Codex
reported a passing build, seventeen tests and a real database check. Whether a
round was verified depended on which agent the rotation happened to pick, and
nothing anywhere said so.

## What it actually bought me

Set against the six weeks that preceded it, four days of the local layer looked
like this:

| | Cloud evaluation | Local layer |
|---|---|---|
| Duration | ~6 weeks | 4 days |
| Issues raised | 202 | 5 |
| Pull requests | 295 | 4 |
| Metered spend | $43.66 | $0 |
| Trunk builds | no | yes |
| A UI criterion performed by a person | never | twice |

The two rows at the bottom are the whole argument. The cloud pipeline's output
was not so much wrong as unverifiable — nothing in it ever asked whether a human
could use the result, so nothing in it ever found out. Four days of a much
slower system produced a trunk that compiled and two acceptance criteria that a
person had actually performed, which six weeks of the faster one had not managed
once.

## What it cost

Almost none of the cost was money. The local layer spent nothing, by design, and
that part worked exactly as intended.

What it cost was nights. Six of fourteen produced nothing, and every one of them
was a harness defect rather than an agent failure: a truncated prompt, a dead
lock, a worktree that could not be cut because the previous fix had kept it, a
scheduled task that never started because `BUKAY_REPO_DIR` had been set with
`export` in Git Bash, where Task Scheduler cannot see it. By the end it had
merged six pull requests in two weeks.

It also cost me two files permanently. `round.py`, the sentinel state machine,
and `guard.py`, the opener/closer decision, were lost when the working directory
holding them was cleared. Their behaviour is described in the findings; the code
is gone. That loss is the reason everything else now lives in version control
rather than in a folder on a laptop, and it is the cheapest lesson in this
document.

## Why I dropped it

It worked, and the throughput ceiling was about one merged pull request a day
against a project that needs tens.

That number is not a defect I could have fixed. It is the architecture. One
agent, one issue at a time, inside an off-hours window, on a machine that
sleeps. Even a perfect version of this harness — no truncated prompts, no dead
locks, no lost worktrees — runs one round at a time and stops when the lid
closes. The shared belt runs rounds in parallel, on machines that do not sleep,
with a gate and a verifier I did not have to write or maintain.

So I went back to the belt and took three things with me. The rule that a round
must show a commit before it may call itself done. The rule that a UI criterion
needs someone to perform it — which became a browser-run acceptance lane in CI,
so the thing I was doing by hand with `uicheck.mjs` now happens on every pull
request. And the four patterns, which turned out not to be about my harness at
all.

That last point is the one I did not expect. Thirteen days on the re-synced belt
produced the same four patterns in the same proportions, from entirely different
code: a regex requiring an attribute adjacency React never emits, so a test
reported every day as open and had never once passed; a loop with no concept of
a merged pull request; a verification trigger that stopped firing when the lanes
it was keyed to were retired, and said nothing; four hundred and seventy-two
passing tests and full coverage over a build that could not load its own
dependency.

I had assumed the first log was a story about a hand-built harness being
fragile, and that a mature pipeline would not do this. It did, identically. Two
independent systems reaching the same conclusion is worth considerably more than
either reaching it alone, and the conclusion is this: across six weeks of cloud
evaluation, fourteen days of a local harness and thirteen days of the belt, **the
models were never the bottleneck.** Every agent given a complete prompt, a
working credential and permission to run commands produced correct, tested work.
What failed was the plumbing, and a third of the plumbing failures were
introduced while fixing the previous one.

Building the harness is the most useful two weeks I have spent on this project,
and I would not build it again.

---

*The archive is at `docs/local-harness/` — the findings log, the supervisor,
the worker, the diagnostic tool, the patch scripts, the round specifications and
the instruction surface the agents read, as they stood on 15 November. Nothing
in it runs and nothing in it should be revived. It is evidence, not a component.*
