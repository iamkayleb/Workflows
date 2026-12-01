#!/usr/bin/env node
'use strict';

/**
 * Turn a Playwright JSON report into acceptance evidence a verifier can read.
 *
 * The verifier that reviews a pull request is a reader, not a runner -- its
 * prompt forbids running test suites and tells it to rely on CI results. So the
 * useful output here is not "the tests passed"; it is a per-criterion table
 * that answers "is acceptance criterion 2 met" without anyone opening a
 * browser.
 *
 * The contract is the test title. A spec that proves a criterion tags it:
 *
 *     test('[AC-2] a client sees available slots after picking a date', ...)
 *
 * Every `[AC-n]` found becomes a row in `criteria[]` with its outcome. A
 * criterion proven by more than one test is met only if every one of them
 * passed, because a criterion half-proven is not met.
 *
 * Refusing to guess
 * -----------------
 * Three things are reported as `not_run` rather than as a pass:
 *
 *   - no report file, or one that does not parse
 *   - a report containing zero tests
 *   - a run that produced no tests despite specs having been discovered
 *
 * That distinction is the whole point. "Ran and everything passed" and "never
 * ran" produce identical output in most harnesses, and a check that cannot
 * fail for the reason it exists is the defect this repository keeps finding.
 *
 * A skip is not a pass
 * --------------------
 * The same rule governs a skipped test, and this script got it wrong until
 * `iamkayleb/bukay` proved the cost. Its one `[AC-5]` spec carried
 * `test.skip(isSundayInLagos(), ...)`. On Sunday 29 November 2026 the suite
 * ran, skipped that spec, exited 0, and the lane reported **passed** -- while
 * the criteria table in the very same evidence file said `[AC-5] NOT MET`. The
 * gate reads the verdict, not the table, so a criterion no browser had
 * exercised was recorded as proven, on a `required: true` lane. Every later
 * run, on days that were not Sundays, was red; the single green reading that
 * made the lane look healthy was the skip.
 *
 * So the verdict now agrees with the table it ships: if any `[AC-n]` criterion
 * is not met -- failed *or* skipped -- the run is `failed`. A criterion is met
 * only when a browser proved it, and a test that did not run proved nothing.
 *
 * Untagged tests are deliberately exempt. A spec that claims no criterion may
 * skip itself for a browser or a platform without failing a lane whose job is
 * to report on criteria.
 */

const fs = require('fs');

