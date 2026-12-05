# Correct Code, Incoherent Product

Development findings · 17 November – 5 December 2026 · `iamkayleb/Workflows`, `iamkayleb/bukay`

Over three weeks I built bukay on a fork of the Workflows control plane, feeding
it specified issues and letting the belt open branches, dispatch agents, run the
gate and merge what passed. The goal was to find out whether an agent pipeline
can build a product rather than a pile of correct changes. Every issue in that
window was built correctly. Every one passed its gate. The app that came out of
it looked like six different applications with a Next.js scaffold on the front
page, and a sign-in screen whose heading was invisible.

This note records what the system did well, the one thing it could not do, and
the seven changes I made so it could. It is organised around that single gap
rather than by component, because almost everything I added turned out to be a
different face of the same problem: the belt optimises what you measure, and
nothing in it measured whether the result was a product.

## Context: what was being built, and on what

Bukay is a booking and payments app for small Nigerian service businesses —
salons, barbers, clinics. A merchant describes their business over WhatsApp, an
AI configures it, and their clients book and pay in chat. The owner never opens
a dashboard. That last sentence is the product, and it matters to what follows.

The pipeline is a fork of `stranske/Workflows`: a belt that creates branches and
runs an agent CLI, a keepalive loop that nudges stalled rounds, a gate, a
verifier that grades merged pull requests, and a merger that lands what passes.
Code production runs on flat-rate subscription credentials; only grading uses
metered keys. That separation held throughout.

## What the system already does well

Worth saying plainly, because the rest of this is about a gap.

Specification survives the round. On issue #578 the agent completed nine of nine
tasks, added three rounds of tests nobody had asked for, and fixed a duplicate
CSS class it noticed in passing. The gate is real — tenant isolation, ledger
validation, a docs guard and a privilege-environment gate all caught things
during this window. Multi-agent routing works: Cursor, Claude and Codex rounds
are interchangeable at the issue level and the lane picks one from a label. And
the system recovers, with keepalive re-waking stalled rounds and a verifier
re-checking merged work.

The belt produced most of bukay's substance — a working booking flow, a
multi-tenant data model with cross-tenant access closed, payment rails for
Paystack and Flutterwave, and a conversational booking agent with a tool layer
and an adversarial test suite. None of that is in question.

## The gap, in one passing test

The clearest evidence I have is a test that passed.

```
[AC-2] every merchant page is exactly as wide as a 390px viewport   PASSED
```

It passed on a page nobody could read. `/login` was rendering its `<h1>` as
`text-white` on a body that resolved light — a contrast ratio of 1.00:1, present
in the accessibility tree and invisible on screen. Width was the only thing that
criterion asserted, so width was the only thing it checked. It was true and it
was useless.

The surrounding numbers were worse. The application used six design tokens and
four hundred and thirty-one hard-coded palette classes. Four of seven routes
rendered dark components on a light page. The homepage still read *"Edit
app/page.tsx to get started"* beside a health-check link, two months after the
first round.

Every one of those was introduced by a correct round. No issue said *use the
design system*, so no agent did. No issue said *the app is dark*, so each screen
decided for itself and several decided differently. The agents were not
careless; they were unbriefed.

## Making the interface checkable at all

The first thing I added was the ability to make a claim about an interface that
anything downstream could verify.

The verifier's own prompt forbids it from running test suites — it reads CI
results and grades from them. That is a sound design, and it meant any criterion
about what a person sees was unverifiable in principle. The verifier either
guessed from the diff or abstained, and in practice it abstained.

`reusable-14-ci-ui.yml` drives a real browser against the running application
and publishes per-criterion evidence the verifier reads. The contract is the test
title: `test('[AC-2] a client sees available slots after picking a date')` maps a
criterion to a spec, and CI reports it met or not met. Once the lane existed,
agents started writing their own `[AC-n]` specs without being asked.

Then it reported a pass it had not earned. One bukay spec carried
`test.skip(isSundayInLagos())`, because the demo tenant's seeded hours are
Monday to Saturday. On Sunday 29 November the suite skipped it, Playwright
exited zero, and the lane reported **passed** — while the criteria table inside
the very same evidence file said `[AC-5] NOT MET`. The gate reads the verdict,
not the table. Every run on a day that was not a Sunday had been red for days,
and that one green reading was the baseline I had used to conclude the lane was
healthy.

