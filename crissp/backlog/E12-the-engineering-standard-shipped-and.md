# E12 · The engineering standard, shipped and enforced

Why: D-08: crissp ships the engineering standard (crissp/standards) to every project and grows its guards toward it. The
limits are the stricter ones, never a noqa, tests are written apart from the code and approved by the customer on what
they can judge (the UX/UI design, or the API/backend), the baselines stay in the existing JSON files, the git flow stays
as it was, the standard's guards and commands are built, crissp's own guard is kept and completed, and the standard is
guarded. Every planned item names the standards that apply, and crissp loads exactly those for it.

## E12-F1 · The standard in crissp: guarded, one source of limits, loaded per item       [todo]
Why        The standard is out of the agents' reach. Its limits and crissp's are one set, the stricter. Each item
           carries the rules that apply, and the agent gets exactly those when it picks the item up, not all 1,650
           lines.

### E12-F1-01 · The standard is guarded: agents cannot change it                         [review] [S]
Why        D-08 (8): "so make it guarded!" SEC-INT-001 says agents cannot write the standard, yet nothing in crissp's
           guard covered crissp/standards/.
What       crissp/standards/** becomes crissp's own file in a project (crissp repair --yes puts it back) and a gate: the
           agents' guard refuses their own tools' writes to it and shell writes past it, the tripwire reports one that
           got through, and the commit hook and crissp check refuse a changed standard without the product owner's
           crissp approve. Standards: SEC-INT-001, SEC-INT-003.
Done when  An Edit or Write of crissp/standards/04-api.md is refused with what to do instead; sed -i on it is refused; a
           commit that changes it stops until approved.
Tests      test_guards.py, test_gatekeep.py, test_tripwire.py
Depends    D-08

### E12-F1-02 · Each item names its standards; crissp loads exactly those                [review] [M]
Why        D-08: "Make sure we in the most optimal way load the standards for the items we need to build. So when you
           plan, the standards that apply should be marked to load via crissp in the Item." The standard is 1,650 lines;
           loading it all for every item costs every step of the session.
What       lib/standards.py reads the rules from crissp/standards (ID, level, text, chapter). The item tool gets a
           standards field (rule IDs such as MT-DB-002, families such as API-SEC-*, chapters such as 07; — when none),
           written as a Standards line. A new crissp tool standards answers exactly those rules' text, for refs or for
           an item. When a PBI is picked up (its id in the prompt, or the item tool moving it to doing), the practices
           hook adds its rules to the agent's context within the budget, and names the standards call for the rest.
           Standards: AI-SDLC-010.
Done when  An item written with standards "MT-DB-*, API-SEC-002" has a Standards line; standards for that item answers
           those rules' text and nothing else; an unknown ref is said; picking the item up puts its rules in front of
           the agent.
Tests      test_standards.py (new), test_server.py, test_practices.py
Depends    E12-F1-01

### E12-F1-03 · The standard says crissp's way where D-08 chose it                       [todo] [S]
Why        D-08 (2, 4, 5, 7): no noqa ever; the baselines stay in the existing JSON files; the git flow stays as it was;
           crissp's guard instead of a second hook. The standard also names a command that does not exist (crissp check
           --fast --changed) and a person's name in a template.
What       QA-SUP-001 and SEC-INT-005: a suppression is never allowed and does nothing; an exception is the product
           owner's approval (crissp approve), never an inline comment. crissp/baseline/ and crissp/exceptions/ become
           the existing files (crissp/testsuite/*baseline.json, approvals.json, accepted-risks.json, lint-
           exceptions.json). GOV-FLOW-002 and SEC-INT-003: the product owner pushes; signed commits, pull requests and
           CODEOWNERS are a project's own choice. templates/protect-paths-hook.py and claude-settings.json give way to
           crissp guard and the hooks crissp init writes. Template names generic. Standards: SEC-INT-*, QA-SUP-*, GOV-
           FLOW-*.
Done when  The standard names no noqa as allowed, no crissp/baseline/ or crissp/exceptions/ path, no command crissp
           lacks; test_private_names and test_generic_names pass on it.
Tests      test_standards.py (every path and command the standard names exists), test_private_names.py,
           test_generic_names.py
Depends    D-08

### E12-F1-04 · One source of limits, the stricter                                       [todo] [M]
Why        D-08 (1): "the stricter one". The standard's thresholds.toml and crissp's limits.py disagree (complexity 10
           vs 15, 50 vs 60 lines, 4 vs 6 parameters, nesting 3 vs 4, files 400 vs 500, components 200 vs 150 lines).
What       limits.py reads its numbers from crissp/standards/thresholds.toml, the stricter of both per limit (complexity
           and cognitive 10, 50 lines, 4 parameters, nesting 3, files 400, components 150 lines with at most 8 props, 5
           hooks, JSX depth 5); the ruff, ESLint, stylelint and lizard settings follow. Code that was within the old
           limits and is over the new ones is held per function in the existing baselines (it does not block, and only
           shrinks); new code meets the new limits at once. Standards: QA-SIM-001, QA-SIM-002, FE-CMP-001, 03-backend
           (size limits).
Done when  A new function with complexity 11 is refused; an old one at 12 is held and may only get simpler; limits.py
           holds no number of its own; crissp's own check stays green with the new baseline.
Tests      test_limits.py, test_ruff_limits.py, test_hook.py, the planted knots (lint/planted.py)
Depends    E12-F1-01

### E12-F1-05 · The standard ships with crissp and lands in every project                [todo] [S]
Why        D-08: crissp ships the standard to every project.
What       The wheel carries crissp/standards; crissp init lays it down in a new project and crissp repair --yes puts it
           back or brings a newer one, like CRISSP.md; the package test proves it is in the wheel and in a fresh
           project. The agents' rules (CLAUDE.md and AGENTS.md of the template) say to load an item's standards with the
           crissp tool standards instead of reading the folder. Standards: — (none).
Done when  uvx crissp init in an empty repository has crissp/standards; repair restores a removed chapter; the
           template's agent rules name the standards tool.
Tests      test_package.py, test_repair.py, test_init (test_cli.py)
Depends    E12-F1-01

## E12-F2 · Tests written apart from the code, approved by the customer                  [todo]
Why        When one agent writes both the code and its test, the test records what was built, not what was asked. A test
           agent writes the tests from the acceptance criteria; the implementing agent cannot change them; the customer
           approves them in a form they can judge: screens and journeys from the UX/UI design, or requests and answers
           for the API and backend.

## E12-F3 · crissp's guard completed: roles, protected paths, a check after every edit   [todo]
Why        crissp's guard stays (it reads shell commands properly and fails closed); what the standard's hook template
           covered that ours misses is added: the protected paths of the standard, per-role write limits, the
           destructive git and shell commands, and the fast gates after every edit.

## E12-F4 · Quality guards: simpler code that stays simple                               [todo]
Why        The standard's simplicity rules as checks: no boolean flag parameters, an alarm on growing shared code,
           expiring feature flags, a hotspot report (churn × complexity) and the config hash in the release certificate.

## E12-F5 · Architecture guards: layers, boundaries, no cycles                           [todo]
Why        Dependencies point inward, modules talk only through each other's api, no cycles, shared code stays generic:
           checked on every change and drawn on the Architecture page, the basis for planning a better structure.

## E12-F6 · Security and API guards: threat model, attack surface, the contract          [todo]
Why        The threat model and the attack-surface inventory exist, stay fresh and cover every route and outbound host;
           the API spec is linted, checked for breaking changes, declares auth and permission per operation, and is
           fuzzed against the running service.

## E12-F7 · Frontend guards: strict types, small components, safe headers, accessible    [todo]
Why        The frontend rules as checks: tsconfig strict, component limits (props, hooks, JSX depth), the security
           headers and CSP of the running app, WCAG 2.2 AA with axe, and performance budgets.

## E12-F8 · Data, tenancy and identity guards                                            [todo]
Why        A tenant leak is the worst bug: repositories require the tenant, RLS is on and forced, an isolation suite
           proves it; the data catalog covers the schema with retention; permissions live in one registry with policy
           tests; the audit chain verifies.

## E12-F9 · Release evidence and compliance                                              [todo]
Why        One command (crissp evidence) gathers per release what an auditor or a client's risk function asks: the
           certificate, SBOMs, signatures and provenance, guard results, threat model, data catalog, exceptions and
           accepted risks; the compliance scope is recorded per product.
