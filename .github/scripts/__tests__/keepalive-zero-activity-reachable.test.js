'use strict';

/**
 * The zero-activity stop must be reachable.
 *
 * Background
 * ==========
 * `keepalive_loop.js` has a guard for the case this is written about: several
 * consecutive rounds that change no files and complete no tasks are treated as
 * an infrastructure failure, and the loop stops with
 * `zero-activity-infrastructure`.
 *
 * The guard is wired into the decision chain. It never fired, because its
 * precondition could not be met:
 *
 *     const zeroActivityCandidate =
 *       actionRunsAgent &&
 *       currentIteration > 0 &&      // <- here
 *       agentFilesChanged === 0 && ...
 *
 * `currentIteration` advances only when `runResult === 'success'`:
 *
 *     if (action === 'run' || action === 'fix') {
 *       if (runResult === 'success') {
 *         nextIteration = currentIteration + 1;
 *
 * A loop whose runs are skipped or failed therefore sits at iteration 0 for
 * ever. The candidate is never true, the counter never increments, and the
 * stop that exists for precisely that situation is unreachable. bukay's rounds
 * reported `run (agent-run-skipped)` at `0/12` indefinitely.
 *
 * A safety net whose precondition cannot be met is the same defect as a check
 * that cannot fail: it reports nothing and reads as healthy.
 *
 * The fix consults the attempt history, which records every agent run whatever
 * its outcome, so "has an agent run before" no longer means "has an agent run
 * succeeded before".
 */

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const SOURCE = fs.readFileSync(
  path.resolve(__dirname, '..', 'keepalive_loop.js'),
  'utf8',
);

/** The expression that decides whether a round counts as zero-activity. */
function candidateExpression() {
  const start = SOURCE.indexOf('const zeroActivityCandidate =');
  assert.notEqual(start, -1, 'the zero-activity candidate is gone');
  const end = SOURCE.indexOf(';', start);
  return SOURCE.slice(start, end);
}

test('the guard does not depend on the success-only iteration counter', () => {
  assert.doesNotMatch(
    candidateExpression(),
    /currentIteration\s*>\s*0/,
    'gating on currentIteration makes the stop unreachable whenever runs are '
    + 'skipped or failed, which is exactly when it is needed',
  );
});

test('the guard consults the attempt history instead', () => {
  const expr = candidateExpression();
  assert.match(expr, /hasRunAgentBefore/);
  // And that flag must be built from attempts, not from the iteration alone.
  const decl = SOURCE.slice(
    SOURCE.indexOf('const priorAgentRuns'),
    SOURCE.indexOf('const zeroActivityCandidate'),
  );
  assert.match(decl, /previousState\?\.attempts/);
  assert.match(decl, /AGENT_EXECUTION_ACTIONS/);
});

test('a skipped or failed run still records an attempt', () => {
  // The fix rests on this: if skipped runs were not recorded, the attempt
  // history would be as blind as the iteration counter was.
  assert.match(SOURCE, /newState\.attempts = updateAttemptHistory\(/);
  const entry = SOURCE.slice(
    SOURCE.indexOf('const attemptEntry'),
    SOURCE.indexOf('newState.attempts = updateAttemptHistory('),
  );
  // The builder takes `runResult`; it is serialised as `run_result`. Verified
  // against bukay PR #570, whose persisted state records
  //   {"iteration":1,"action":"run","reason":"agent-run-skipped","run_result":"skipped"}
  // -- a skipped run, with action `run`, which is what priorAgentRuns counts.
  assert.match(entry, /runResult/, 'the attempt entry must record the outcome');
  assert.match(entry, /action,/, 'and the action, which is what the filter reads');
});

test('the stop it guards is still wired into the decision chain', () => {
  // A reachable precondition is worth nothing if the branch was removed.
  assert.match(SOURCE, /else if \(shouldStopForZeroActivity\)/);
  assert.match(SOURCE, /reason = 'zero-activity-infrastructure'/);
});

test('the threshold is more than one round', () => {
  // One quiet round is normal -- an agent can spend a round reading. Stopping
  // on the first would make the loop useless in the other direction.
  const m = SOURCE.match(/const zeroActivityThreshold = (\d+)/);
  assert.ok(m, 'the threshold is gone');
  assert.ok(Number(m[1]) >= 2, `threshold is ${m[1]}, which stops on a single quiet round`);
});