The verdict now consults the criteria it ships. A criterion that is not met —
failed *or* skipped — fails the run, and the summary distinguishes *a browser
contradicted this* from *no browser looked*.

**The lesson.** A skip is not a pass, and a report that can disagree with itself
will eventually be read on the cheerful side.

## Making the design a specification

This is the direct answer to the complaint that the system does not do well on
interfaces.

A design expressed as a picture can be looked at but not checked, so what it
specifies starts drifting the moment anyone writes code. I replaced the picture
with constraints. `design-system/spec.json` declares the mode, a contrast floor,
a tap-target minimum, required backgrounds, the viewport and the routes under
enforcement. `docs/PRODUCT.md` quotes it so a building agent reads the rules as
prose; `e2e/conformance.spec.ts` imports it and enforces them in a browser,
reporting as `[AC-DESIGN]` criteria into the evidence the verifier already
reads. One source, two readers, and no new infrastructure — a conformance spec
is just another `[AC-n]` spec, so the lane I had already built runs it unchanged.

It found eighteen violations on its first run, across the three routes a
stranger or a client actually reaches. One of them was an `<h1>` on the booking
page reading *"Book an appointment"* at 1.00:1. I had studied a screenshot of
that page and missed it, because it is invisible.

The root cause was one block of CSS. `globals.css` already overrode the inherited
light themes with dark token values and nothing ever painted with them — the
body declared the palette and no rule applied it. Screens under `app/(app)`
looked right only because each set its own background; every public route
rendered dark text and dark cards on the browser's default white. Four lines
took eighteen violations to three.

It is worth being exact about what this does not do, and both the code and the
documentation say so where a reader will find it: **it enforces compliance, not
quality.** A page can satisfy every rule and still be ugly, or be the wrong
layout for the task. Green means not broken. It never means good.

Alongside it sits a ratchet rather than a cliff. Four hundred and thirty-one raw
palette classes could not be converted in one change, and a rule that failed on
all of them would have been red forever and deleted within a week. Each surface
carries the count it had when the guard was written; new code may not raise one,
an unlisted surface starts at zero, and a budget sitting above its real count
fails, so converting a file forces its budget down with it.

## Telling the agents what the product is

The deepest finding in this window is that I got this wrong twice before I got
it right, and the second time was more instructive than the first.

An agent receives the issue, the repository and `CLAUDE.md`. On bukay that file
was five kilobytes of workflow mechanics — sync policy, managed files, label
conventions — and not one word about the product. So an agent reading *"first-run
checklist — a new merchant lands on an empty app with no next step"* had no way
to know that a dashboard checklist points away from a product whose entire
thesis is that the owner never opens a dashboard. It built one, correctly, with
tests.

I wrote `docs/PRODUCT.md` — the problem, the two audiences, what is being built,
and an explicit list of what not to build — and put it at the top of `CLAUDE.md`
in full rather than as a link, on the theory that links get skipped. Then PR
#573 built the frozen feature anyway.

Three independent reasons, and none of them was the agent. `docs/PRODUCT.md` did
not exist on that branch: it had been cut on 1 December and the foundation
merged on the 2nd, leaving it twenty-one commits behind. The step that merges
`main` into the working tree, which would have carried the file in, did not run
that round. And the prompt referenced no repository guide at all — the run log
records *"No .github/reference_packs.json found; skipping reference packs"*. The
document governed me and anyone writing issues by hand. It had never governed a
single agent round.

Reference packs are the mechanism that does reach agents, and bukay had never
configured one. A `.github/reference_packs.json` now materialises
`docs/PRODUCT.md` and `design-system/spec.json` into `.reference/`, and the
prompt assembler appends a `## Reference Packs` section naming them. The pack
points at `main` rather than at the branch, which is the property that fixes the
failure: an agent on a branch cut months ago still receives the current thesis
and the current design spec.

**The lesson.** Direction does not travel in issue text, and a document is not a
constraint until something in the dispatch path opens it. I had written the right
file and put it where only humans would look.

## The pattern underneath all of it

Across these three weeks the same defect shape appeared nine times, in code I
inherited and in code I wrote: **a check that cannot fail, or a guard whose
precondition cannot be met.**

