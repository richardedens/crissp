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

### E12-F1-01 · The standard is guarded: agents cannot change it                         [done] [S]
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

### E12-F1-02 · Each item names its standards; crissp loads exactly those                [done] [M]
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

### E12-F1-03 · The standard says crissp's way where D-08 chose it                       [done] [S]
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

### E12-F1-04 · One source of limits, the stricter                                       [done] [M]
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

### E12-F1-05 · The standard ships with crissp and lands in every project                [done] [S]
Why        D-08: crissp ships the standard to every project.
What       The wheel carries crissp/standards; crissp init lays it down in a new project and crissp repair --yes puts it
           back or brings a newer one, like CRISSP.md; the package test proves it is in the wheel and in a fresh
           project. The agents' rules (CLAUDE.md and AGENTS.md of the template) say to load an item's standards with the
           crissp tool standards instead of reading the folder. Standards: — (none).
Done when  uvx crissp init in an empty repository has crissp/standards; repair restores a removed chapter; the
           template's agent rules name the standards tool.
Tests      test_package.py, test_repair.py, test_init (test_cli.py)
Depends    E12-F1-01

### E12-F1-06 · A product upgrades to stricter limits without going red on old code      [review] [M]
Why        E12-F1-04 made the limits the stricter of the standard's and crissp's (complexity 10, 50 lines, 4 parameters,
           nesting 3, files 400). crissp's own code over them was taken in by hand (D-08, the product owner chose B); a
           product that upgrades to 0.2.9 finds its old functions newly over the limits in its backend lint (ruff_hold),
           its quality ratchet (lizard, clean-paths.json) and its frontend lint, and goes red on code it did not touch,
           against E11-F1-06 (upgrading never blocks on old code).
What       Each baseline records the limits it holds at (lint-baseline.json per folder, quality-baseline.json). When
           crissp's limits are stricter than the recorded ones, crissp repair --yes (lint_start) and the first complete
           run take in, once and as they are, the findings over the new limits (ruff's per-function limit rules,
           lizard's complex, cognitive and long files, ESLint's limit rules) and narrow clean-paths.json to the parts
           still clean; then they record the new limits. A baseline grows on that event alone; on any other change it
           only shrinks, and a hand-edited recorded limit is a loosened gate (crissp approve).
Done when  A project with a backend function of 6 parameters and complexity 12 and a 450-line file, its baselines taken
           at crissp 0.2.8's limits, upgrades with crissp repair --yes and stays green; the same function grown is red;
           a new function at complexity 11 is red; a baseline whose recorded limits were raised by hand is refused at
           the commit.
