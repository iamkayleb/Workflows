'use strict';

/**
 * A finished round must report as finished.
 *
 * Background
 * ==========
 * Three agent rounds on `iamkayleb/bukay` completed their work and reported
 * `0/13`, `0/11` and `0/10` tasks complete. One of them accumulated 210
 * commits because the loop could not tell it had already finished.
 *
 * `post_completion_comment.js` extracts the agent's checked boxes and posts
 * them as a comment. Its own docstring states the contract:
 *
 *   > The posted comment will be picked up by fetchConnectorCheckboxStates in
 *   > agents_pr_meta_update_body.js and merged into the Automated Status
 *   > Summary.
 *
 * Two independent breaks on that path:
 *
 *   1. The writer marks the comment `<!-- agent-completion-checkpoint -->`.
 *      The reader looked for `<!-- codex-completion-checkpoint -->`. A rename
 *      reached the writer and keepalive_loop.js, not the reader.
 *
 *   2. The reader filters comments to an allow-list of bot logins. bukay's
 *      automation posts as `workflows-phase-2[bot]`, which appears in no
 *      registry here, so its comments were dropped before parsing.
 *
 * Either alone is enough to make a completed round read as zero. Both failed
 * silently: the allow-list returned an empty set rather than reporting that it
 * could not identify the author, and the marker mismatch also disabled the
 * unauthorized-author warning that exists to catch exactly this.
 *
 * The fixtures below use the real shape observed on bukay PR #570.
 */

const test = require('node:test');
const assert = require('node:assert/strict');

const {
  parseConnectorCheckboxStatesFromComments,
  findUnauthorizedCompletionAuthors,
} = require('../agents_pr_meta_update_body.js');

/** A checkpoint comment as bukay's automation actually posts it. */
function checkpoint({ login = 'workflows-phase-2[bot]', type = 'Bot', marker = 'agent' } = {}) {
  return {
    user: { login, type },
    body: [
      `<!-- ${marker}-completion-checkpoint -->`,
      '## ✅ Codex Completion Checkpoint',
      '',
      '**Iteration:** 3',
      '',
      '- [x] Add `app/api/clients/route.ts` with `GET` listing the tenant clients',
      '- [x] Reject a duplicate phone for the same tenant with HTTP 409',
      '- [x] Add `app/(app)/clients/clients-list.tsx` rendering the list',
    ].join('\n'),
  };
}

test('a checkpoint from the installation own GitHub App reaches the counter', () => {
  const states = parseConnectorCheckboxStatesFromComments([checkpoint()], null);
  assert.equal(
    states.size, 3,
    'the checkpoint was dropped, so a finished round still reports 0/N',
  );
});

test('the legacy marker spelling is still honoured', () => {
  // Comments already posted on open pull requests carry whichever spelling was
  // current when they were written; those rounds must not become unreadable.
  const states = parseConnectorCheckboxStatesFromComments(
    [checkpoint({ marker: 'codex' })], null,
  );
  assert.equal(states.size, 3);
});

test('an allow-listed bot still works', () => {
  const states = parseConnectorCheckboxStatesFromComments(
    [checkpoint({ login: 'github-actions[bot]' })], null,
  );
  assert.equal(states.size, 3);
});

test('a human cannot report completion', () => {
  // The marker is written by this repository's own script. A person pasting one
  // is claiming work they did not do, and the counter must not believe it.
  const states = parseConnectorCheckboxStatesFromComments(
    [checkpoint({ login: 'some-person', type: 'User' })], null,
  );
  assert.equal(states.size, 0);
});

test('an unknown bot is accepted but still reported', () => {
  // Accepting it is what fixes the counter; reporting it is what keeps the
  // acceptance visible rather than silent.
  const comments = [checkpoint()];
  assert.equal(parseConnectorCheckboxStatesFromComments(comments, null).size, 3);
  assert.deepEqual(findUnauthorizedCompletionAuthors(comments), ['workflows-phase-2[bot]']);
});

test('the unauthorized-author scan sees the marker the writer actually uses', () => {
  // This scan was dead for the same reason the counter was: it looked for a
  // marker nothing writes.
  assert.deepEqual(
    findUnauthorizedCompletionAuthors([checkpoint({ login: 'rogue[bot]' })]),
    ['rogue[bot]'],
  );
});

test('comments without a checkpoint are untouched', () => {
  const states = parseConnectorCheckboxStatesFromComments([
    { user: { login: 'workflows-phase-2[bot]', type: 'Bot' },
      body: '## Keepalive Loop Status\n\n- [x] not a checkpoint' },
  ], null);
  assert.equal(states.size, 0, 'only marked checkpoints may report completion');
});