A capability check omitted a provider and so could never report it missing. A
verification trigger was gated on a lane that had been retired. A completion
marker was written with one spelling and read with another, so finished rounds
reported `0/13` and one accumulated two hundred and ten commits. A zero-activity
stop was gated on a counter that only advanced on success, so it could never
fire in the situation it existed for. A Prettier sweep sat behind a dispatch gate
that could not open for a JavaScript project. A skipped acceptance criterion
counted as met. My own tag-push verification piped through `sed`, which succeeds
on empty input, so the pipeline's exit status could not fail and I reported a tag
that had not been pushed. My contrast rule skipped when no background resolved,
leaving it blind on exactly the pages that needed it. And an autofix guard was
built to reject the output of its own sweep.

Four of those nine are mine. Each one reported health right up until somebody
looked.

The practice that catches them is cheap, and I now apply it without exception:
**write a deliberate violation and confirm the check fails.** Every guard added
in this window ships with that proof recorded — the token guard was tested
against a newly added file using `bg-slate-900`, the autofix gate against a
failing step inside a job whose name says nothing, the conformance suite against
a low-contrast footer and a 28-pixel button. The conformance suite also asserts
its own reach, failing if it finds no text to inspect, because otherwise every
rule inside it would pass by examining an empty page.

## What it cost, and what else broke

Most of the repair work was not glamorous and belongs in one paragraph. The
keepalive loop had no concept of a terminal pull request and kept waking against
merged work. The completion checkpoint never reached the counter that reads it.
An autofix lane took a dispatch lock and had no code to return it, starving
keepalive until a thirty-minute staleness window expired. The UI lane pinned a
Playwright version that could not install, and now takes the project's own.

Two of those were mine and both came from the same mistake. Syncing a validator
without the data it validates broke the agent registry; syncing a workflow
without the Python library it invokes broke the dispatcher the next day. I had
traced the dependency closure through `uses:` and `require()`, verified every
exported symbol and loaded all fourteen scripts to catch an unresolved import —
and none of that reaches a YAML file read at runtime or a package invoked as a
subprocess. I checked code dependencies and not data or invocation ones, twice,
and only built the scan that finds both after the second failure.

**The lesson.** When you sync a caller, sync what it calls. A closure that
follows only imports is not a closure.

## Where it stands

The booking flow works end to end. The data model is multi-tenant with
cross-tenant access closed. Both payment rails are built. The conversational
booking agent has its prompt, its two tools, its runtime, its handoff and an
adversarial test suite, and Opus 5 is now bound to it behind a development chat
page, so the conversational product can be demonstrated against real
availability and a real hold before a WhatsApp number exists. Every public route
passes design conformance. Five hundred and seventy tests pass.

What is not done is worth naming as plainly. The WhatsApp transport is unbuilt
because Meta business verification takes weeks and has not started; the agent is
finished and only the transport waits. Revenue protection — no-shows, deposits,
waitlists, risk scoring — appears nowhere in the schema, and that is the feature
that makes customers stay. The merchant dashboard is frozen, deliberately,
because the product thesis says the owner never opens it. And the live model call
behind the chat page is unproven in this environment: the translation layer
between the agent's transcript and the Messages API has nine tests against an
injected client, one of which caught a real bug, but the network hop needs one
run with a key.

## What I would do differently

**Write the product down before the first issue, and put it where agents read
it.** Not `CLAUDE.md` — a reference pack, pinned to the default branch. The
document I wrote was correct for two days before anything read it.

**Make the design a specification, not a picture.** Tokens, a contrast floor, tap
targets, required backgrounds. If a browser cannot check it, it will drift, and
it will drift one component at a time in changes that each look reasonable.

**Write journey-level acceptance criteria.** *Every merchant page is exactly as
wide as a 390px viewport* passed on a page nobody could read. *A stranger landing
on the home page can reach a booking in three taps* cannot. The criterion shapes
the result far more than the choice of agent does.

**Prove every guard can fail, the day you write it.** Nine of nine defects in
this window were silent, and the four I introduced were silent in exactly the
same way as the five I inherited. The ones that threw an exception were fixed in
minutes.

**Keep the trunk green.** A red merge poisons every branch cut after it, and it
happened five times. A branch that starts red teaches everyone to ignore the
colour.

---

*Pull requests cited by number: Workflows #117, #118, #122, #123, #125, #126,
#127; bukay #574, #575, #576, #577, #579, #581, #582, #583, #584. The design
conformance lane and the reference-pack wiring are the two changes most worth
lifting into other consumer repositories; both are generic and neither is
specific to bukay.*