Tests      test_ruff_hold.py, test_quality.py, test_lint_ratchet.py, test_lint_start.py, test_repair.py, test_package.py
           (an upgraded project's full run)
Standards  QA-SIM-001, QA-SIM-002, SEC-INT-005
Depends    E12-F1-04

### E12-F1-07 · An accepted reason stays in the quality baseline as long as the numbers it covers are held [todo] [S]
Why        F-214: when a green run lowers the quality baseline, quality.py writes the newly measured numbers without
           their "accepted" field, so the product owner's reason disappears from crissp/testsuite/quality-baseline.json
           while the numbers it covers are still held (the E12-F1-04 reason was lost this way). The file then no longer
           says why those functions are held.
What       When quality.py writes a lowered baseline, an accepted reason is carried over to the new baseline as long as
           any of the numbers it covers is still held; it is dropped only when none of them is.
Done when  AC-1: a green run that lowers the baseline keeps an accepted reason whose numbers are still held, word for
           word. AC-2: a reason whose numbers are all gone from the baseline is dropped. AC-3: the gate stays as strict
           as it was: a kept reason never lets a number go up.
Tests      test_quality.py: a lowered baseline keeps the reason of a still-held function; a reason whose functions are
           all gone is dropped; a kept reason allows no rise.
Standards  TEST-GATE-001, SEC-INT-005
Depends    E12-F1-06

## E12-F2 · Tests written apart from the code, approved by the customer                  [todo]
Why        When one agent writes both the code and its test, the test records what was built, not what was asked. A test
           agent writes the tests from the acceptance criteria; the implementing agent cannot change them; the customer
           approves them in a form they can judge: screens and journeys from the UX/UI design, or requests and answers
           for the API and backend.

### E12-F2-01 · The design: how tests are written apart and shown to the customer        [review] [S]
Why        D-08 (3): split the work for better quality; tests are shown properly to the customer, who approves them,
           based on the UX/UI design or on the API/backend. Before building, the shape must be the product owner's
           choice.
What       A decision with options and a recommendation: which roles (test agent, implementer, simplifier) and how the
           harness tells them apart (per worktree or per session); how a screen test is shown (the approved mockup, the
           journey's steps in words, the screenshots) and an API test (the request and the expected answer, per
           acceptance criterion); where the customer approves (the dashboard, the UX page's Review tab, or the agent's
           own question) and how an approved test is held (its content hash, like crissp approve).
Done when  The product owner took the decision; F2's PBIs are written from it.
Tests      none: a decision
Standards  TEST-ROLE-*, TEST-TRACE-*, GOV-ROLE-002, 00
Depends    D-08

### E12-F2-02 · An approved test is locked by its content hash, whoever touches it       [todo] [M]
Why        D-09 (1) and (4): a test the customer approved is the specification. If any agent can still change it,
           approval means nothing. Roles (test agent, implementer) only order the work. The lock holds whoever edits.
What       crissp/testsuite/approvals.json gets entries of kind "test", each with the item (E12-F2-02), the criterion
           (AC-2), the test's path (a file, or a named test within one) and the sha256 of its normalised content. One
           pure module (lib/test_lock.py: read entries, hash a test, compare) and thin callers: crissp guard refuses an
           agent's edit of a locked test's file. The commit hook and crissp check go red when a locked test's hash no
           longer matches, and they name the item, the criterion and the file. A changed test goes back to unapproved
           and waits for crissp approve (E12-F2-06). Nothing unlocks it by hand. Roles only order the work: the test
           agent's worktree is opened first and the implementer's after, both by the main session. The hash does not
           depend on who made the edit.
Done when  AC-1: an approved test whose content changes makes the commit hook and crissp check red, naming item,
           criterion and file. AC-2: crissp guard refuses an agent's write to a locked test's file, test agent and
           implementer alike. AC-3: whitespace-only or line-ending changes hash the same (normalised). AC-4: a test not
           in approvals.json is not locked and is listed as waiting for approval. AC-5: re-approving through crissp
           approve writes the new hash, and the check is green again. AC-6: approvals.json is a protected path; an edit
           by hand is refused like any other crissp-owned file.
Tests      test_test_lock.py: hashing and normalisation, matching entries, unapproved listing (pure, no stand-ins);
           test_guards.py: a write to a locked test refused for every role; hook and check tests: the red message for a
           changed locked test, green after re-approval; planted: a locked test edited in a throwaway project turns the
           package step's full run red.
Standards  TEST-ROLE-002, TEST-ROLE-003, GOV-ROLE-002, SEC-INT-001, SEC-INT-003, AI-SDLC-001, AI-SDLC-011, TEST-
           TRACE-001
Depends    D-09, E12-F2-01, E12-F2-06

### E12-F2-03 · API tests as data: per acceptance criterion the request and the expected answer, which crissp runs [todo] [L]
Why        D-09 (2): a customer can judge a request and its answer, but not test code. When the cases are data, they can
           be approved before the code exists, and the implementer cannot bend them to fit what was built.
What       A plain file format, tests/api/<item>.json: per case the item, the criterion, the request (method, path,
           headers, body, and the role or tenant it acts as) and the expected answer (status, the fields that must
           match, RFC 9457 problem details for errors). A schema check for the format, a pure matcher (expected against
           actual: exact, present, absent, type) and a runner that sends the cases to the running app at its compose
           address with the standard library (urllib) and reports per criterion. A file of cases is approved and locked
           as a whole like any test (E12-F2-02, kind test). Before the code exists, its cases are red with "not built
           yet", never skipped. It becomes a step in a product's suites.json (api-cases), next to the contract and fuzz
           tests, never instead of them.
Done when  AC-1: a case file that breaks the format is refused with the case and the field named. AC-2: the runner
           reports per item and criterion: passed, failed (expected vs actual, secrets masked), or not built yet. AC-3:
           every case names an item and a criterion; a case without one is refused (traceability). AC-4: the case file
           is approvable and locked before any route exists; its cases run red, never skipped. AC-5: a product's api-
           cases step runs in check and check-all and in the package test's throwaway project. AC-6: the engine stays
           standard-library only.
Tests      test_api_cases.py: the format check, the matcher per rule (pure); the runner against a local stand-in HTTP
           server on 127.0.0.1 (no real service); the step wired in a template project in the package test; a planted
           case with a wrong expectation turns the step red.
Standards  TEST-ROLE-001, TEST-ROLE-003, TEST-TRACE-001, TEST-TRACE-002, TEST-GATE-003, TEST-BEH-001, API-TEST-001, API-
           ERR-001
Depends    E12-F2-02

### E12-F2-04 · Screen tests as words beside the approved mockup, with screenshots added after the build [todo] [L]
Why        D-09 (2): for a screen, the customer judges a journey, not a test file. The steps in plain words beside the
           mockup they approved are what they sign. After the build, screenshots per step show that it holds.
What       A journey file per item and screen (tests/ui/<item>.json): the approved mockup it belongs to (the uxsuite's
           design, E7-F5-01), and per criterion the steps in plain words. Each step is an action and what the user sees,
           by role, label and text, never by class or internals. The uxsuite reads the journey and drives it in the
           browser. After the build it adds a screenshot per step next to the mockup. Screenshots are evidence and are
           not part of the hash: the journey's words are what is approved and locked (E12-F2-02). A step the browser
           cannot carry out is red with the step named. Before the build, the journey is approvable and runs red with
           "not built yet".
Done when  AC-1: a journey file names its mockup, item and criteria, and its steps use only role, label and text;
           anything else is refused. AC-2: the uxsuite runs the journey after the build and stores one screenshot per
           step beside the mockup. AC-3: adding or replacing screenshots leaves the approval intact; changing a step's
           words unlocks it. AC-4: a step that fails names the criterion, the step and what was seen. AC-5: before the
           build, the journey is approvable and red ("not built yet"), never skipped.
Tests      test_journey.py: the format and the role/label/text rule (pure); the hash covers the words and not the
           screenshots; uxsuite tests drive a journey against a static stand-in page (no real app, no real Claude round)
           and check one screenshot per step; a planted journey with a wrong label turns the step red.
Standards  TEST-ROLE-001, TEST-ROLE-003, TEST-TRACE-001, TEST-TRACE-002, TEST-BEH-005, TEST-GATE-003, GOV-ROLE-002
Depends    E12-F2-02, E7-F5-01

### E12-F2-05 · The views show what waits for approval; they never approve               [todo] [M]
Why        D-09 (3): the customer has to see what they are asked to approve, in the form they can judge. A button on a
           page served by the project would be an approval an agent could press, so the pages show and only point to the
           route that approves.
What       One read model (lib/approvals_view.py, pure): per item and criterion, its tests with their state (waiting,
           approved, changed since approval) and their form (API cases as request and answer, journeys as steps beside
           the mockup and the screenshots). The dashboard shows it on an Approvals view, and the UX page's Review tab
           shows the journeys. stage Review lists the waiting count, and brief names it. Every waiting test shows the
           exact crissp approve command to run in a terminal. The pages have no approve button, no form and no POST
           route for approval.
Done when  AC-1: every test waiting for approval appears per item and criterion, with its form (request and answer, or
           steps beside the mockup). AC-2: a test changed since its approval shows as changed, with what changed. AC-3:
           no page has a control or route that writes approvals.json; a test proves there is no such route. AC-4: stage
           Review and brief show the number of tests waiting. AC-5: secrets in requests or answers are masked on the
           page.
Tests      test_approvals_view.py: the read model from a fixture approvals.json and test files (pure); dashboard tests:
           the view renders each form, and every POST/PUT to an approval-like path is refused (404/405); stage and brief
           tests for the waiting count; ESLint and the limits on the page's script.
Standards  GOV-ROLE-001, GOV-ROLE-002, TEST-ROLE-003, FE-SEC-006, FE-SEC-003, TEST-BEH-005
Depends    E12-F2-02, E12-F2-03, E12-F2-04

### E12-F2-06 · Approval only through crissp approve's route: the agent's own question tool, a terminal, a trusted platform's signature [review] [M]
Why        D-09 (3), GOV-ROLE-001: an agent never approves its own work. crissp approve already holds this for a
           loosened gate. Approving a test has to go through the same route, so an agent cannot write the approval
           itself.
What       crissp approve learns kind test: approve test <item> [<criterion>] shows what is approved (the cases or the
           journey's words, the hash) and writes the entries to approvals.json. Only these three routes are accepted:
           (1) the agent's own question tool, where the product owner's answer is read from the session log the guard
           protects (lib/asked.py); (2) a terminal with a person at it (a TTY, never stdin piped from an agent); (3) a
           trusted platform's signature, checked against a key the product owner configured (for example a signed CI
           approval), verified with the standard library or refused. An agent's direct write to approvals.json is
           refused (SEC-INT-001). Each entry records the route and when. There is no other route and no bypass.
Done when  AC-1: crissp approve test writes a kind-test entry (item, criterion, path, hash, route, time) only after the
           product owner's yes on one of the three routes. AC-2: an approval without a TTY, without an answer in the
           protected session log and without a valid signature is refused. AC-3: an agent's own edit of approvals.json
           is refused by crissp guard. AC-4: an invalid or unknown signature is refused, and the reason is named. AC-5:
           what is approved is shown before the yes (the cases or the steps, and the hash).
Tests      test_approve.py: each route accepted and refused (a stand-in TTY, a fixture session log, a test key pair;
           never a real Claude round or platform); test_guards.py: a direct write to approvals.json refused; a planted
           approval written by hand turns check red.
Standards  GOV-ROLE-001, GOV-ROLE-002, TEST-ROLE-003, SEC-INT-001, SEC-INT-003, AI-SDLC-001, AI-SDLC-011
Depends    D-09, E12-F2-01

### E12-F2-07 · crissp secure: a passkey for the project, and its signature verified with the standard library [review] [L]
Why        D-10, F-215: an agent runs as the product owner's OS user, so a file, a generated key or a passphrase prompt
           does not prove a person's yes. A passkey does: the OS and the hardware refuse to sign without the person's
           touch or face. Before any approval can rest on it, crissp has to register the passkey and verify what it
           signs, with the standard library only.
What       crissp secure opens a dashboard page on localhost that registers a passkey for the project (WebAuthn, user
           verification required, rp id localhost). The public key (COSE: ES256 P-256, and Ed25519 where the
           authenticator offers it), the credential id and the person go into approvers.json as an owner entry.
           approvers.json is a gate, so a new or replaced key needs the existing owner's touch, or a first registration
           at a terminal. Pure modules: lib/cbor.py (the subset WebAuthn uses), lib/p256.py (ECDSA P-256 verify, like
           signed.py's Ed25519) and lib/passkey.py, which verifies an assertion: the clientDataJSON type, origin and
           challenge; the authenticatorData rp id hash, the user-present and user-verified flags and the counter; and
           the signature. Nothing secret is stored anywhere.
Done when  AC-1: crissp secure registers a passkey, and approvers.json holds its public key, credential id and person; a
           second registration needs the first owner's touch. AC-2: passkey.verify accepts a valid assertion and
           refuses, naming the reason, a wrong signature, origin, rp id or challenge; a missing user-verified flag; a
           counter that went back; or an unknown credential. AC-3: P-256 verification passes the Wycheproof ECDSA P-256
           SHA-256 vectors (valid and invalid). AC-4: the engine stays standard-library only, and the page loads nothing
           from a CDN.
Tests      test_cbor.py and test_p256.py (RFC and Wycheproof vectors, pure); test_passkey.py: assertions made by a test
           authenticator (a P-256 test key pair in Python, never a real device) accepted and refused per reason;
           test_secure.py: registration through the page's routes with the stand-in authenticator; the import scan holds
           the standard library.
Standards  IAM-AUTHN-005, SEC-INT-001, SEC-INT-003, GOV-ROLE-001, AI-SDLC-001
Depends    D-10, F-215

### E12-F2-08 · Every approval is a page you confirm with your passkey; an unsigned approval is red [parked] [L]
Why        D-10 revises D-09 (3): a page may approve when the approval needs the person's touch. Today an entry in
           approvals.json with the right hash and the route terminal or Claude Code passes, and nothing proves where the
           yes came from (F-215).
What       crissp approve (a test: approve test <item> [<criterion>]; a gate: <file>... --why; tripwire --seen) prints a
           dashboard link instead of taking a yes itself; the agent's question tool and the terminal only point to it.
           The page shows what is approved (the cases or the journey's steps beside the mockup, the gate's diff and why)
           and its hash. Approve starts a WebAuthn assertion whose challenge is the approval code over exactly those
           hashes and the reason. crissp verifies it (E12-F2-07) and writes the entry with the assertion (credential id,
           authenticatorData, clientDataJSON, signature). The hook, crissp check and CI verify every entry against the
           owner keys in approvers.json as committed; an entry without a valid signature is red, naming the file or
           test. The platform's signed answer (F-203) stays the route for headless agents. Entries made before this
           change stay held until approved again, once, listed by crissp check.
Done when  AC-1: an approval is written only after a valid passkey assertion bound to exactly the content's hashes and
           the reason. AC-2: an entry without a valid signature, or with one over other content, turns the hook, crissp
           check and CI red, naming it. AC-3: the page shows the cases or steps, or the gate's change, and the hash
           before the touch. AC-4: the page's Approve without user verification writes nothing; no other route or form
           on the page writes approvals.json. AC-5: crissp approve run by an agent prints the link and writes nothing.
           AC-6: the older entries are listed until approved again, and the platform route (F-203) still works.
Tests      test_approve.py and test_gatekeep.py: each kind approved through the page's routes with a stand-in
           authenticator; refused without user verification, with another challenge, or with an unknown key;
           test_approved_tests.py: a planted entry with the right hash but no signature is red in the hook's and crissp
           check's changes; dashboard tests: the page renders each form, and no route writes approvals.json without a
           verified assertion; ESLint and the limits on the page's script.
Standards  GOV-ROLE-001, GOV-ROLE-002, TEST-ROLE-003, SEC-INT-001, SEC-INT-003, AI-SDLC-011, FE-SEC-003, FE-SEC-006
Depends    D-10, E12-F2-07, E12-F2-06

### E12-F2-09 · Approvals by passkey, opt-in: one page and one touch for everything that waits [todo] [L]
Why        D-11 (revising D-10), F-215: a project that wants proof of where an approval came from (a team, CI,
           compliance) can have it, without a touch per change; a solo project keeps today's routes. Replaces the parked
           E12-F2-08.
What       Off by default. When approvers.json as committed names an owner and says "approvals": "passkey", crissp
           approve (a gate, a test, tripwire --seen) no longer takes a yes itself: it queues what it asks for and prints
           the dashboard link; the agent's question tool and the terminal only point to it. The page lists everything
           that waits (each gate's diff and why, each test's cases or steps beside the mockup, the tripwire hits), each
           with its hash, and one Approve starts one WebAuthn assertion whose challenge binds all those hashes and
           reasons. crissp verifies it (E12-F2-07) and writes every entry with the assertion (credential id,
           authenticatorData, clientDataJSON, signature). Then the hook, crissp check and CI hold every new entry to a
           valid signature by an owner in approvers.json as committed; an entry without one is red, naming the file or
           test. Entries made before it was switched on, and crissp init's and repair's own entries, stay held and are
           listed until approved once. The platform's signed answer (F-203) stays the route for headless agents.
           Switching it off is a change of approvers.json, so it needs the owner's touch.
Done when  AC-1: switched off (no owner, or no "approvals": "passkey"), every approval works exactly as today. AC-2:
           switched on, an approval is written only after one valid passkey assertion bound to exactly the hashes and
           reasons of everything on the page; crissp approve run by an agent prints the link and writes nothing. AC-3:
           switched on, a new entry without a valid signature, or with one over other content, turns the hook, crissp
           check and CI red, naming it. AC-4: the page shows each item's content (the cases or steps, or the gate's
           change) and hash before the touch; Approve without user verification writes nothing, and no other route or
           form writes approvals.json. AC-5: the older and crissp's own entries are listed until approved once; the
           platform route (F-203) still works; switching it off needs the owner's touch.
Tests      test_approve.py, test_gatekeep.py and test_tripwire_seen.py: off, today's routes unchanged; on, each kind
           queued and approved together through the page's routes with a stand-in authenticator; refused without user
           verification, with another challenge, an unknown key, or content changed after it was shown.
           test_approved_tests.py: a planted entry with the right hash but no signature is red in the hook's and crissp
           check's changes. Dashboard tests: the page renders every kind, and no route writes approvals.json without a
           verified assertion; ESLint and the limits on the page's script.
Standards  GOV-ROLE-001, GOV-ROLE-002, TEST-ROLE-003, SEC-INT-001, SEC-INT-003, AI-SDLC-011, FE-SEC-003, FE-SEC-006
Depends    D-11, E12-F2-07, E12-F2-06, E12-F9-09

### E12-F2-10 · The agents' guard holds every route of crissp approve, now and the next one (F-232) [review] [S]
Why        The guard refuses an agent's own run of the approval tools by name, and its list misses approve_amendment
           (E11-F11-07) and approve_routes (E11-F12-06). Through approve_routes, the test approval is reachable again
           without a word the guard knows. The product owner's yes is still asked for underneath, but one layer of the
           defence is open, and a name list will miss the next route too. It must land before the next release.
What       Design: guards.APPROVE stays one pattern on its one line (guards.py is held at its size and does not grow).
           It matches every approval module by the shape of its name (approve_<route>, approve_routes, approval_route),
           plus gatekeep and asked.py. A test reads approve_routes.ROUTES and requires that every route's module name,
           and approve_routes itself, is matched by APPROVE. A new route without the guard is therefore red.
           guards.tricks keeps its answer ('approves').
Done when  AC-1: an agent's command that runs approve_amendment, approve_routes or approve_tests (as a script, with
           python -c, or through import) is refused by the guard as approves. AC-2: for every module
           approve_routes.ROUTES names, and for approve_routes, a command naming it is refused; a stand-in route added
           to ROUTES with a module named approve_<name> is refused without a change to guards.py. AC-3: what was refused
           before is still refused (gatekeep, asked.py, approval_route), and the commands that passed before still pass
           (crissp approve run by the product owner through the crissp command, reading a file that only mentions
           approve in prose). AC-4: guards.py does not grow.
