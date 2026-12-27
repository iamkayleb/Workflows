'use strict';

// Keepalive keeps its memory (round number, "verified: yes") in a state note
// inside its own PR comment, and only trusts notes signed by known bot logins.
// This fork's keepalive signs as its own GitHub App, `workflows-phase-2[bot]`.
// While that login was missing from the trusted lists, every round discarded
// the previous round's note and started from nothing: splitwise #81 passed
// verification twice and was asked to verify a third time instead of stopping
// with tasks-complete and taking the `automerge` label.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const FORK_APP = 'workflows-phase-2[bot]';
const { loadKeepaliveState, isTrustedKeepaliveStateComment } = require('../keepalive_state.js');
const challengeDue = require('../keepalive_challenge_due.js');
const { findUnauthorizedCompletionAuthors } = require('../agents_pr_meta_update_body.js');

const SUMMARY = '<!-- keepalive-loop-summary -->';
const state = { trace: '', iteration: 1, verification: { status: 'done', last_result: 'success' } };
const stateComment = (login, type = 'Bot') => ({
  id: 1,
  user: { login, type },
  body: `${SUMMARY}\n## Keepalive Loop Status\n<!-- keepalive-state:v1 ${JSON.stringify(state)} -->`,
});
const githubWith = (comments) => ({
  paginate: async () => comments,
  rest: { issues: { listComments: async () => ({ data: comments }) } },
});
const context = { repo: { owner: 'o', repo: 'r' } };

test('keepalive reads back the state its own fork App wrote', async () => {
  const loaded = await loadKeepaliveState({ github: githubWith([stateComment(FORK_APP)]), context, prNumber: 81 });
  assert.equal(loaded.state.verification?.status, 'done');
  assert.equal(loaded.commentId, 1);
});

test('an unknown bot or a user account wearing the App name is still not trusted', async () => {
  for (const comment of [stateComment('some-other-app[bot]'), stateComment(FORK_APP, 'User')]) {
    assert.equal(isTrustedKeepaliveStateComment(comment), false);
    const loaded = await loadKeepaliveState({ github: githubWith([comment]), context, prNumber: 81 });
    assert.deepEqual(loaded.state, {});
  }
});

test('the authority-challenge reader trusts the same App', () => {
  assert.equal(challengeDue.isTrustedKeepaliveStateComment(stateComment(FORK_APP)), true);
  assert.equal(challengeDue.isTrustedKeepaliveStateComment(stateComment('some-other-app[bot]')), false);
});

test('completion checkpoints from the fork App raise no "not authorized" warning', () => {
  const marker = '<!-- keepalive-completion-checkpoint -->';
  const src = fs.readFileSync(path.join(__dirname, '..', 'agents_pr_meta_update_body.js'), 'utf8');
  const real = (src.match(/const COMPLETION_COMMENT_MARKER = '([^']+)'/) || [])[1] || marker;
  const comments = [{ user: { login: FORK_APP, type: 'Bot' }, body: `${real}\n- [x] done` }];
  assert.deepEqual(findUnauthorizedCompletionAuthors(comments), []);
});

test('the summary writer is named from the App token that was minted, not typed in', () => {
  const root = path.join(__dirname, '..', '..', '..', 'templates', 'consumer-repo', '.github', 'workflows');
  for (const [file, prefix] of [['agents-81-gate-followups.yml', 'summary'], ['agents-keepalive-loop-reporter.yml', 'reporter']]) {
    const text = fs.readFileSync(path.join(root, file), 'utf8');
    const block = text.slice(text.indexOf('KEEPALIVE_SUMMARY_WRITER:'), text.indexOf('KEEPALIVE_SUMMARY_WRITER:') + 600);
    assert.ok(block.includes(`steps.${prefix}_workflows_app_token.outputs.app-slug`), `${file} names the WORKFLOWS_APP by its slug`);
    // A `#` line inside the folded value becomes part of the login (it did once:
    // the writer read "# The comment is authored by... workflows-phase-2[bot]").
    const value = block.split('\n').slice(1).find((line) => line.trim());
    assert.ok(value.trim().startsWith('${{'), `${file}: the writer value starts with the expression, not ${value.trim()}`);
    assert.ok(!block.includes("outputs.token != '' &&\n              'stranske-keepalive[bot]'"), `${file} no longer hardcodes the writer`);
  }
});
