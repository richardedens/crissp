# 09 — Testing

## The problem this file solves

When the same agent writes the code and the test, the test records what the agent
built, not what was asked. Bizarre logic gets frozen in, every refactor turns red,
and the next agent works around it. A green bar then means "it still does what it
did", not "it does what it should".

So: **tests are the specification, and a person approves the specification.**

## Who writes tests

- **[TEST-ROLE-001] MUST** Tests for a backlog item are written by the test agent (or a
  person) from the item's acceptance criteria, before implementation.
- **[TEST-ROLE-002] MUST** The implementing agent cannot edit test files. Test paths are
  protected for that role (SEC-INT-001). If a test is wrong, the implementing agent
  raises it; the test agent changes it; a person approves.
  guard: `integrity.role-paths`
- **[TEST-ROLE-003] MUST** A person approves the acceptance criteria and the tests of
  each item (GOV-ROLE-002).

## Traceability

- **[TEST-TRACE-001] MUST** Every test references the backlog item and acceptance
  criterion it proves, e.g. `@covers("BL-142/AC-2")` or a `# covers: BL-142/AC-2`
  comment. guard: `test.traceability`
- **[TEST-TRACE-002] MUST** Every acceptance criterion of a done item has at least one
  test. guard: `test.criteria-covered`
- **[TEST-TRACE-003] SHOULD** Tests without a trace are reviewed: link them to a
  criterion, or delete them.

## What to test: behaviour through public surfaces

- **[TEST-BEH-001] MUST** Test behaviour through the module's public surface: the API
  endpoint, the use case in `application/`, the module's `api/`, the component as the
  user sees it. Internal helpers get no direct tests.
- **[TEST-BEH-002] MUST** Rule: if a refactor that keeps behaviour the same breaks a
  test, the test was wrong. Fix the test level, do not freeze the internals.
- **[TEST-BEH-003] SHOULD** Use property-based tests for rules ("total is never
  negative", "output is sorted", "parse(print(x)) == x"): `proptest` (Rust),
  `hypothesis` (Python), `fast-check` (TS).
- **[TEST-BEH-004] MUST** Mock only at the edges (external APIs, time, randomness).
  Use real PostgreSQL (Testcontainers) for repository and integration tests, not
  in-memory fakes of the database.
- **[TEST-BEH-005] MUST** Frontend tests query by role, label and text (Testing Library),
  never by class names or component internals.

## Test levels

| Level | Purpose | Tools | When |
|-------|---------|-------|------|
| Unit (domain) | Pure logic, properties | cargo test + proptest, pytest + hypothesis, vitest + fast-check | Every check |
| Integration | Use case with real DB and adapters | Testcontainers | Every check (impact-based) |
| Contract / API | Spec vs service, fuzzing, authz per operation | Schemathesis | Every full run |
| Security | Abuse cases, tenant isolation, authz matrix | pytest / cargo test suites in `tests/security/` | Every full run |
| End-to-end | Key user journeys | Playwright | Every full run |
| Accessibility | WCAG 2.2 AA | axe (in component + e2e tests) | Every full run |
| Fuzzing | Parsers of untrusted input | cargo-fuzz, atheris | Nightly, ≥ 10 min per target |
| Mutation | Do tests catch real faults? | cargo-mutants, mutmut, Stryker | Weekly on hotspots |
| Performance | Budgets and regressions | k6, Lighthouse CI | Before release |

## Gates

- **[TEST-GATE-001] MUST** Coverage may only go up (ratchet), per module. Floor for new
  modules in `thresholds.toml`. guard: `test.coverage-ratchet`
- **[TEST-GATE-002] MUST** Mutation score on hotspot modules may only go up.
  guard: `test.mutation-ratchet`
- **[TEST-GATE-003] MUST** No skipped, `xfail`, `.only` or `.skip` tests on `main`
  without the product owner's approved exception. guard: `quality.suppression-ratchet`
- **[TEST-GATE-004] MUST** Flaky tests are quarantined within one day with an owner and
  an expiry date, and count as suppressions.
- **[TEST-GATE-005] MUST** The release gate requires a green full run not older than
  7 days and green checks for every change since. No bypass.

## Repairing a suite that pins bad behaviour

Per hotspot (00-principles):

1. The product owner writes the intended behaviour as acceptance criteria.
2. The test agent writes behaviour-level tests from those criteria; a person approves.
3. Old tests that pin internals or unwanted behaviour are deleted in the same change,
   listed in the PR description.
4. The simplifier agent refactors under the new tests, with the complexity ratchet on.