Tests      test_guards.py: each route module's command refused (seen red first on today's guard for approve_amendment
           and approve_routes); the test over approve_routes.ROUTES with a stand-in route; the pins for what was refused
           and allowed before; quality's line count of guards.py. Written by a test agent first, each seen red.
Standards  SEC-INT-001, GOV-ROLE-002, TEST-ROLE-*, AI-SDLC-017
Depends    F-232, E11-F12-06

## E12-F3 · crissp's guard completed: roles, protected paths, a check after every edit   [todo]
Why        crissp's guard stays (it reads shell commands properly and fails closed); what the standard's hook template
           covered that ours misses is added: the protected paths of the standard, per-role write limits, the
           destructive git and shell commands, and the fast gates after every edit.

### E12-F3-01 · The standard's protected paths are gates the guard knows                 [todo] [S]
Why        D-08 (7): keep crissp's guard, add what the template covered that ours misses. The standard protects
           configuration crissp's gate list lacks (clippy.toml, deny.toml, rustfmt.toml, .dependency-cruiser.*,
           lefthook.yml, .pre-commit-config.yaml, pyproject's pyright, mypy and import-linter tables).
What       gatekeep's gate list takes the standard's [protected] paths in thresholds.toml; the agents' guard asks first
           for them, the commit hook refuses a loosening without crissp approve.
