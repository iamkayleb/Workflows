# Building bukay on Workflows

**What the agent system did well, what it could not do, and the seven things I
added so it could.**

Kayleb · 3 December 2026 · `iamkayleb/Workflows`, `iamkayleb/bukay`

---

## In one paragraph

Workflows is a reliable **code production** system. Given a well-specified
issue it opens a branch, dispatches an agent, runs the gate, verifies the
result and merges — and the code it produces is correct and tested. What it had
no answer for was **coherence**: whether the sum of correct increments is a
product anyone wants to use. On bukay every issue last sprint was built
correctly and the app came out looking like six different apps, with a
Next.js scaffold still on the front page. That gap is not a prompt problem and
it does not close by writing better issues. I added seven things that close it,
all of them upstream in Workflows so every consumer repository inherits them.

---

## 1. What the system already does well

Worth saying plainly, because the rest of this is about gaps.

- **Specification survives the round.** An issue with tasks and acceptance
  criteria produces code that matches it. On bukay #578 the agent completed
  nine of nine tasks, added three rounds of tests nobody asked for, and fixed a
  duplicate CSS class it noticed in passing.
- **The gate is real.** Tenant isolation, ledger validation, docs guard,
  privilege environment gate — these caught things.
- **Multi-agent routing works.** Cursor, Claude and Codex rounds are
  interchangeable at the issue level; the lane picks one by label.
- **It recovers.** Keepalive re-wakes stalled rounds, autofix repairs cosmetic
  failures, the verifier re-checks merged work.

The belt produced a working booking flow, a multi-tenant data model with
isolation closed, payment rails for Paystack and Flutterwave, and a tested
conversational agent — most of bukay's substance.

---

## 2. The gap: correct code, incoherent product

The clearest evidence is a passing test.

```
[AC-2] every merchant page is exactly as wide as a 390px viewport   ✅ PASSED
```

That criterion passed on a page **nobody could read**. `/login` rendered its
`<h1>` as `text-white` on a body that resolved light — contrast **1.00:1**,
present in the accessibility tree, invisible on screen. Width was all the
criterion asserted. It was true and useless.

The underlying numbers at the time:

| | |
|---|---|
| Design tokens used across the app | **6** |
| Hard-coded palette classes (`text-slate-400`, …) | **431** |
| Routes rendering dark components on a light page | 4 of 7 |
| Homepage | still the Next.js scaffold, *"Edit app/page.tsx to get started"* |

Each of those was introduced by a correct round. No issue said "use the design
system", so no agent did. No issue said "the app is dark", so each screen chose
for itself. **The belt optimises what you measure, and nothing measured
coherence.**

---

## 3. What I added

### 3.1 UI acceptance — make interface claims verifiable at all

*Problem.* The verifier's own prompt forbids it from running test suites — it
reads CI results. So any criterion about what a person sees was unverifiable,
and the verifier either guessed from the diff or abstained.

*What I built.* `reusable-14-ci-ui.yml`: a Playwright lane that drives a real
browser against the running app and publishes per-criterion evidence the
verifier reads. The contract is the test title —
`test('[AC-2] a client sees available slots after picking a date')` — so a
criterion maps to a spec and CI reports it met or not met.

*Evidence it matters.* Agents began writing their own `[AC-n]` specs unprompted
once the lane existed.

### 3.2 A skipped criterion is not a pass *(Workflows #126)*

*Problem.* bukay's `[AC-5]` spec carried `test.skip(isSundayInLagos())`. On
Sunday 29 November it skipped, Playwright exited 0, and the lane reported
**passed** — while the criteria table in the very same evidence file said
`[AC-5] NOT MET`. The gate reads the verdict, not the table.

*What I built.* The verdict now consults the criteria it ships: any criterion
not met — failed **or skipped** — fails the run, and the summary distinguishes
"a browser contradicted this" from "no browser looked".

*Why it matters.* That single green reading was the baseline I used to conclude
the lane was healthy. It had been red on every non-Sunday for days.

### 3.3 Design conformance from a machine-readable spec *(bukay #577)*

**This is the direct answer to "the system does not do well on UIs."**

*Problem.* A design expressed as a picture can be looked at but not checked, so
what it specifies drifts the moment someone writes code.

*What I built.* `design-system/spec.json` — mode, contrast floor, tap-target
minimum, required backgrounds, viewport, enforced routes — as **constraints**,
not a mockup. `docs/PRODUCT.md` quotes it so a building agent reads the rules
as prose; `e2e/conformance.spec.ts` imports it and enforces them in a browser,
reporting as `[AC-DESIGN]` criteria into the evidence the verifier already
reads. One source, two readers. **No new infrastructure** — conformance specs
are just more `[AC-n]` specs.

*Evidence.* It found **18 violations on its first run**, including an invisible
`<h1>` on the booking page I had missed studying the screenshot — because it is
invisible. Root cause was one block of CSS: the dark tokens were defined and
nothing ever painted with them.

*The honest limit, stated in the code and the docs.* It enforces **compliance,
not quality**. A page can satisfy every rule and still be ugly. Green means
"not broken", never "good".

### 3.4 The product thesis, where agents actually read it *(bukay #576, #583)*

*Problem.* An agent gets the issue, the repository, and `CLAUDE.md`. On bukay
`CLAUDE.md` was 5KB of workflow mechanics — sync policy, labels, managed files
— and **not one word about the product**. So an agent reading *"first-run
checklist — a new merchant lands on an empty app"* had no way to know that a
dashboard checklist points away from a product whose whole thesis is that the
owner never opens a dashboard. It built one. Correctly.

*What I built.* `docs/PRODUCT.md`: the problem, the audiences, what is being
built, and an explicit **what not to build** list.

