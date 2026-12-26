'use strict';

// Intake copies the whole source issue into a collapsed "Full Issue Text"
// block on the PR. Its boxes are never ticked, so keepalive must not count them
// as extra PR work, or a finished PR never reaches tasks-complete and never
// gets `automerge` (iamkayleb/splitwise#81).

const test = require('node:test');
const assert = require('node:assert/strict');

const { parseKeepaliveChecklistSections, countCheckboxes } = require('../keepalive_loop.js');

function prBody({ visibleTicked = true, extra = '' } = {}) {
  const box = visibleTicked ? 'x' : ' ';
  return [
    '<!-- auto-status-summary:start -->',
    '## Automated Status Summary',
    '#### Tasks',
    `- [${box}] Add \`src/lib/csv.ts\` with \`expensesCsv\``,
    `- [${box}] Add \`src/lib/csv.test.ts\``,
    '#### Acceptance criteria',
    `- [${box}] [AC-1] The file downloads`,
    '<!-- auto-status-summary:end -->',
    '',
    '<details>',
    '<summary>Full Issue Text</summary>',
    '',
    '## Tasks',
    '- [ ] Add `src/lib/csv.ts` with `expensesCsv`',
    '- [ ] Add `src/lib/csv.test.ts`',
    '## Acceptance Criteria',
    '- [ ] [AC-1] The file downloads',
    '</details>',
    extra,
  ].join('\n');
}

function counts(body) {
  const sections = parseKeepaliveChecklistSections(body);
  return countCheckboxes([sections.tasks, sections.acceptance].filter(Boolean).join('\n'));
}

test('the collapsed issue copy adds no extra PR tasks', () => {
  const sections = parseKeepaliveChecklistSections(prBody());
  assert.doesNotMatch(sections.tasks, /Additional PR tasks/);
});

test('a PR with every visible box ticked counts as complete', () => {
  const result = counts(prBody());
  assert.equal(result.unchecked, 0);
  assert.equal(result.total, 3);
});

test('unticked visible boxes are still counted', () => {
  assert.equal(counts(prBody({ visibleTicked: false })).unchecked, 3);
});

test('a visible unticked box outside the summary is still extra PR work', () => {
  const sections = parseKeepaliveChecklistSections(
    prBody({ extra: '\n- [ ] Reviewer asked: rename `src/lib/csv.ts` export' }),
  );
  assert.match(sections.tasks, /Additional PR tasks/);
  assert.match(sections.tasks, /Reviewer asked/);
});

test('boxes after the collapsed block closes are visible again', () => {
  const body = prBody().replace('</details>', '</details>\n\n- [ ] Follow-up in `src/App.tsx`');
  assert.match(parseKeepaliveChecklistSections(body).tasks, /Follow-up in/);
});

test('a collapsed section with any other title still counts as PR work', () => {
  const body = prBody({
    extra: '\n<details>\n<summary>Reviewer follow-up</summary>\n\n- [ ] Check `src/lib/csv.ts` quoting\n</details>',
  });
  assert.match(parseKeepaliveChecklistSections(body).tasks, /Check `src\/lib\/csv.ts` quoting/);
});