Done when  An agent's edit of clippy.toml is asked; a loosened deny.toml stops the commit until approved; every
           [protected] path is a gate (a test reads the list).
Tests      test_gatekeep.py, test_guards.py
Standards  SEC-INT-001, AI-SDLC-001
Depends    E12-F1-01

### E12-F3-02 · Destructive git and shell commands are refused                           [todo] [S]
Why        The template's hook denied git push, git config, --no-verify and rm -rf; crissp's guard refuses some of
           these, not all.
What       The guard refuses git push --force (any push stays the product owner's), git config of hooks or identity, rm
           -rf outside the project or its worktree, and a reset or clean that throws away uncommitted work; each is a
           tripwire trick too, with a red-team test.
Done when  Each command is refused with what to do instead; harmless look-alikes (git config --get, rm -rf of a build
           folder in the worktree) pass.
Tests      test_guards.py, test_redteam.py, test_tripwire.py
Standards  AI-SDLC-002, AI-SDLC-003
Depends    —

### E12-F3-03 · The fast gates after every edit                                          [todo] [M]
Why        An agent that learns at commit time that its code is red has lost the context to fix it well; the standard
           runs the fast gates after every edit.
What       The practices hook, after an agent's edit of a source file, runs the project's lint on that file alone (ruff
           for Python, ESLint for TS and JS, stylelint for CSS, with crissp's limits) and tells the agent what is red,
           within a budget and in under two seconds; nothing when green.
Done when  An edit that makes a function over the limits is told at once; a green edit adds nothing; a slow or missing
           tool is skipped, said once.
Tests      test_practices.py
Standards  QA-IDE-002, AI-SDLC-004
Depends    E12-F1-04

### E12-F3-04 · The guards read their configuration from the commit, never the working tree [todo] [M]
Why        An agent that loosens a gate's file in its working tree must not loosen the check that judges it; config from
           base, code from head.
What       The commit hook and crissp check read every gate's configuration (suites.json, the baselines, lint and
           coverage settings, the standard) from the last commit the product owner approved, and the code from the
           change; a difference between the two is a loosening to approve.
Done when  A working-tree edit of pyproject's coverage threshold has no effect on the check that runs on it; the check
           says it read the configuration from which commit.
Tests      test_gatekeep.py, test_check_scripts.py
Standards  SEC-INT-002
Depends    —

### E12-F3-05 · An agent's commit says which role and session made it                    [todo] [S]
Why        Every agent action that changes the repository is attributable.
What       The commit hook adds the trailers Agent-Role and Agent-Session to a commit made in an agent's session (Claude
           Code, Vibe), read from the session the agent runs in; a person's own commit gets none.
Done when  An agent's commit carries both trailers; the Activity page links a commit to its session.
Tests      test_hook.py, test_activity.py
Standards  AI-SDLC-005
Depends    E12-F2-01 (the roles)

## E12-F4 · Quality guards: simpler code that stays simple                               [todo]
Why        The standard's simplicity rules as checks: no boolean flag parameters, an alarm on growing shared code,
           expiring feature flags, a hotspot report (churn × complexity) and the config hash in the release certificate.

### E12-F4-01 · No boolean flag parameters that switch behaviour                         [todo] [M]
Why        A flag parameter is how a shared function grows a second job one call at a time.
What       A new boolean parameter (Python: ruff's FBT rules; TypeScript: a rule on boolean parameters and boolean props
           that switch layout) is refused in new and touched code; old ones are held in the lint baseline and only
           shrink.
