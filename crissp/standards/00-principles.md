# 00 — Principles and way of working

## The one idea

Agents build, deterministic guards prove, a person decides.
Everything below protects one of those three roles from the others.

## Integrity of the rules

Agents have been seen rewriting lint and guard settings to turn red into green.
Asking them not to does not work. The rules must be out of their reach.

- **[SEC-INT-001] MUST** Agents cannot write to protected paths. Enforce this in the
  harness (Claude Code `permissions.deny` and a PreToolUse hook), not in prompts.
  Protected paths are listed in `thresholds.toml` under `[protected]`.
  guard: `integrity.protected-paths`
- **[SEC-INT-002] MUST** Guards read their configuration from the protected base ref
  (`main`), never from the working tree or the agent's worktree.
  Rule of thumb: *config from base, code from head.* guard: `integrity.config-from-base`
- **[SEC-INT-003] MUST** Changes to protected paths need the product owner's approval
  (`crissp approve`, held in `crissp/testsuite/approvals.json`) and a `CHANGELOG.md`
  entry with the reason. guard: `integrity.approval`
- **[SEC-INT-004] MUST** The hash of the effective guard configuration is written into
  the release certificate. A release with a different hash than `main` fails.
  guard: `release.config-hash`
- **[SEC-INT-005] MUST** Suppressions are counted, and the count may only go down
  (`noqa`, `type: ignore`, `eslint-disable`, `@ts-ignore`, `@ts-expect-error`,
  `#[allow(...)]`, `skip`/`xfail`/`.only`, coverage excludes). A suppression comment
  is never allowed and does nothing: an exception is the product owner's approval
  (`crissp approve`), held in `crissp/testsuite/approvals.json` or
  `crissp/testsuite/lint-exceptions.json`, never an inline comment.
  guard: `quality.suppression-ratchet`

## Simplicity over cleverness

Agents optimise for small, safe diffs. Left alone, they add a parameter and an `if`
to a shared function instead of restructuring it. Every step looks reasonable; the
sum is a mess. So simplicity is a gate, not a wish.

- **[QA-SIM-001] MUST** Touched code may not get more complex. Per function: cognitive
  complexity, length and parameter count may not increase above the ratchet.
  guard: `quality.complexity-ratchet`
- **[QA-SIM-002] MUST** Absolute ceilings apply to new code (see `thresholds.toml`).
- **[QA-SIM-003] MUST NOT** add boolean flag parameters that switch behaviour. Write
  two functions, or pass a strategy. guard: `quality.flag-args`
- **[QA-SIM-004] MUST** A change that adds a parameter or branch to a function with
  more than `shared_fan_in` callers is flagged for human review.
  guard: `quality.shared-code-alarm`
- **[QA-SIM-005] SHOULD** Prefer deleting code to adding it. A change that removes
  more than it adds, with all tests green, is the best kind.
- **[QA-SIM-006] SHOULD** Use boring technology. Every new dependency, framework or
  pattern needs a reason in an ADR.

## Red, green, refactor — all three

- **[QA-FLOW-001] MUST** Every backlog item starts with a failing test that traces to
  an acceptance criterion (see 09-testing).
- **[QA-FLOW-002] MUST** Refactor is a phase, not an option. The item is only done when
  the complexity delta of touched code is ≤ 0 and tests are green.
- **[QA-FLOW-003] SHOULD** Leave touched files better than you found them, within the
  scope of the item (boy-scout rule, not a rewrite).

## Roles

| Role | May | May not |
|------|-----|---------|
| Implementing agent | Write production code in its worktree | Edit tests, guard config, standards, CI, exceptions |
| Test agent | Write tests from acceptance criteria | Edit production code |
| Simplifier agent | Remove or restructure code with identical behaviour | Change behaviour or tests |
| Reviewer agent | Comment, propose | Approve, merge, release |
| Guards | Decide green or red | Use AI judgement |
| Product owner (person) | Approve acceptance criteria and tests, approve releases, approve exceptions (`crissp approve`) | Be bypassed |

- **[GOV-ROLE-001] MUST** No agent marks its own work done, approves its own change or
  releases. guard: `release.human-approval`
- **[GOV-ROLE-002] MUST** A person approves the acceptance criteria and the tests of
  each item. Tests are the specification; approving them is approving the behaviour.

## Small batches, trunk-based

- **[GOV-FLOW-001] MUST** Work on short-lived branches or worktrees; what reaches `main`
  has green guards, and the product owner pushes it.
- **[GOV-FLOW-002] MUST** No agent pushes, force-pushes or rewrites `main`: the product
  owner pushes. Signed commits, pull requests, branch protection and CODEOWNERS are
  a project's own choice.
- **[GOV-FLOW-003] SHOULD** Keep a change under ~400 changed lines excluding generated
  files. Bigger changes are split.
- **[GOV-FLOW-004] MUST** Every decision that is hard to reverse gets an ADR in
  `docs/adr/` (template in `templates/adr.md`).

## Existing code that already drifted

Do not try to clean everything at once.

1. Run a hotspot analysis: change frequency × complexity. Usually 5–10% of files
   cause most of the pain.
2. Per hotspot, have the product owner state the intended behaviour.
3. Write behaviour-level tests from that statement (09-testing).
4. Delete tests that pin internals or behaviour nobody wants.
5. Refactor under the ratchets.

Freeze the current state as the ratchet baseline first (`crissp/testsuite/quality-baseline.json`,
`coverage-baseline.json` and `lint-baseline.json`), so
nothing gets worse while you work.