*And then I was wrong about it, which is the useful part.* I assumed putting it
in `CLAUDE.md` would reach the agents. It did not. PR #573 built the frozen
feature anyway, and three independent reasons showed why: the branch was cut
before the foundation existed and was 21 commits behind; the step that merges
`main` into the working tree did not run; and the prompt referenced no repo
guide at all, logging `No .github/reference_packs.json found`.

**Reference packs are the channel that does reach agents.** `.github/reference_packs.json`
now materialises `docs/PRODUCT.md` and `design-system/spec.json` into
`.reference/`, and the prompt assembler appends a `## Reference Packs` section.
It points at **`main`, not the branch** — so an agent on a stale branch still
receives the current thesis. That is the property that fixes the failure.

### 3.5 A design-token ratchet *(bukay #576)*

*Problem.* 431 raw palette classes against 6 tokens. A rule that failed on all
of them would be red forever and get deleted.

*What I built.* A per-surface budget. New code may not raise a count, an
**unlisted** surface starts at zero, and a budget sitting above its real count
fails — so converting a file forces the budget down. A ratchet, not a cliff.

### 3.6 Autofix that reaches JavaScript *(Workflows #123, #127)*

*Problem.* Autofix normalised Python with Ruff and had no JavaScript
equivalent, so an agent that forgot to format left a red build nothing could
repair. Every round ended with a human running `pnpm format`.

*What I built, and what I got wrong.* #123 added a Prettier sweep. **It never
ran.** #127 found it was unreachable through three gates: the dispatch gate
matched job *names* against a Python naming convention (bukay's job is
"Next.js CI", whose *step* "Format check" fails); the file filter required
`.py`; and the post-sweep guard would have rejected Prettier's own output. A
capability behind a gate that cannot open for it is not a capability.

### 3.7 An issue-writing skill

*Problem.* Writing an issue the belt can build unattended is a skill, and a
badly-shaped issue wastes a whole round.

*What I built.* A `write-issue` skill that produces the enforced sections,
tasks naming real files, criteria with runnable gates, `[AC-n]` tags on
anything about the interface, and a fintech presentation bar in checkable
terms — then validates with the same validator the intake lane runs before
creating anything.

---

## 4. The pattern worth taking to every repository

Across two weeks the same defect shape appeared **nine times**, in code I
inherited and code I wrote:

> **A check that cannot fail, or a guard whose precondition cannot be met.**

| # | Instance |
|---|---|
| 1 | Capability check that omitted a provider |
| 2 | Verification trigger gated on a retired lane |
| 3 | Completion marker written one way, read another |
| 4 | Zero-activity stop gated on a success-only counter |
| 5 | Prettier sweep in a lane that could not dispatch to it |
| 6 | A skipped `[AC-n]` counted as met |
| 7 | My own tag-push check: a pipeline whose exit status came from `sed` |
| 8 | A contrast rule that skipped when no background resolved — blind on exactly the pages that needed it |
| 9 | An autofix guard rejecting the output of its own sweep |

Each reported health right up until someone looked. **The practice that catches
them is cheap and I now apply it everywhere: write a deliberate violation and
confirm the check fails.** Every guard I added this fortnight ships with that
proof — and the conformance suite asserts its own reach, failing if it finds no
text to inspect.

---

## 5. Belt repairs along the way

| Fix | What it unblocked |
|---|---|
| Keepalive stops on a merged/closed PR *(#122)* | Rounds waking against work that could no longer land |
| Completion checkpoint reaches the counter *(#125)* | Finished rounds reporting `0/13`; one accumulated 210 commits |
| Autofix dispatch release *(bukay #575)* | A lock the autofix lane took and never returned, starving keepalive |
| Registry + runner-library sync *(bukay #579, #581)* | My own partial sync — I traced code dependencies and not data or subprocess ones |
| UI lane: project's Playwright, not a pin *(#118)* | A pinned version that could not install |

---

## 6. Where it stands

**Working:** booking flow end to end · multi-tenant model with isolation closed
· Paystack and Flutterwave · conversational booking agent with tools, runtime,
handoff and an adversarial test suite · landing page · design conformance on
every public route · **570 tests**.

**Demonstrable now:** `/dev/chat` drives the real booking agent — same prompt,
same tools, same database — with Opus 5 bound to it. No WhatsApp number
required.

**Not done, and honestly so:**

- **WhatsApp transport.** Meta business verification is weeks and has not
  started. The agent is built; only the transport waits.
- **Revenue protection.** `noShow`, `deposit`, `waitlist`, `riskScore` appear
  nowhere in the schema. This is the retention feature and it is unbuilt.
- **The live model call is unproven** in this environment. The translation
  layer is covered by nine tests; the network hop needs one run with a key.
- **The merchant dashboard is frozen** — deliberately, since the product thesis
  says the owner never opens it.

---

## 7. What I would tell another team starting on Workflows

1. **Write the product down before the first issue**, and put it where agents
   read it — reference packs, not `CLAUDE.md`. Direction does not travel in
   issue text.
2. **Make the design a specification, not a picture.** Tokens, contrast, tap
   targets, required backgrounds. If a browser cannot check it, it will drift.
3. **Write journey-level acceptance criteria.** "Every page is 390px wide"
   passes on a page nobody can read. "A stranger can reach a booking in three
   taps" cannot.
4. **Prove every guard can fail**, the day you write it. Nine of nine defects
   this fortnight were silent.
5. **Keep the trunk green.** A red merge poisons every branch cut after it —
   it happened five times.

> Rendered copy: `bukay-on-workflows-report.docx`, generated from this file with
> `pandoc docs/reports/BUKAY_WORKFLOWS_REPORT.md -o docs/reports/bukay-on-workflows-report.docx --from=gfm --to=docx`.
> Edit the Markdown and regenerate; do not edit the .docx.
