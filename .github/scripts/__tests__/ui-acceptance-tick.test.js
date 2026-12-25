'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const { tickProvenCriteria, run } = require('../ui_acceptance_tick.js');

const evidence = (rows) => ({ criteria: rows.map(([id, status]) => ({ id, status })) });

const BODY = [
  '<!-- auto-status-summary:start -->',
  '#### Acceptance criteria',
  '- [ ] [AC-1] A person sees Ada paid ₦9,000.00',
  '- [ ] [AC-2] A group with no expenses shows no section',
  '- [ ] [AC-3] unit test asserts the sums',
  '<!-- auto-status-summary:end -->',
  '## Acceptance Criteria',
  '- [ ] [AC-1] A person sees Ada paid ₦9,000.00',
  '- [x] [AC-2] A group with no expenses shows no section',
].join('\n');

test('ticks every unticked box of a passed criterion, in both copies', () => {
  const out = tickProvenCriteria(BODY, evidence([['AC-1', 'passed'], ['AC-2', 'passed']]));
  assert.deepEqual(out.ticked, ['AC-1', 'AC-2']);
  assert.equal((out.body.match(/- \[x\] \[AC-1\]/g) || []).length, 2);
  assert.equal((out.body.match(/- \[x\] \[AC-2\]/g) || []).length, 2);
  assert.match(out.body, /- \[ \] \[AC-3\]/);
});

test('a failed or skipped criterion is never ticked', () => {
  const out = tickProvenCriteria(BODY, evidence([['AC-1', 'failed'], ['AC-3', 'skipped']]));
  assert.deepEqual(out.ticked, []);
  assert.equal(out.body, BODY);
});

test('never unticks a box, whatever the evidence says', () => {
  const out = tickProvenCriteria(BODY, evidence([['AC-2', 'failed']]));
  assert.match(out.body, /- \[x\] \[AC-2\]/);
});

test('lines inside a code fence are left alone', () => {
  const body = ['```', '- [ ] [AC-1] example', '```', '- [ ] [AC-1] real'].join('\n');
  const out = tickProvenCriteria(body, evidence([['AC-1', 'passed']]));
  assert.equal(out.body, ['```', '- [ ] [AC-1] example', '```', '- [x] [AC-1] real'].join('\n'));
});

test('does not confuse AC-1 with AC-10', () => {
  const body = '- [ ] [AC-10] ten\n- [ ] [AC-1] one';
  const out = tickProvenCriteria(body, evidence([['AC-1', 'passed']]));
  assert.equal(out.body, '- [ ] [AC-10] ten\n- [x] [AC-1] one');
});

test('missing or malformed evidence changes nothing', () => {
  assert.equal(tickProvenCriteria(BODY, null).body, BODY);
  assert.equal(tickProvenCriteria(BODY, { criteria: 'x' }).body, BODY);
});

function fakeGithub({ liveSha, body }) {
  const calls = [];
  return {
    calls,
    rest: {
      pulls: {
        get: async () => ({ data: { head: { sha: liveSha }, body } }),
        update: async (args) => calls.push(args),
      },
    },
  };
}

const core = {
  info: () => {},
  summary: { addRaw() { return this; }, async write() {} },
};

function ctx(sha, headRepo = 'o/r') {
  return {
    repo: { owner: 'o', repo: 'r' },
    payload: {
      pull_request: {
        number: 7,
        head: { sha, repo: { full_name: headRepo } },
        base: { repo: { full_name: 'o/r' } },
      },
    },
  };
}

test('run updates the PR body at the tested commit', async () => {
  const github = fakeGithub({ liveSha: 'abc', body: BODY });
  await run({ github, context: ctx('abc'), core, evidence: evidence([['AC-1', 'passed']]) });
  assert.equal(github.calls.length, 1);
  assert.match(github.calls[0].body, /- \[x\] \[AC-1\]/);
});

test('run refuses when the PR moved past the tested commit', async () => {
  const github = fakeGithub({ liveSha: 'newer', body: BODY });
  await run({ github, context: ctx('abc'), core, evidence: evidence([['AC-1', 'passed']]) });
  assert.equal(github.calls.length, 0);
});

test('run skips a fork pull request', async () => {
  const github = fakeGithub({ liveSha: 'abc', body: BODY });
  await run({ github, context: ctx('abc', 'fork/r'), core, evidence: evidence([['AC-1', 'passed']]) });
  assert.equal(github.calls.length, 0);
});