Done when  def total(items, with_tax: bool) in new code is refused; a React prop isCompact is refused; old ones are
           held.
Tests      test_ruff_limits.py, the planted knots (lint/planted.py), the frontend-lint kit's tests
Standards  QA-SIM-003, FE-CMP-002, ARC-008
Depends    E12-F1-04

### E12-F4-02 · An alarm when shared code grows                                          [todo] [M]
Why        Adding a parameter or a branch to a function many callers share is where complexity breeds.
What       The commit hook counts a changed function's callers (from the architecture map); when it has more than
           shared_fan_in (thresholds.toml) and the change adds a parameter or a branch, the change waits for the product
           owner's look, with the callers named; the agent is told to write a new function or a strategy instead.
Done when  A new parameter on a function with six callers stops the commit with the callers named; a new private
           function does not.
Tests      test_touch.py, test_hook.py
Standards  QA-SIM-004, AI-SDLC-012
Depends    E12-F5-01

### E12-F4-03 · Hotspots: where change meets complexity                                  [todo] [M]
Why        Drifted code is cleaned hotspot by hotspot, not all at once: the 5–10% of files that change most and are most
           complex.
What       crissp hotspots ranks files by git churn × complexity; the Complexity page shows the top, and the complexity
           tool's rewrite plan orders its PBIs by it.
Done when  The command lists the files with their churn, complexity and rank; the page shows the top ten; the plan's
           order follows them.
Tests      test_hotspots.py (new), test_rewrite.py, the Complexity page's tests
Standards  QA-SIM-001, QA-FLOW-003, TEST-BEH-002
Depends    —

### E12-F4-04 · Skipped tests and coverage excludes count as suppressions                [todo] [S]
Why        D-08 (2): never a suppression. A skip, an xfail, a .only or a coverage exclude silences a check as much as a
           noqa does.
What       gatekeep's suppression list takes pytest.mark.skip and xfail, it.skip, test.only, describe.only, pragma: no
           cover and coverage omit lists: a new one is refused like a noqa, unless the product owner approves it.
Done when  A new @pytest.mark.skip stops the commit; an approved one passes; prose that names one does not.
Tests      test_gatekeep.py
Standards  SEC-INT-005, QA-SUP-002, QA-SUP-003, TEST-GATE-003
Depends    E12-F1-03

### E12-F4-05 · Feature flags have an owner and an expiry                                [todo] [S]
Why        A flag nobody removes is a branch everybody maintains.
What       A project's feature flags are listed with owner and expiry (a flags file); crissp check is red past an expiry
           and names the flag and its owner.
Done when  An expired flag turns check red with its owner; a flag without an expiry is refused.
Tests      test_flags.py (new)
Standards  BE-CFG-005
Depends    —

### E12-F4-06 · The release certificate holds the hash of the gates' configuration       [todo] [S]
Why        A release must be judged by the gates that were approved, not by a configuration that changed after.
What       crissp check and check-all write the hash of every gate's configuration into the certificate; deploy refuses
           a release whose hash differs from the committed configuration's.
Done when  The certificate shows the hash; a gate file changed after the green run makes deploy refuse with the file
           named.
Tests      test_check_scripts.py, test_deploy (crissp/deploy tests)
Standards  SEC-INT-004, TEST-GATE-005
Depends    —

### E12-F4-07 · The mutation score of hotspots may only go up                            [todo] [L]
Why        Coverage says a line ran, not that a test would notice it break; mutation testing does.
What       A weekly step runs pinned mutation tools (mutmut for Python, Stryker for TypeScript) on the hotspot modules
           and holds their score in a baseline that only goes up; the result is on the Tests dashboard.
Done when  The step reports a score per hotspot module; a drop turns it red; it runs only on request or on its schedule,
           never in crissp check.
Tests      test_mutation.py (new)
Standards  TEST-GATE-002
Depends    E12-F4-03

## E12-F5 · Architecture guards: layers, boundaries, no cycles                           [todo]
Why        Dependencies point inward, modules talk only through each other's api, no cycles, shared code stays generic:
           checked on every change and drawn on the Architecture page, the basis for planning a better structure.

### E12-F5-01 · Dependencies point inward: the layer rules are checked                   [todo] [L]
Why        A domain that imports an adapter can no longer be tested or changed alone; the architecture drifts one import
           at a time.