function arg(name, fallback = null) {
  const i = process.argv.indexOf(`--${name}`);
  return i !== -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const reportPath = arg('report');
const outPath = arg('out', 'ui-acceptance.json');
const specCount = Number(arg('spec-count', '0'));
const baseUrl = arg('base-url', '');
const runExit = Number(arg('run-exit', '1'));
const runUrl = arg('run-url', '');
const commit = arg('commit', '');

// Two patterns on purpose: `matchAll` needs the global flag, and `test()`
// on a global regex is stateful via lastIndex -- reusing one here would
// make every other title read as untagged.
const AC_TAG_ALL = /\[(AC-\d+)\]/g;
const AC_TAG_ANY = /\[AC-\d+\]/;

/** Walk Playwright's nested suite tree and yield one row per test. */
function* walk(suite, trail = []) {
  const here = suite.title ? [...trail, suite.title] : trail;
  for (const spec of suite.specs || []) {
    for (const test of spec.tests || []) {
      const results = test.results || [];
      // Playwright records a result per retry; the last one is the outcome.
      const last = results[results.length - 1] || {};
      yield {
        spec: spec.file || here[0] || 'unknown',
        title: spec.title || '(untitled)',
        status: last.status || 'unknown',
        error: (last.error && (last.error.message || last.error.value)) || null,
      };
    }
  }
  for (const child of suite.suites || []) yield* walk(child, here);
}

function emit(doc) {
  fs.writeFileSync(outPath, JSON.stringify(doc, null, 2) + '\n', 'utf8');
  return doc;
}

const base = {
  schema: 'workflows.ui-acceptance/v1',
  base_url: baseUrl,
  commit,
  run_url: runUrl,
  specs_discovered: specCount,
};

let report;
try {
  report = JSON.parse(fs.readFileSync(reportPath, 'utf8'));
} catch (err) {
  emit({
    ...base,
    status: 'not_run',
    reason: `playwright report unreadable: ${err.message}`,
    tests: { total: 0, passed: 0, failed: 0, skipped: 0 },
    criteria: [],
    failures: [],
  });
  // Unreadable evidence is a failure of the lane, not a passing run.
  process.exit(0);
}

const rows = [...walk({ suites: report.suites || [] })];

if (rows.length === 0) {
  emit({
    ...base,
    status: 'not_run',
    reason:
      specCount > 0
        ? `${specCount} spec file(s) were discovered but the run produced no tests`
        : 'no specs and no tests',
    tests: { total: 0, passed: 0, failed: 0, skipped: 0 },
    criteria: [],
    failures: [],
  });
  process.exit(0);
}

const tally = { total: rows.length, passed: 0, failed: 0, skipped: 0 };
for (const r of rows) {
  if (r.status === 'passed' || r.status === 'expected') tally.passed += 1;
  else if (r.status === 'skipped') tally.skipped += 1;
  else tally.failed += 1;
}

// One row per criterion. A criterion is met only when every test tagged with
// it passed: a criterion proven by two tests, one of which fails, is not met.
//
// `skipped` is kept distinct from `failed` so the table can say which it was.
// Both mean "not met" -- a skipped test proves nothing -- but a reader
// deserves to know whether a browser contradicted the criterion or never
// looked. A real failure outranks a skip when a criterion has several tests.
const byCriterion = new Map();
for (const r of rows) {
  const tags = [...r.title.matchAll(AC_TAG_ALL)].map((m) => m[1]);
  for (const id of tags) {
    const entry = byCriterion.get(id) || { id, spec: r.spec, tests: [], status: 'passed' };
    entry.tests.push({ title: r.title, status: r.status });
    if (r.status === 'passed' || r.status === 'expected') {
      // leaves whatever the criterion already is; a pass cannot rescue a miss
    } else if (r.status === 'skipped') {
      if (entry.status === 'passed') entry.status = 'skipped';
    } else {
      entry.status = 'failed';
    }
    byCriterion.set(id, entry);
  }
}

const criteria = [...byCriterion.values()].sort((a, b) =>
  Number(a.id.slice(3)) - Number(b.id.slice(3))
);

const failures = rows
  .filter((r) => !(r.status === 'passed' || r.status === 'expected' || r.status === 'skipped'))
  .map((r) => ({ spec: r.spec, title: r.title, error: r.error }));

// A criterion the run did not prove. Skipped counts: see the header.
const unmet = criteria.filter((c) => c.status !== 'passed');

// The runner's exit code is ground truth for "did the suite pass". The tally
// is how it passed. The criteria are what the lane exists to report. All three
// are consulted so a disagreement between them is visible rather than resolved
// silently in favour of the cheerful one -- which is precisely how a skipped
// criterion once shipped as a green `required` check.
const status =
  tally.failed === 0 && runExit === 0 && unmet.length === 0 ? 'passed' : 'failed';

emit({
  ...base,
  status,
  reason:
    status === 'passed'
      ? null
      : tally.failed > 0
        ? `${tally.failed} of ${tally.total} test(s) failed`
        : unmet.length > 0
          ? `${unmet.length} criterion(s) not proven: `
            + unmet.map((c) => `${c.id} (${c.status})`).join(', ')
          : `runner exited ${runExit} with no failing test recorded`,
  tests: tally,
  criteria,
  untagged_tests: rows.filter((r) => !AC_TAG_ANY.test(r.title)).length,
  failures,
});
