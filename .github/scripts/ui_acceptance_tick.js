'use strict';

/**
 * Tick the acceptance-criteria boxes a passing browser test proved.
 *
 * WHY. The UI acceptance lane already records, per `[AC-n]`, whether every
 * Playwright test tagged with it passed (`ui-acceptance.json`, `criteria[]`).
 * Nothing carried that back to the PR: an agent finished, the lane proved
 * AC-1 and AC-2, and the boxes stayed empty because the only tickers were the
 * agent's own claim and a commit-to-task match. On iamkayleb/splitwise four
 * PRs in a row were merged with their criteria unticked (2026-12-24/25),
 * which leaves "is this done?" to a person reading tests.
 *
 * RULES.
 *   - Only a criterion whose status is `passed` is ticked. Skipped or failed
 *     proves nothing.
 *   - Only boxes are ticked, never unticked: a later regression is the lane's
 *     red verdict to report, not a checkbox to rewrite.
 *   - Every unticked `- [ ] [AC-n] ...` line is ticked, wherever it sits, so
 *     the status summary and the pasted issue copy agree.
 *   - Lines inside fenced code blocks are left alone.
 */

const CHECKBOX_AC = /^(\s*(?:[-*+]|\d+[.)])\s*)\[ \](\s*\[(AC-\d+)\])/;
const FENCE = /^\s*(```|~~~)/;

function provenIds(evidence) {
  const criteria = Array.isArray(evidence && evidence.criteria) ? evidence.criteria : [];
  return new Set(
    criteria
      .filter((c) => c && c.status === 'passed' && /^AC-\d+$/.test(String(c.id)))
      .map((c) => String(c.id)),
  );
}

function tickProvenCriteria(body, evidence) {
  const proven = provenIds(evidence);
  const ticked = [];
  if (!proven.size || typeof body !== 'string') {
    return { body: typeof body === 'string' ? body : '', ticked };
  }
  let inFence = false;
  const lines = body.split('\n').map((line) => {
    if (FENCE.test(line)) {
      inFence = !inFence;
      return line;
    }
    if (inFence) return line;
    const match = line.match(CHECKBOX_AC);
    if (!match || !proven.has(match[3])) return line;
    if (!ticked.includes(match[3])) ticked.push(match[3]);
    return line.replace(CHECKBOX_AC, '$1[x]$2');
  });
  return { body: lines.join('\n'), ticked };
}

/**
 * github-script entry point. Skips, with a stated reason, anything that is not
 * a same-repository pull request still at the commit the lane tested.
 */
async function run({ github, context, core, evidence }) {
  const pr = context.payload.pull_request;
  if (!pr) return core.info('Not a pull request; nothing to tick.');
  if (pr.head.repo && pr.base.repo && pr.head.repo.full_name !== pr.base.repo.full_name) {
    return core.info('Pull request from a fork; the token cannot edit it.');
  }
  const { owner, repo } = context.repo;
  const { data: live } = await github.rest.pulls.get({ owner, repo, pull_number: pr.number });
  if (live.head.sha !== pr.head.sha) {
    return core.info(`PR moved to ${live.head.sha} after the tested ${pr.head.sha}; not ticking.`);
  }
  const result = tickProvenCriteria(live.body || '', evidence);
  if (!result.ticked.length || result.body === (live.body || '')) {
    return core.info('No unticked box for a proven criterion.');
  }
  await github.rest.pulls.update({ owner, repo, pull_number: pr.number, body: result.body });
  core.info(`Ticked ${result.ticked.join(', ')} from passing browser tests.`);
  await core.summary
    .addRaw(`Ticked ${result.ticked.join(', ')} on the PR: each was proven by passing browser tests.\n`)
    .write();
}

module.exports = { tickProvenCriteria, provenIds, run };