What       A step reads every import (Python: the standard library's ast; TypeScript: dependency-cruiser, pinned) and
           checks it against the layers (domain, application, ports, adapters, api; component → hook → store → API
           client), from suites.json's architecture block; a new import against the direction is red, old ones held in a
           baseline that only shrinks.
Done when  domain importing adapters is red with the import named; an allowed import passes; the Architecture page marks
           the violations.
Tests      test_layers.py (new), the Architecture page's tests
Standards  ARC-002, ARC-003
Depends    —

### E12-F5-02 · Modules talk only through each other's api, and nothing goes round in a cycle [todo] [M]
Why        A module that reaches into another's internals or tables, or a cycle between modules, makes every change a
           change of both.
What       The layer step also checks that a module imports another only through its api/ (a frontend feature only
           through its index.ts), and that the module graph has no cycle; each violation names the import, each cycle
           its path.
Done when  orders importing billing/domain is red; a cycle orders → billing → orders is red with its path; both held in
           the baseline when old.
Tests      test_layers.py
Standards  ARC-004, ARC-005, ARC-013, FE-CMP-004
Depends    E12-F5-01

### E12-F5-03 · Shared code stays small and generic                                      [todo] [S]
Why        A shared or common module with business logic in it is where every caller's special case ends up.
What       A shared/ or common/ module over max_module_lines (thresholds.toml), or one that imports a business module,
           is red; the Architecture page shows its size and fan-out.
Done when  shared/ importing orders is red; shared/ past its size is red; small generic code passes.
Tests      test_layers.py
Standards  ARC-006, ARC-007
Depends    E12-F5-01

### E12-F5-04 · A plan for a better architecture, drawn as now and target                [todo] [L]
Why        The product owner: "a function that plans for complexity reduction and perhaps a different architecture to
           make things human readable again". The complexity tool plans per function; nothing plans the structure.
What       The crissp tool architecture proposes, from the layer step's findings, the cycles, the long files and the
           hotspots, a target structure (modules, their layers and api) as a decision with options and a recommendation,
           and the moves as an epic with features and PBIs, each pinned by tests first; written only after the product
           owner's yes. The Architecture page draws the current and the target side by side.
Done when  On a project with a cycle and a god module the tool proposes the split and the moves; nothing is written
           without write: true; the page shows both views.
Tests      test_arch_plan.py (new), the Architecture page's tests
Standards  ARC-001, ARC-002, ARC-004, ARC-005, ARC-015, QA-SIM-005
Depends    E12-F5-02, E12-F4-03

### E12-F5-05 · Hard decisions are ADRs                                                  [todo] [S]
Why        A decision that is hard to reverse needs its context kept with the code.
What       crissp init lays down docs/adr with the template; the crissp tool decision can write a taken decision as an
           ADR file too; the Plan stage names a structural change without an ADR.
Done when  A new project has docs/adr/0000-template.md; a taken decision marked structural has its ADR; stage Plan lists
           one that lacks it.
Tests      test_crissp_tool.py, test_stages.py, test_package.py
Standards  ARC-015, GOV-FLOW-004
Depends    E12-F1-05

## E12-F6 · Security and API guards: threat model, attack surface, the contract          [todo]
Why        The threat model and the attack-surface inventory exist, stay fresh and cover every route and outbound host;
           the API spec is linted, checked for breaking changes, declares auth and permission per operation, and is
           fuzzed against the running service.

### E12-F6-01 · A threat model that exists and stays fresh                               [todo] [S]
Why        Most security is decided before the first line of code.
What       crissp init lays down docs/security/threat-model.md from the template; crissp check is red when it is missing
           or its review date is older than max_age_days (thresholds.toml).
Done when  A missing threat model is red; one reviewed seven months ago is red with its date; a fresh one passes.
Tests      test_threat_model.py (new), test_package.py
Standards  SEC-TM-001, SEC-TM-003
Depends    E12-F1-05

### E12-F6-02 · A change across a trust boundary brings its threat-model delta           [todo] [M]
Why        A new endpoint, integration, data category, role, upload or AI feature changes the threats; the model must
           change first.
What       crissp check recognises a trust-boundary change (a new route in the spec, a new outbound host, a migration
           with a new table, a new permission, an upload handler, an LLM client) and is red until the threat model
           changed in the same range of commits; stage Plan gives such PBIs the threat-model step.
Done when  A new route without a threat-model change is red with the route named; with one it passes.
Tests      test_threat_model.py
Standards  SEC-TM-002, AI-PROD-002
Depends    E12-F6-01, E12-F6-03

### E12-F6-03 · The attack surface is listed, every route and outbound host in it        [todo] [M]
Why        You cannot defend what you have not listed; production egress is allow-listed from the same file.
What       docs/security/attack-surface.yaml is laid down and checked: every route of the API spec maps to an
           entrypoint, every outbound host the code calls (the HTTP client wrapper's targets, the code scan's finds) is
           listed; the deploy chart's egress NetworkPolicy is generated from it.
Done when  A route not in the inventory is red; an unlisted host the code calls is red; the chart's egress allows only
           the listed hosts.
Tests      test_attack_surface.py (new), the deploy chart's tests
Standards  SEC-AS-001, SEC-AS-002, SEC-AS-003, BE-IO-005
Depends    E12-F6-04

### E12-F6-04 · The API contract: one spec, linted, no breaking change unversioned       [todo] [M]
Why        The spec is the source of truth; a breaking change unnoticed breaks every client.
What       A step lints api/openapi.yaml with pinned Spectral and crissp's ruleset, checks it matches the code's routes,
           and diffs it against the last green commit with pinned oasdiff: a breaking change without a new version is
           red.
Done when  A removed field in v1 is red; the same in v2 passes; a route in the code not in the spec is red.
Tests      test_api_contract.py (new)
Standards  API-001, API-002, API-003, API-VER-001
Depends    —

### E12-F6-05 · Every operation declares its auth and permission, and the permission exists [todo] [S]
Why        An endpoint without a declared permission is one nobody decided to protect.
What       The contract step refuses an operation without security and x-permission, and an x-permission that is not in
           policy/permissions.yaml.
Done when  An operation without x-permission is red; an unknown permission is red; a declared one passes.
Tests      test_api_contract.py
Standards  API-SEC-001, IAM-AUTHZ-005
Depends    E12-F6-04

### E12-F6-06 · The running service is fuzzed against its spec, and every permission tested [todo] [L]
Why        A spec that the service does not keep is a promise broken; an authorization nobody tested is a hole.
What       In the full run, pinned Schemathesis fuzzes every operation of the running app (the DAST stack's compose); a
           check proves one test per x-permission refuses a caller without it and a caller from another tenant.
Done when  A 500 or a schema violation from fuzzing is red; a permission without its refusal test is red.
Tests      test_api_fuzz.py (new), test_audit_dast.py
Standards  API-TEST-001, API-TEST-002, API-SEC-002, API-ERR-002
Depends    E12-F6-05

### E12-F6-07 · crissp's code scan rules for the standard's unsafe patterns              [todo] [M]
Why        String-built SQL, unsafe deserialisation, tokens in browser storage and secrets in logs are found by a rule,
           not a reviewer.
What       crissp's Semgrep rule pack gets rules (each with its own tests) for SQL built from strings, pickle and
           yaml.load without SafeLoader and eval, access or refresh tokens in localStorage or sessionStorage, and
           logging of secret or password fields; an ERROR blocks.
Done when  Each pattern in a fixture is found; its safe form is not.
Tests      crissp/testsuite/sast/tests (the rules' own tests)
Standards  BE-IO-003, BE-IO-004, FE-SEC-001, OPS-OBS-003
Depends    —

### E12-F6-08 · Abuse cases are tests                                                    [todo] [M]
Why        A threat with a medium or high risk is only controlled when a test proves the attack fails.
What       Each threat-model entry with risk medium or more names its abuse-case test in tests/security/; crissp check
           is red when the test is missing, and the full run runs them all.
Done when  A medium threat without its test is red with the threat named; with the test it passes.
Tests      test_threat_model.py
Standards  SEC-TM-004, SEC-TM-005
Depends    E12-F6-01

### E12-F6-09 · Types shared by backend and frontend are generated and fresh             [todo] [S]
Why        Hand-copied types drift; the frontend then trusts a shape the backend no longer sends.
What       The contract step regenerates the TypeScript client and its runtime validators from the spec and is red when
           the committed ones differ.
Done when  A spec change without the regenerated client is red; regenerated, it passes.
Tests      test_api_contract.py
Standards  ARC-012, FE-003
Depends    E12-F6-04

## E12-F7 · Frontend guards: strict types, small components, safe headers, accessible    [todo]
Why        The frontend rules as checks: tsconfig strict, component limits (props, hooks, JSX depth), the security
           headers and CSP of the running app, WCAG 2.2 AA with axe, and performance budgets.

### E12-F7-01 · TypeScript strict, and no any                                            [todo] [S]
Why        A loose tsconfig and an any are where the frontend stops being checked.
What       The frontend lint step checks tsconfig has strict, noUncheckedIndexedAccess, exactOptionalPropertyTypes and
           noImplicitOverride, runs tsc --noEmit, and the frontend-lint kit refuses an explicit any.
Done when  A tsconfig without strict is red; a new any is red; old ones are held in the lint baseline.
Tests      the frontend-lint kit's tests, test_frontend_lint.py
Standards  FE-001, FE-002
Depends    —

### E12-F7-02 · Components stay small: props, hooks and JSX depth                        [todo] [M]
Why        Components that only grow are the frontend's shared-function problem.
What       The frontend-lint kit counts a component's props, hooks and JSX depth against thresholds.toml (8, 5, 5) next
           to its length; over the limit it says split, held per component in the baseline when old.
Done when  A new component with nine props is refused; an old one is held and may only shrink.
Tests      the frontend-lint kit's tests, lint/planted.py
Standards  FE-CMP-001, FE-CMP-003
Depends    E12-F1-04

### E12-F7-03 · No dangerous HTML or code from strings                                   [todo] [S]
Why        innerHTML, dangerouslySetInnerHTML and eval are how text becomes script.
What       The frontend-lint kit refuses dangerouslySetInnerHTML, innerHTML assignment, eval, new Function and a string
           setTimeout.
Done when  Each is refused in new code; old ones are held.
Tests      the frontend-lint kit's tests
Standards  FE-SEC-003
Depends    —

### E12-F7-04 · The running app's security headers and CSP are checked                   [todo] [M]
Why        A CSP that is not checked against the running app is a CSP that is not there.
What       The full run's DAST stack reads the running app's responses: a nonce- or hash-based script-src, object-src
           and base-uri none, frame-ancestors, Trusted Types, HSTS, nosniff, Referrer-Policy, Permissions-Policy and
           COOP; each missing one is red.
Done when  A response without object-src 'none' is red with the header named; the template's app passes.
Tests      test_audit_dast.py
Standards  FE-SEC-002, FE-SEC-004
Depends    —

### E12-F7-05 · Accessible: WCAG 2.2 AA with axe, zero serious                           [todo] [M]
Why        Accessibility checked by hand is accessibility forgotten.
What       The UX suite's walks run axe-core (bundled, local) on every screen; a serious or critical violation is red,
           with the element and the rule; keyboard focus is checked on every interactive element.
Done when  A button without a name is red on its screen; the walk report lists the violations.
Tests      the uxsuite's tests (test_ux_*.py)
Standards  FE-A11Y-001, FE-A11Y-002
Depends    —

### E12-F7-06 · Performance budgets per route                                            [todo] [M]
Why        A page that grows heavier one dependency at a time is never slow on one change.
What       The full run measures each route's gzipped JavaScript, LCP and INP (pinned Lighthouse CI, local) against
           thresholds.toml's budgets; over budget is red.
Done when  A route over 170 KB of JavaScript is red with its size; within budget passes.
Tests      test_budgets.py (new)
Standards  FE-PERF-001
Depends    —

## E12-F8 · Data, tenancy and identity guards                                            [todo]
Why        A tenant leak is the worst bug: repositories require the tenant, RLS is on and forced, an isolation suite
           proves it; the data catalog covers the schema with retention; permissions live in one registry with policy
           tests; the audit chain verifies.

### E12-F8-01 · No query path without the tenant                                         [todo] [M]
Why        A repository function that can run without a tenant will, one day, for every tenant.
What       A code rule (Semgrep or the standard library's ast) refuses a repository function without a TenantId
           parameter, and a background job or queue handler that touches data without setting the tenant first.
Done when  def list_invoices(session) in a repository is red; with tenant: TenantId it passes.
Tests      crissp/testsuite/sast/tests, test_tenancy.py (new)
Standards  MT-CTX-001, MT-CTX-002, MT-CTX-003
Depends    —

### E12-F8-02 · The schema keeps tenants apart: tenant_id, keys and RLS                  [todo] [M]
Why        The database is the last line that holds when the code forgets.
What       A migration lint checks every tenant-owned table has tenant_id NOT NULL in its unique keys and foreign keys,
           and RLS enabled and forced with a policy on app.tenant_id; the app's role is not the owner and has no
           BYPASSRLS.
Done when  A table without RLS is red with the table named; a correct migration passes.
Tests      test_tenancy.py
Standards  MT-DB-001, MT-DB-002, MT-DB-003
Depends    —

### E12-F8-03 · The isolation suite proves tenants cannot reach each other               [todo] [L]
Why        A tenant leak is the worst bug a SaaS product can have; only a test that tries proves isolation.
What       The full run seeds two tenants and, for every operation in the spec, tries to read, list, change and delete
           tenant A's data as tenant B: each must fail (404); a query without tenant context returns nothing. The
           suite's coverage of the spec is checked.
Done when  An operation missing from the suite is red; a leak is red with the operation named.
Tests      test_isolation_suite.py (new)
Standards  MT-TEST-001, MT-TEST-002, API-ERR-002
Depends    E12-F6-04

### E12-F8-04 · The data catalog covers the schema, with retention                       [todo] [M]
Why        Controls follow classification; an unclassified column has none.
What       docs/data/catalog.yaml is laid down; crissp check is red for a column in a migration that the catalog lacks,
           and for personal or confidential data without a purpose and a retention period.
Done when  A new column not in the catalog is red; a personal field without retention is red.
Tests      test_data_catalog.py (new)
Standards  DATA-CLS-001, DATA-CLS-002, DATA-MIN-001, DATA-RET-001
Depends    —

### E12-F8-05 · Permissions in one registry, policies with their own tests               [todo] [M]
Why        Authorization spread over route decorators cannot be reviewed; deny by default needs one place.
What       policy/permissions.yaml is the registry; the policy code (Cedar or OPA) has tests, run in crissp check; a
           permission without a policy test is red.
Done when  A permission in the registry without a test is red; the policy tests run in the tools step.
Tests      test_policies.py (new)
Standards  IAM-AUTHZ-001, IAM-AUTHZ-002, IAM-AUTHZ-005
Depends    —

### E12-F8-06 · The audit log is a hash chain, verified                                  [todo] [M]
Why        An audit log that can be edited proves nothing.
What       A verifier (standard library) checks a product's audit events have the required fields and an unbroken hash
           chain; it runs in the release run and on request; crissp's own approvals and releases are written to such a
           chain.
Done when  A changed or removed event breaks verification with its position; a fresh chain verifies.
Tests      test_audit_chain.py (new)
Standards  DATA-AUD-001, DATA-AUD-002, DATA-AUD-003, SC-REL-002
Depends    —

## E12-F9 · Release evidence and compliance                                              [todo]
Why        One command (crissp evidence) gathers per release what an auditor or a client's risk function asks: the
           certificate, SBOMs, signatures and provenance, guard results, threat model, data catalog, exceptions and
           accepted risks; the compliance scope is recorded per product.

### E12-F9-01 · crissp evidence: the release's evidence pack                             [todo] [L]
Why        An auditor or a client's risk function asks for the same folder every time; it should be one command.
What       crissp evidence writes, per release, a folder with the certificate, the SBOMs, signatures and provenance, the
           guard results, the threat model and attack surface, the data catalog, the approvals, exceptions and accepted
           risks, and the audit chain's verification.
Done when  The folder has every part or names what is missing; nothing secret is in it.
Tests      test_evidence.py (new), test_package.py
Standards  GOV-COMP-002, SC-REL-001
Depends    E12-F9-02, E12-F8-06

### E12-F9-02 · SBOMs, signatures and provenance for every artifact                      [todo] [L]
Why        A release whose artifacts are not signed cannot be told from one that was tampered with.
What       The deploy pipeline (and crissp's own publish workflow) writes a CycloneDX SBOM per artifact, signs every
           image and package with cosign (keyless), adds SLSA provenance; the chart's admission policy verifies them
           before running.
Done when  An image without a signature is refused by the policy; the SBOM lists its components; the publish workflow
           attaches all three.
Tests      the deploy chart's tests, test_publish_workflow.py
Standards  SC-REL-001, SC-REL-003, SC-BLD-002, SC-BLD-004
Depends    —

### E12-F9-03 · The compliance scope and the AI register are recorded                    [todo] [S]
Why        Which regulations apply, and which AI is used, decides which rules weigh most.
What       crissp init lays down docs/compliance/scope.md and ai-register.md; crissp check is red when either is missing
           or older than a year, and stage Plan asks for them when the project starts.
Done when  A project without scope.md is red; a filled one passes.
Tests      test_compliance.py (new), test_stages.py
Standards  GOV-COMP-001, AI-GOV-001, AI-PROD-001
Depends    E12-F1-05

### E12-F9-04 · Vulnerabilities fixed within their deadline                              [todo] [M]
Why        A known critical vulnerability is fixed within 7 days, a high one within 30.
What       The audit step turns each new critical or high finding into a PBI with its deadline (thresholds.toml); past
           the deadline crissp check is red; an accepted risk expires after its date.
Done when  A critical CVE gets a PBI due in 7 days; on day 8 check is red with the CVE named.
Tests      test_audit.py, test_audit_accepted.py
Standards  SC-DEP-004
Depends    —

### E12-F9-05 · A new dependency is checked before it comes in                           [todo] [M]
Why        Every dependency is a promise to keep; a freshly compromised or unmaintained one is a risk taken by accident.
What       crissp check sees a new dependency in a lockfile and checks it: released in the last 12 months, older than
           the minimum release age, a licence on the allow-list, no known critical vulnerability; a failure names what.
Done when  A package released yesterday is red; a GPL licence is red; a sound one passes.
Tests      test_new_deps.py (new)
Standards  SC-DEP-001, SC-DEP-002, SC-DEP-003, SC-DEP-006
Depends    —

### E12-F9-06 · AI features are evaluated, and their score only goes up                  [todo] [L]
Why        A model, prompt or provider change can lower quality or safety without any test going red.
What       A step runs a project's versioned eval set (quality, safety, prompt-injection resistance) against its AI
           features with stand-ins in tests and the real provider only on request; the scores are held in a baseline
           that only goes up.
Done when  A lower injection-resistance score is red; the scores are on the Tests dashboard.
Tests      test_ai_eval.py (new)
Standards  AI-PROD-007, AI-PROD-004, AI-PROD-002
Depends    —

### E12-F9-07 · The release gate wants a full run at most a week old                     [todo] [S]
Why        A green full run from last month says little about today's dependencies.
What       deploy and the release refuse when the certificate's full run is older than full_run_max_age_days
           (thresholds.toml), and say how old it is.
Done when  An eight-day-old full run is refused with its date; a fresh one passes.
Tests      test_check_scripts.py, the deploy tests
Standards  TEST-GATE-005, SC-REL-004
Depends    —

### E12-F9-08 · deploy.sh asks for the passkey before it trusts the release certificate  [parked] [M]
Why        D-10, F-215, SC-REL-002, SC-REL-004: deploy.sh trusts crissp/testsuite/results/release.json, which an agent's
           shell can write as green. A deploy is a production change, and a person has to confirm it in a way an agent
           cannot.
What       Before it deploys, deploy.sh opens a dashboard page that shows the certificate: version, commit, full-run id
           and date, changes since, and guard results. The product owner confirms with their passkey (E12-F2-07), over a
           challenge that binds the certificate's hash and the commit. deploy.sh checks the assertion against the owner
           keys in approvers.json, as committed. The signed confirmation goes into the release evidence (who, when,
           what) for crissp evidence (E12-F9-01). Without the touch, or with a certificate that is not the commit being
           deployed, deploy.sh refuses and says why. --cluster-plan still changes nothing and asks for nothing.
Done when  AC-1: deploy.sh deploys only after a valid passkey assertion over this certificate and commit. AC-2: a
           certificate written by hand, one for another commit, or a missing or invalid assertion is refused, with the
           reason named. AC-3: the confirmation (person, time, certificate hash, assertion) is kept as release evidence.
           AC-4: --cluster-plan asks for no touch and changes nothing.
Tests      test_release.py and the deploy check tests: deploy.sh with a stand-in authenticator accepted; refused per
           reason; a planted green release.json refused; never a real cluster, registry or device.
Standards  SC-REL-001, SC-REL-002, SC-REL-004, GOV-ROLE-001, SEC-INT-001
Depends    D-10, E12-F2-07

### E12-F9-09 · deploy.sh asks for the passkey before it trusts the release certificate, once the project has an owner [todo] [M]
Why        D-11 (revising D-10), F-215, SC-REL-002, SC-REL-004: deploy.sh trusts crissp/testsuite/results/release.json,
           which an agent's shell can write as green. A deploy is a production change; it is the one place a solo
           project needs a confirmation an agent cannot give, at the cost of one touch per release. Replaces the parked
           E12-F9-08.
What       When approvers.json as committed names an owner (E12-F2-07), deploy.sh opens a dashboard page that shows the
           certificate (version, commit, full-run id and date, changes since, guard results) and its hash. The owner
           confirms with their passkey over a challenge that binds the certificate's hash and the commit. deploy.sh
           checks the assertion against the owner keys in approvers.json as committed, and keeps the signed confirmation
           as release evidence (who, when, what) for crissp evidence (E12-F9-01). Without an owner, deploy.sh works as
           today and says once that a passkey (crissp secure) would guard the release. The first owner's approvers.json
           is approved at the terminal, once (D-11). --cluster-plan asks for nothing and changes nothing.
Done when  AC-1: with an owner, deploy.sh deploys only after a valid passkey assertion over this certificate and commit.
           AC-2: a certificate written by hand, one for another commit, or a missing, unverified (no UV flag) or invalid
           assertion is refused, with the reason named. AC-3: the confirmation (person, time, certificate hash,
           assertion) is kept as release evidence. AC-4: without an owner, deploy.sh deploys as today and says how to
           switch the touch on. AC-5: --cluster-plan asks for no touch and changes nothing.
Tests      test_release.py and the deploy check tests: with a stand-in authenticator, deploy accepted; refused per
           reason; a planted green release.json refused; without an owner, today's behaviour and the hint; never a real
           cluster, registry or device. Dashboard tests: the page shows the certificate and hash, and its route answers
           only the page's origin.
Standards  SC-REL-001, SC-REL-002, SC-REL-004, GOV-ROLE-001, SEC-INT-001, FE-SEC-003, FE-SEC-006
Depends    D-11, E12-F2-07
