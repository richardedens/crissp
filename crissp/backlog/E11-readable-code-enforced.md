# E11 · Readable code, enforced

Why: A product project passed every lint and still grew 380 functions above complexity 15 (seven above 100) in the heart
of the product: the designer, the layouts in use, the spreadsheet. The lint did not look (no C90/PLR in ruff, no
complexity rules in ESLint), the quality ratchet accepted every knot on the day it was made, and agents add the next
branch to the function that already has 80 because that is the shortest path to green. crissp's own code has 41
functions above 15. The product owner: "I rather have the highest first-time write with the least amount of rewrite,
than fast solutions that are not maintainable because the agent cannot cope with the complexity it built itself. Follow
the best practices of enterprise software development: split it up and make it all properly testable." Limits are
enforced by tools, not goodwill; new and changed code meets them, old code gets simpler every time it is touched, a
clean part stays clean, and nothing is ever silenced. The debt is visible (a Complexity page), turned into TDD rewrite
work without losing the bigger picture (the crissp tool complexity), and the whole is shown as it is (an Architecture
page from code and tests).

## E11-F1 · The limits as lint rules                                                     [review]
Why        A function, file or component over the limit is red in the editor, the hook and the full run, in Python,
           TypeScript/React and CSS alike

### E11-F1-01 · crissp's limits in one place, a project only stricter                    [review] [M]
Why        Every check (ruff, ESLint, stylelint, the hook, the ratchet, the pages) must read the same numbers, and a
           project may tighten them but never loosen them
What       lib/limits.py: crissp's targets and hard limits (CCN 10/15, cognitive 10/15, 40/60 lines, 30/50 statements,
           nesting 3/4, params 4/6, returns 4/6, branches 8/12, nested callbacks 2/3, file 300/500, component 120/150,
           JSX depth 6, hooks 6/10, public methods 10/20, locals 10/15, CSS nesting 2/3 and compound 3/4); a
           `complexity` block in suites.json (stricter values, on_touch) documented in project.py; a looser value is
           refused as a loosened gate
Done when  every limit has one source; a stricter suites.json value wins everywhere; a looser one fails crissp check and
           the commit guard until crissp approve
Tests      test_limits (merge, stricter-only, refusal), test_project, test_guards
Depends    —

### E11-F1-02 · ruff's complexity rules, for crissp and every product                    [review] [M]
Why        ruff selected no C90 or PLR, so a 143-branch function passed the lint
What       C90, PLR, RET, PIE, ERA on top of the present selection; the thresholds from lib/limits.py passed by the
           python-lint step as ruff --config overrides, the stricter of crissp's and the project's (D-04); preview with
           explicit-preview-rules for PLR1702, PLR0904, PLR0914, PLR0917 (D-07); judged per function by the hook where a
           path is not clean yet (D-06)
Done when  a planted function over any threshold is red in crissp and in a fresh project; a project's looser pyproject
           value does not loosen it; a stricter one holds
Tests      test_python_lint, package test (fresh project), test_limits
Depends    E11-F1-01, D-04, D-07

### E11-F1-03 · ESLint's complexity rules for TypeScript and React                       [review] [M]
Why        crissp's ESLint configuration had no complexity, length or cognitive rule, so 150-branch components grew
           unseen
What       frontend-lint (and crissp's own lint): complexity, sonarjs/cognitive-complexity, max-depth, max-lines-per-
           function (60; .tsx components 150), max-lines, max-statements, @typescript-eslint/max-params, max-nested-
           callbacks, no-nested-ternary, no-else-return, react/jsx-max-depth, react/no-multi-comp; tests may be long,
           never branchy; eslint-plugin-sonarjs and eslint-plugin-react pinned with their lockfile
Done when  a planted component of 151 lines, CCN 16 or JSX depth 7 is red; a long flat test is green; the audit and
           licence steps cover the new plugins
Tests      frontend-lint tests with planted files, test_lint, licences and audit steps
Depends    E11-F1-01

### E11-F1-04 · stylelint's nesting and specificity rules                                [review] [S]
Why        Deeply nested, specific CSS is as hard to change as a deep function
What       max-nesting-depth 3, selector-max-compound-selectors 4, selector-max-id 0, selector-max-specificity 0,4,0 in
           crissp's and the frontend-lint stylelint configuration
Done when  a planted rule over each limit is red; crissp's own CSS is green or its exceptions are F8 items
Tests      test_lint with planted CSS
Depends    E11-F1-01

### E11-F1-05 · Cognitive complexity and file length for Python                          [review] [M]
Why        ruff and lizard have no cognitive complexity and no file-length rule for Python; nesting is what makes code
           hard to read
What       lib/cognitive.py on the standard library's ast, following Sonar's cognitive-complexity rules (increments for
           breaks in flow, nesting counts extra, boolean sequences once) (D-05); file length in code lines; both
           reported per function and file in lizard's shape so the hook, the ratchet and the pages read one format
Done when  scores match Sonar's published examples; a function of cognitive 16 or a file of 501 code lines is red
Tests      test_cognitive (Sonar's reference cases), test_quality
Depends    E11-F1-01, D-05

### E11-F1-06 · Upgrading never blocks on old code: limit rules judged per function, new style rules taken in once [review] [M]
Why        F-207: with the new rules, the lint ratchet makes every unchanged file that breaks a limit red after an
           upgrade, and every changed file must have no finding at all, so a one-line fix in a file with one old knot is
           refused. D-06 says legacy code never blocks a fix: the per-function hook (lib/touch.py) and the quality
           ratchet judge the limits
What       lib/lint_ratchet.py knows crissp's limit rules (ESLint complexity, sonarjs/cognitive-complexity, max-depth,
           max-lines-per-function, max-lines, max-statements, max-params, max-nested-callbacks, react/jsx-max-depth;
           stylelint max-nesting-depth, selector-max-compound-selectors, selector-max-specificity; ruff C90 and PLR09xx,
           PLR1702): outside clean-paths.json their findings are left to touch.py and the quality ratchet and are not
           counted; inside a clean part they count like any rule. The other new rules (no-nested-ternary, no-else-
           return, react/no-multi-comp, selector-max-id, ruff RET, PIE, SIM, ERA): crissp repair takes the findings of a
           folder's files into its lint baseline once, when the baseline does not yet name the rules crissp's version
           brings (a "rules" list per folder), as crissp's own write into the gates; after that a changed file is clean
           as before
Done when  in a seeded product with an existing lint baseline and an old 30-branch function, upgrading and running
           repair leaves frontend-lint and backend-lint green; a one-line change elsewhere in that file commits; growing
           that function is refused by the hook; a new nested ternary in a changed file is red; in a clean part a limit
           finding is red
Tests      test_lint_ratchet (limit rules outside and inside clean parts, rules list), test_repair (takes new rules in
           once, never again), the package test (a seeded legacy product upgrades green)
Depends    E11-F1-02, E11-F1-03, E11-F2-02, F-207

### E11-F1-07 · Test files are held to the 400-line file limit too (D-23)                [review] [S]
Why        quality.py leaves every test file out (EXCLUDE: */tests/*, test_*.py, *.test.*, …), so a test file can grow
           without limit. crissp's own test_crissp_tool.py has 991 code lines and eleven test files are over 400. A test
           file nobody can read is as unmaintainable as code. The product owner decided on 2026-12-14 that test files
           are held to the same 400 lines (D-23).
What       Design: quality.py measures test files for long_files only. Complexity and duplication keep their EXCLUDE as
           today, which D-23 does not change. One pure function, test_files(found, conf), picks the test files by
           today's test globs, excluding vendored code (node_modules, dist, build). long_files is then measured over the
           code files plus the test files. The ratchet in quality-baseline.json takes in today's test files that are
           over the limit, as it is, on the first run (as baseline_moves does for a stricter limit, E12-F1-06). From
           then on such a file only shrinks: a new test file over 400, or one that grows past its baseline, is red with
           "too long" or "grew longer". It holds in crissp and in every product, through the same quality step. The
           Complexity page and complexity tool show test files among the long files.
Done when  AC-1: a new test file of 401 code lines makes the quality step red, naming the file and "too long". AC-2: a
           test file in the baseline that grows by one line is red with "grew longer"; one that shrinks lowers its
           baseline. AC-3: the first run after the upgrade takes in today's over-limit test files as they are, so
           nothing is red at once, and the same holds in a product brought in with crissp init. AC-4: complexity and
           duplication still leave test files out. AC-5: vendored code (node_modules, dist, build) is never measured.
           AC-6: the Complexity page lists a long test file like any long file.
Tests      test_quality.py: a fixture project with a new long test file (red), a held one that grows (red) and shrinks
           (lower baseline), the first run taking them in, complexity and duplication unchanged for tests, node_modules
           skipped; the Complexity page test with a long test file. Written by a test agent first, each seen red.
Standards  QA-FLOW-002, AI-SDLC-017, TEST-ROLE-*, 09
Depends    D-23, F-233, E12-F1-06

## E11-F2 · The per-function commit hook                                                 [review]
Why        Legacy code can neither block a one-line fix nor grow: new functions meet the limits, touched legacy
           functions leave simpler, a clean part stays clean

### E11-F2-01 · The hook judges each changed function, staged against HEAD               [review] [L]
Why        Linting a touched file in full refuses every one-line fix in a file with debt, which pushes agents to silence
           the lint; not linting lets the debt grow
What       lib/touch.py: the staged diff; lizard and lib/cognitive on the staged version and on HEAD of each changed
           file; functions matched by file and name (renamed = new); a new function within the hard limits; a changed
           clean function stays within; a changed legacy function strictly simpler on one measure and worse on none;
           untouched functions left to the ratchet. The refusal names the function, its score and the limit, and says
           how to split (one job out, a test that pins behaviour first, CRISSP.md "Readable code"), never how to silence
           it. Runs in the pre-commit hook and crissp check
Done when  each of the four cases has a red and a green commit in a throwaway repository; the message names the split
Tests      test_touch (new, clean-changed, legacy-simpler, legacy-same, rename), test_template (hook)
Depends    E11-F1-01, E11-F1-05

### E11-F2-02 · clean-paths.json: a clean part stays clean                               [review] [M]
Why        Once a folder or file has no function over the limit, the full lint must hold it there without diff-awareness
What       crissp/testsuite/clean-paths.json, written by the quality step when a path reaches zero; the full lint rules
           apply there; the list only grows, a removal is a loosened gate
Done when  a path that reaches zero is added; a new knot there is red on the full lint; removing an entry is refused
           until crissp approve
Tests      test_clean_paths, test_guards
Depends    E11-F2-01, D-06

### E11-F2-03 · on_touch strict                                                          [review] [S]
Why        When the worst knots are gone, a touched legacy function should meet the limits, not only get simpler
What       suites.json complexity.on_touch "strict": a touched legacy function must be within the hard limits; going
           back to the default is a loosened gate
Done when  with strict, a simpler-but-still-over function is refused; switching back is refused until crissp approve
Tests      test_touch, test_guards
Depends    E11-F2-01

### E11-F2-04 · Splitting that only games the counter is refused                         [review] [S]
Why        part1, part2, helper2 or a function that only calls the next passes the counter and fails the reader
What       for new functions: a name ending in a number, or a bare helper, doStuff, handle or process, is refused; a
           one-statement function that only calls another new function with the same arguments is refused; tests and
           generated code excepted by crissp's rules, not by the project
Done when  each pattern has a refused and an allowed example (handleKeyDown, utf8 stay allowed)
Tests      test_touch (gaming cases)
Depends    E11-F2-01

## E11-F3 · Never silenced                                                               [review]
Why        No disable comment, noqa, per-file ignore or raised threshold gets a complex function past the checks, and
           every check proves it still works

### E11-F3-01 · The suppression hunt and the gate guard know the complexity rules        [review] [M]
Why        One noqa: C901, eslint-disable complexity, per-file ignore or raised threshold undoes every limit
What       the suppression scan finds noqa for C90/PLR/RET/SIM, eslint-disable for every rule of E11-F1-03, stylelint-
           disable for E11-F1-04, and per-file ignores of them; the hook ignores suppression comments when it measures
           and refuses a commit that adds one; a looser threshold anywhere in the project's config is a loosened gate
Done when  each marker, ignore and looser value is red in a fresh project; prose in Markdown is not (F-198)
Tests      test_suppressions, test_guards, test_touch
Depends    E11-F1-02, E11-F1-03, E11-F1-04

### E11-F3-02 · A canary for every complexity check                                      [review] [S]
Why        A check that silently stopped working looks exactly like clean code
What       before it judges, each check plants a case at run time in a temporary file: a CCN-20 function (Python and
           TS), a cognitive-20 function, a 151-line component, a noqa: C901, an eslint-disable complexity; a check that
           does not catch its canary is red
Done when  breaking a check's configuration makes its step red with "canary not caught"
Tests      test_canaries
Depends    E11-F3-01, E11-F2-01

## E11-F4 · Right the first time: agents design before they write                        [review]
Why        The product owner wants the highest first-time write with the least rewrite: every agent knows the limits and
           the enterprise practices (one job per function and component, layers, pure logic apart from I/O, testable
           seams) and names the shape before the first line

### E11-F4-01 · "Readable code" in the framework and every agent's rules                 [review] [M]
Why        The limits must be known before the code is written, not only refused after
What       a "Readable code" section in CRISSP.md and the template in one commit: the limits; guard clauses; tables
           instead of if/else chains; one component per kind; one handler per concern (keymaps, reducers); a typed
           object past 4 parameters, no boolean switch parameters; no clever compression; names from the domain; touched
           means simpler, tests that pin behaviour first, split by responsibility; the score in the commit message;
           never a disable comment. React: one component one job, state next to its use, render functions become
           components, small effects, measure before memoising. The same in the CLAUDE.md template, AGENTS.md, the
           crissp skill, brief, the server instructions and Vibe's configuration
Done when  a fresh project's agreement, AGENTS.md, skill and brief carry the section; repair brings it into an existing
           project
Tests      test_template, test_repair, test_crissp_tool (brief, instructions)
Depends    E11-F1-01

### E11-F4-02 · Design before code: the shape of a PBI before its first line             [review] [M]
Why        Agents grow a function or a component one feature at a time because the shortest path to green wins; the
           product owner wants the right structure the first time (enterprise practice: layers, single responsibility,
           pure logic apart from I/O, dependency injection, testable seams)
What       stage build and the agent rules: before building, the agent writes the PBI's shape (the components and what
           each owns; the functions with inputs and outputs; the layer each sits in: route, service, domain, repository;
           UI component, hook, store, API client) and the tests per unit; the shape is checked against the Architecture
           page's layers (E11-F7) and kept in the PBI's commit message; a function whose description needs "and" twice
           is two
Done when  stage build asks for the shape first; the template's agreement says how; a PBI built this way lands with no
           function over the targets
Tests      test_stage (build instructions), test_template
Depends    E11-F4-01

### E11-F4-03 · crissp injects the building practices when work is picked up and before the first edit [review] [M]
Why        The product owner: "inject the best practices for building before you pick things up, via crissp". Rules in a
           file are read once and forgotten; the practices must be in front of the agent at the moment it starts to
           write
What       three moments, Claude Code and Vibe alike: (1) item → doing and stage build answer with the practices card
           and ask for the PBI's shape first (E11-F4-02); (2) a SessionStart hook adds the short card (limits, design-
           first, test-first, never silence); (3) the PreToolUse hook (the one crissp guard already is) adds, on the
           first Write/Edit of a kind of file in a session, the card for that kind (Python backend by layer: route,
           service, domain, repository; React component, hook, store; CSS) and, for an existing file, the scores of the
           functions in it ("Designer is 188, limit 15: touched means simpler, take one job out, pin it with a test
           first"). Cards are crissp-owned files in the engine, a project may add its own, never remove crissp's;
           injected text stays small (a budget in E5-F2-05's context checks)
Done when  in a stand-in session, moving a PBI to doing returns the card; the first edit of a .tsx gets the React card
           and the file's scores; the second edit of the same kind gets nothing; the card's size stays within its budget
Tests      test_guards (hook output, once per kind), test_crissp_tool (item doing, stage build), test_template (hook
           wiring, Vibe config), context budget check
Depends    E11-F4-01, E11-F1-05

### E11-F4-04 · The same injection and checks as Mistral Vibe hooks                      [review] [M]
Why        The product owner: "make also the Mistral Vibe hook". Vibe works the same as Claude Code in crissp; its hooks
           (stable since 3.0, .vibe/hooks.toml, which repair already writes for crissp guard) differ: a pre_tool hook
           can only allow, deny or rewrite, never add context, so the practices go in at other moments
What       repair writes, next to the existing pre_tool guard in .vibe/hooks.toml, crissp-owned entries that all run
           `crissp practices --vibe <event>` (one entry point, the same cards and scores as E11-F4-03). (1)
           session_start (startup, clear, resume): hook_specific_output.additional_context = the short card (limits,
           design first, test first, never silence). (2) pre_agent (match main): when the prompt picks up work (a PBI
           id, "crissp: help me with build", item to doing), additional_context = the card and a request for the PBI's
           shape first; otherwise empty stdout, no tokens spent. (3) post_tool on read_file, write_file and
           search_replace: on the first file of a kind in the session, additional_context appended to the tool output =
           that kind's card (Python per layer, React, CSS) and the scores of the functions in the file; once per kind
           per session (state keyed by session_id under results/). (4) post_agent (match main): the per-function
           judgement (E11-F2-01) on the files the turn changed; a new or grown knot answers decision deny with the
           refusal as reason, so Vibe retries ("Designer grew 188 → 190, take one job out"), within Vibe's 3 retries per
           turn; never a deny for untouched debt. (5) pre_tool (strict, the existing guard): also denies a write that
           adds a suppression of the complexity rules (E11-F3-01). The entries are crissp-owned: a removed or changed
           one is put back by repair and refused by the guard; tool_name is read in its qualified form
           (file_system.read_file); output stays within the context budget
Done when  with stand-in Vibe payloads on stdin: session_start returns the card as JSON; pre_agent returns it only for
           work pick-up; post_tool adds the .tsx card and scores once, nothing the second time; post_agent denies a
           grown function with the split message and allows a turn that only leaves old debt alone; pre_tool denies an
           added noqa: C901; a fresh project's .vibe/hooks.toml carries all entries and loads in Vibe 3.x without a
           config issue
Tests      test_practices (each event, once per kind, budget), test_repair (hooks.toml entries, put back), test_guards
           (owned entries, suppression deny), test_vibe (schema of the hooks file)
Depends    E11-F4-03, E11-F2-01, E11-F3-01

### E11-F4-05 · Claude Code checks each turn too: a Stop hook that sends a grown knot back [review] [S]
Why        The product owner: both agents behave the same. Vibe's post_agent hook (E11-F4-04) sends a new or grown knot
           back within the turn; Claude Code should too, so the agent fixes the shape before the product owner ever sees
           it, not only at the commit
What       .claude/settings.json gets a crissp-owned Stop hook (and SubagentStop) running `crissp practices --claude
           stop`: the per-function judgement (E11-F2-01) on the files the session changed since its last green turn; a
           new function over the limits, or a changed one that grew, answers decision block with the refusal as reason
           (the function, its score, the limit, how to split), so Claude continues the turn and splits it;
           stop_hook_active stops a loop (one retry per turn at most, then the commit hook holds the line); untouched
           debt never blocks; the same entry point and message as Vibe's post_agent
Done when  with stand-in Stop payloads: a turn that grew a function is blocked with the split message; the retried turn
           with stop_hook_active true is let through; a turn that only left old debt alone is let through; repair writes
           the hook and puts it back when removed
Tests      test_practices (stop: grown, new, untouched, stop_hook_active), test_repair (settings.json hook), test_guards
           (owned entry)
Depends    E11-F4-03, E11-F2-01

## E11-F5 · The Complexity page, like SonarQube                                          [review]
Why        The product owner sees at one glance which functions and components are too complex and need rewriting, how
           the debt moves, and which parts are clean

### E11-F5-01 · The Complexity page on the dashboard                                     [review] [L]
Why        The product owner wants a SonarQube-like view of the candidates that are too complex and need rewriting
What       /complexity in the top bar: a quality gate verdict (new code within the limits, legacy not grown); ratings
           per part (A–E by the share of code over the limits) for backend, frontend and each folder; the distribution
           (≤10, 11–15, 16–29, 30–49, 50–99, 100+) and its trend per run; the worst functions and components with CCN,
           cognitive, length, nesting, params, file and line, their tests (from E11-F7) and whether a PBI already takes
           them; a treemap of files sized by code and coloured by worst score; the clean paths; filters per part and
           language; each candidate links to its "Readable code" PBI or offers "Plan a rewrite" (the complexity tool).
           Local only, the shared look, no CDN
Done when  the page shows crissp's own 41 candidates with the same scores as the quality step; the trend moves after a
           run; the page passes the UX suite's rules
Tests      test_dashboard_page (complexity), test_collect (history), uxsuite rules on /complexity
Depends    E11-F1-05, E11-F2-02

### E11-F5-02 · stage Build offers the next rewrite                                      [review] [S]
Why        The debt only shrinks when it shows up where the work is chosen
What       when the debt is above zero, stage (Build) and the Stages page name the trend and offer the next PBI of the
           rewrite epic; Plan offers the complexity tool when candidates have no PBI yet
Done when  with an open rewrite PBI, stage build names it; with unplanned candidates, stage plan offers the tool
Tests      test_stage
Depends    E11-F5-01, E11-F6-01

## E11-F6 · The crissp tool complexity: TDD rewrite work, with the bigger picture        [review]
Why        The debt becomes an epic with features per area and PBIs per knot, each rewritten test-first, ordered by what
           users feel and what depends on it, so a rewrite never loses how the parts work together

### E11-F6-01 · The crissp tool complexity proposes the rewrite as epic, features and PBIs [review] [L]
Why        380 knots need a plan, not 380 tickets: grouped by area, ordered by what users feel and what depends on them,
           each rewritten test-first, without losing how the parts work together
What       a crissp MCP tool and command `complexity` (Claude and Vibe): reads the scores (lizard, lib/cognitive), the
           Architecture map (E11-F7: the part, its layer, its callers and callees, the endpoints and screens it serves,
           its tests) and the speed budgets where present; proposes one epic "Readable code" with a feature per area (a
           screen, a backend service) and a PBI per function at 50 or more (lower thresholds as they go), each with: the
           target shape (components or functions and what each owns, their layer), the characterization tests that pin
           today's behaviour first (red-green on the split, then behaviour in its own commit), the before/after score,
           the parts that depend on it and must stay green, the speed measurement where it is a screen; shows the
           proposal and writes it through epic, feature and item only after the product owner says yes; a re-run
           updates, never duplicates
Done when  on a seeded project with known knots it proposes the expected areas, order and PBIs; nothing is written
           without yes; a second run adds only new candidates
Tests      test_complexity_tool (seeded project, grouping, order, idempotent re-run), test_crissp_tool
Depends    E11-F1-05, E11-F7-03

### E11-F6-02 · Deadlines that only move forward                                         [review] [S]
Why        Without a horizon the debt plateaus; a staircase (no function above 50, then 30, then 15) makes it finish
What       suites.json complexity.steps: a ceiling with a date per step, only ever lowered or brought forward; the
           quality step is red past a date with functions still above its ceiling; the Complexity page and stage show
           the next step
Done when  a passed date with a function above its ceiling is red; moving a date later is a loosened gate
Tests      test_quality, test_guards
Depends    E11-F6-01

## E11-F7 · The Architecture page: how frontend and backend work together, from code and tests [review]
Why        Nobody has to read the code to see the whole: the parts, their layers, which screen calls which endpoint,
           which tests prove what, drawn automatically and always current

### E11-F7-01 · The backend map from the code                                            [review] [M]
Why        Before splitting a function you need to see what depends on it
What       lib/architecture.py (standard library ast): the Python packages and modules, their imports, the HTTP
           endpoints (FastAPI, Flask, Django route declarations: method, path, handler), the layer of each module by
           convention and by suites.json (route, service, domain, repository); import cycles and layer breaches (a route
           reaching the database, domain importing a framework) as findings
Done when  on a seeded backend the map lists the expected modules, edges, endpoints and layers, and names a planted
           cycle and a planted layer breach
Tests      test_architecture_backend
Depends    —

### E11-F7-02 · The frontend map and its calls to the backend                            [review] [L]
Why        How the screens and the endpoints work together is what nobody can see without reading both
What       the TypeScript/React modules and their imports, the components each renders, the routes (screens), the API
           calls (fetch, axios, a generated client) with method and path; each call matched to its backend endpoint,
           unmatched calls and unused endpoints as findings; read without a TypeScript compiler at runtime (the engine
           stays on the standard library: a tokenizer good enough for imports, JSX tags and call sites, with its limits
           stated)
Done when  on a seeded app every screen → component → API call → endpoint path is drawn; a call to a missing endpoint is
           a finding
Tests      test_architecture_frontend, test_architecture_links
Depends    E11-F7-01

### E11-F7-03 · The tests on the map                                                     [review] [M]
Why        A part is only safe to rewrite when you can see which tests prove it
What       each module, endpoint and component gets the tests that reach it, from the coverage per test (pytest
           contexts, the frontend's coverage) where present, else from the tests' imports and the endpoints and screens
           they call; a part without a test, and a complex part with few, are marked as the riskiest to touch
Done when  on a seeded app each part lists its tests; an untested endpoint is marked
Tests      test_architecture_tests
Depends    E11-F7-01, E11-F7-02

### E11-F7-04 · The Architecture page                                                    [review] [L]
Why        The product owner sees how things work together, drawn from code and tests, always current
What       /architecture in the top bar: the layers left to right (screens → components → API client → endpoints →
           services → domain → data); zoom from parts to modules to functions; a click shows a part's callers, callees,
           endpoints, tests and complexity (link to /complexity); a flow view per screen (what it calls, down to the
           data); the findings (cycles, layer breaches, unmatched calls, untested parts); drawn locally (SVG, the shared
           look, no CDN), rebuilt on every run and cached per commit; the map also served to agents through
           brief/complexity so a rewrite plan keeps the whole in view
Done when  crissp's own repository and a seeded app draw without hand work; a new endpoint appears after the next run;
           the page passes the UX suite's rules
Tests      test_dashboard_page (architecture), uxsuite rules on /architecture
Depends    E11-F7-01, E11-F7-02, E11-F7-03

## E11-F8 · crissp's own code meets its limits                                           [review]
Why        crissp cannot ask of a project what its own code fails: its 41 functions above 15 are rewritten test-first,
           biggest first

### E11-F8-01 · The uxsuite's script below the limits                                    [review] [L]
Why        ux.js::(anonymous) 62, ux.js::reviewTab 45, measure.js::window.crisspMeasure 41 are crissp's worst
What       test-first: pin the page's behaviour, then split into modules per tab and per measurement, tables instead of
           branches; the score in each commit
Done when  no function in crissp/uxsuite above 15; the path is in clean-paths.json
Tests      the uxsuite's tests, unchanged and green; the quality step
Depends    E11-F2-01

### E11-F8-02 · The testsuite's Python below the limits                                  [review] [L]
Why        activity.py::session 48, workers.py::step_state 47, gate.py::check 44, collect.py::main 43,
           vibesessions.py::read 34, check.py::changed 32 and the rest of the 41
What       one commit per function, biggest first, test-first, split by responsibility (reading, deciding, writing
           apart), the score in each commit message
Done when  no function in crissp/testsuite/lib above 15; tools still at 100% lines and branches; the path is in clean-
           paths.json
Tests      tools step, gate, quality step
Depends    E11-F2-01

### E11-F8-03 · The dashboard's script below the limits                                  [review] [M]
Why        app.js::overview 32, app.js::render 17, activity.js::session 17 and others
What       test-first, one renderer per section through a table, small handlers
Done when  no function in crissp/testsuite/dashboard above 15; the path is in clean-paths.json
Tests      test_dashboard_page, lint, quality step
Depends    E11-F2-01

## E11-F9 · Speed journeys with budgets                                                  [parked]
Why        Complexity is not speed: the heavy screens get measured budgets, so the refactor order starts where users
           feel it

### E11-F9-01 · A speed journey per heavy screen, with a ratchet                         [todo] [L]
Why        Complexity is not speed; the big components are suspects until measured
What       a step for projects with a frontend: journeys with budgets (a frame under 16 ms while dragging, open under
           500 ms, a keystroke under 50 ms), React's profiler counting redraws per action; slower than the baseline by
           more than a margin is red, faster lowers it; the results feed the complexity tool's order
Done when  a seeded slow component is red; a fixed one lowers the baseline
Tests      test_speed with a seeded app
Depends    E11-F6-01

## E11-F10 · Refactoring tools: what an agent calls while it splits a knot (TypeScript and React first) [todo]
Why        An agent refactoring a complex, barely tested frontend works blind: it hears about a knot only at commit,
           writes tests for untested code by hand, splits by line count instead of responsibility, and misses callers
           and imports when it moves code. Seven crissp tool calls give it fast, deterministic answers while it works:
           the score of one function now, the tests that cover it, its callers and props, a pinning test, a split along
           what the statements share, a codemod that moves code with its imports, and the proof of one step. TypeScript
           and React first (the products' frontends), Python after.

### E11-F10-01 · The refactor tools' seam: one registry, a module per tool, the pinned TypeScript compiler [review] [S]
Why        Seven tools built side by side must not edit the same files. One registry and one way to reach the TypeScript
           compiler let each tool be its own module, built and tested apart.
What       lib/refactor_tools.py lists the tools by name and loads lib/refactor_<name>.py when it is there (each module:
           TOOL, its MCP schema, and answer(root, args) -> str). The crissp tool (server.py) offers what the registry
           loads. lib/refactor_node.py runs frontend-lint/refactor/<name>.mjs with the kit's pinned TypeScript
           (installed into crissp's cache, as the frontend lint is), a JSON request in and a JSON answer out. frontend-
           lint/refactor/ts.mjs holds what every script shares (the compiler, a file's functions and components, one
           found by name). The scripts' own tests run with node --test in the lint step, with the real compiler.
Done when  AC-1: a tool module dropped into lib/ is offered by the crissp tool with no other file changed; a missing one
           is left out. AC-2: refactor_node reaches the pinned TypeScript, and says what is missing (Node.js, npm, the
           install) instead of failing. AC-3: ts.mjs lists a .ts/.tsx file's functions, components and hooks with their
           lines, and finds one by name. AC-4: the lint step runs every frontend-lint/refactor test with the real
           compiler, and is red when one fails.
Tests      test_refactor_tools.py (registry, the server offering it, a stand-in module); test_refactor_node.py (a stand-
           in runner: request, answer, every missing piece); frontend-lint/refactor/tests/ts.test.mjs (fixtures with
           functions, arrow components, hooks).
Standards  QA-FLOW-002, QA-SIM-001, AI-SDLC-001
Depends    —

### E11-F10-02 · score: one function's or component's numbers now and at HEAD, in a second [review] [S]
Why        An agent hears a function is too complex only at commit, then guesses. A score it can ask for after every
           edit makes the refactor a tight loop.
What       score(file, function?) answers for one function or component (or every one in the file, worst first):
           complexity, cognitive complexity, lines, nesting, parameters, JSX depth and statements, each against crissp's
           limit (lib/limits.py), now and at HEAD, and which are over. TypeScript, TSX and JavaScript through the kit's
           ESLint with crissp's config on that one file; the HEAD side from git show.
Done when  AC-1: score names each number, its limit and whether it is over, for one function or every one in the file.
           AC-2: it compares with HEAD (a new file: no HEAD side). AC-3: a function that does not exist is an answer
           naming the ones that do. AC-4: one file in about a second once the kit is installed.
Tests      test_refactor_score.py with a stand-in ESLint report; frontend-lint/refactor/tests/score.test.mjs or the
           real-ESLint proof on a planted component over each limit.
Standards  QA-SIM-001, FE-CMP-001
Depends    E11-F10-01

### E11-F10-03 · covered: the tests that run this code, or none                          [review] [S]
Why        Touched means simpler, pinned by a test first. An agent cannot see which tests reach a component, so it
           refactors code no test holds.
What       covered(file, function?) answers which tests reach it: the test files that import it, directly or through
           other modules (the TypeScript import graph), the uxsuite journeys and screen tests that name its screen or
           route, and, when the frontend's coverage report is there (coverage-final.json, Istanbul), whether its lines
           ran at all. "None" says to pin it first (the pin tool).
Done when  AC-1: covered lists the tests that import the file, directly and through others, with the path between. AC-2:
           it names the journeys and screen tests of its route or screen. AC-3: with a coverage report, it says which of
           the function's lines ran; without, it says it has none. AC-4: no test reaching it is answered with "none: pin
           it first".
Tests      test_refactor_covered.py (a stand-in import graph and coverage report); frontend-
           lint/refactor/tests/covered.test.mjs (a fixture project: a component imported by a test directly, through a
           barrel file, and not at all).
Standards  TEST-GATE-001, TEST-BEH-002, QA-FLOW-002
Depends    E11-F10-01

### E11-F10-04 · uses: every caller, with the props or arguments it passes               [review] [M]
Why        A split that misses a caller breaks the build; agents grep and miss some (a re-export, a renamed import, a
           lazy import).
What       uses(file, name) answers, through the TypeScript compiler over the project: every place the component, hook
           or function is used (file, line, through which import or re-export), the props or arguments each passes,
           which props no caller passes, and the component's own imports, hooks and the API calls it makes (fetch, a
           query client, the generated client).
Done when  AC-1: uses finds every use, including re-exports, renamed and lazy imports. AC-2: per use, the props or
           arguments passed; the props no caller passes are named. AC-3: the component's imports, hooks and API calls
           are listed. AC-4: a name used nowhere is answered as such.
Tests      test_refactor_uses.py (a stand-in answer); frontend-lint/refactor/tests/uses.test.mjs (a fixture project with
           each kind of use).
Standards  FE-CMP-002, FE-CMP-003, QA-SIM-001
Depends    E11-F10-01

### E11-F10-05 · pin: a characterization test for untested code, from how it is really used [doing] [M]
Why        On untested code, writing the pinning test is the slowest step of a refactor, and the one agents skip.
What       pin(file, name) proposes a test that holds what the code does now, without writing it: for a React component,
           a Testing Library test that renders it with the props its real callers pass (uses), queries by role, label
           and text, and asserts what it shows and which handlers it calls; for a function or hook, calls with the
           arguments its callers pass. It follows the project's test runner and setup (vitest or jest, from package.json
           and its config), names the path to write it at, and says which values it could not infer.
Done when  AC-1: for a component, the proposal renders it with the props of a real caller and queries by role, label or
           text, never by test id or class. AC-2: for a function or hook, it calls it with real callers' arguments.
           AC-3: it uses the project's runner and setup, and names the test's path. AC-4: what it could not infer is
           named in the answer, never invented silently. AC-5: it writes nothing.
Tests      test_refactor_pin.py (stand-in facts); frontend-lint/refactor/tests/pin.test.mjs (fixture projects with
           vitest and jest; the proposal for a fixture component runs green there).
Standards  TEST-BEH-001, TEST-BEH-002, TEST-BEH-004, TEST-BEH-005, QA-FLOW-002
Depends    E11-F10-01, E11-F10-04

### E11-F10-06 · split: where a component or function divides along what its statements share [review] [M]
Why        Agents split by line count (part1, part2) and the hook refuses it. A proposal grouped by the state, props and
           values the statements share names the real responsibilities.
What       split(file, name) answers a split proposal, without writing it: the component's or function's statements
           grouped by the state, props, refs and values they read and write (a graph of what each statement shares);
           each group named as what it becomes (a custom hook for state and its effects, a sub-component for a JSX
           branch with its own props, a pure helper for computation without state, an API client call), with its inputs
           and outputs (the props or arguments it needs, what it returns), and the score each part and what is left
           would have. Groups that share too much to split are said to be one.
Done when  AC-1: split groups statements by what they share, and names each group's kind (hook, sub-component, helper,
           API call). AC-2: each group has its inputs and outputs. AC-3: each part's and the remainder's estimated score
           is given against the limits. AC-4: a function that cannot be split well is answered as such, with why. AC-5:
           it writes nothing.
Tests      test_refactor_split.py (stand-in facts); frontend-lint/refactor/tests/split.test.mjs (fixture components:
           state with effects, a JSX branch, a pure computation, a tangle that should stay one).
Standards  QA-SIM-001, FE-CMP-001, FE-CMP-003, FE-STATE-001, FE-STATE-002
Depends    E11-F10-01

### E11-F10-07 · move: move a file, or extract code into one, with every import rewritten [review] [M]
Why        Moving and extracting code across files is where agents break imports. The TypeScript language service does
           it mechanically.
What       move(file, to) moves a file and rewrites every import of it (the language service's edits for a file rename);
           extract(file, lines or name, to) moves a top-level function, component, hook or type into a new or existing
           file, exports it there and imports it where it was used. Both answer the edits (file, old, new) as a dry run;
           with write: true they apply them, never outside the project or into crissp's own files, and the result type-
           checks or nothing is written.
Done when  AC-1: move rewrites every import, including re-exports and path aliases from tsconfig. AC-2: extract moves
           the code, exports it, and imports it in each file that used it. AC-3: without write it changes nothing and
           lists the edits. AC-4: with write, a result that does not type-check, or an edit outside the project or into
           crissp's files, writes nothing and says why.
Tests      test_refactor_move.py (stand-in edits; the write guard); frontend-lint/refactor/tests/move.test.mjs (a
           fixture project: a move through an alias and a barrel; an extract used in two files; a result that does not
           type-check).
Standards  FE-CMP-004, QA-SIM-001, SEC-INT-001
Depends    E11-F10-01

### E11-F10-08 · check_refactor: one step proven in seconds, the tests that cover it and the limits [doing] [S]
Why        A full run per refactor step is too slow, so agents batch steps and lose track of which one broke what.
What       check_refactor(files) runs, for the files changed in the working tree (or those named): the frontend's tests
           that cover them (covered), the kit's lint on those files, and their score against HEAD (score); it says what
           went up, what is still over, and when a split only moved the count around (the same judgement as the hook's,
           E11-F2-04). It never moves the release certificate: that stays crissp check's.
Done when  AC-1: check_refactor runs only the tests that cover the changed files, and names the failures. AC-2: it lints
           the changed files and gives their score against HEAD. AC-3: a split the hook would refuse as gaming the
           counter is named. AC-4: it changes nothing: no certificate, no baseline.
Tests      test_refactor_check.py (stand-in tests, lint and score; a gamed split); the real path once in frontend-
           lint/refactor/tests.
Standards  QA-SIM-001, TEST-BEH-002, QA-FLOW-002
Depends    E11-F10-01, E11-F10-02, E11-F10-03

### E11-F10-09 · The agents are told: the refactor loop in the practices, the skill and the template [todo] [S]
Why        Tools an agent does not know to call do not help. The practices card that fires on a knot, crissp's skill and
           the project template must name the loop.
What       The practices' "over the limits" card (lib/practices.py), crissp's skill
           (template/agents/skills/crissp/SKILL.md), the template's agreement and the stage Build's help name the loop:
           covered, then pin when none; score; uses; split; move or extract; check_refactor after each step; commit with
           the score. The tools' own descriptions say when to call them.
Done when  AC-1: when an agent touches a function over the limits, the card it gets names the refactor tools in order,
           within the practices' budget. AC-2: the skill and the template's agreement describe the loop. AC-3: every
           refactor tool's description says when to call it.
Tests      test_practices.py (the card, its budget); test_template.py or the skill's tests (the loop named).
Standards  AI-SDLC-001, QA-FLOW-002
Depends    E11-F10-01 to E11-F10-08

### E11-F10-10 · The refactor tools for Python too                                       [todo] [M]
Why        The backends need the same loop; the frontend came first because that is where the products hurt most.
What       score, covered, uses, pin, split, move/extract and check_refactor answer for Python files too, with the
           standard library's ast and the coverage data the testsuite already writes (lizard's numbers for score,
           coverage contexts for covered), behind the same tool calls.
Done when  AC-1: each refactor tool answers for a .py file with the same shape as for TypeScript. AC-2: the engine stays
           standard library only.
Tests      each test_refactor_<tool>.py gains its Python cases on fixture packages.
Standards  QA-SIM-001, TEST-BEH-002
Depends    E11-F10-02 to E11-F10-08

### E11-F10-11 · explain: what is going on in this code, in plain English, and the options to make it better [todo] [M]
Why        The developer wants a lot of help with the refactor: first to understand what a knot does and why it is hard,
           in plain words, then to choose how to make it better. Numbers and a split proposal are the agent's material,
           not the developer's answer.
What       explain(file, name?) gathers what the other refactor tools know (score, covered, uses, split; whichever are
           there) and answers a brief the agent tells the developer in plain English before it changes anything: what
           the code does (what it renders, the state it keeps, the API it calls, who uses it); why it is hard to work on
           (which numbers are over the limits and which branches, effects or shared state cause them); what is risky (no
           test reaches it, many callers, props no caller passes); two or three ways to make it better, each with what
           it changes, what it costs and what it risks; and the recommended first step. Without a name it explains the
           file: its worst parts first. The tool's description and the practices tell the agent to explain first and let
           the developer choose, then do the chosen step with the loop (pin, split, move, check_refactor).
Done when  AC-1: explain answers what the code does, why it is hard, what is risky, the options with their trade-offs,
           and one recommended first step, each grounded in the facts the tools gave (no claim without one). AC-2:
           without a name it covers the file's worst parts first. AC-3: with only some refactor tools there, it says
           what it could not tell. AC-4: the tool's description and the practices card say: explain in plain English and
           let the developer choose before changing code.
Tests      test_refactor_explain.py: fixture facts per kind (an untested tangled component with many callers, a pure
           function over the limits, a hook with effects); every sentence traced to a fact; missing tools named; the
           description and the card checked.
Standards  QA-FLOW-002, QA-SIM-001, AI-SDLC-001, FE-CMP-003
Depends    E11-F10-02 to E11-F10-07

### E11-F10-12 · Two built-in refactor helpers, frontend and backend: you ask once, they run the loop and stop only for your choice [todo] [M]
Why        The developer should not have to drive nine tool calls. They say what to make simpler ("the orders screen",
           "the pricing service"); a helper that knows its side runs the tools, explains in plain English, asks which
           way, and does the chosen step until it is green.
What       crissp init and repair give every project two skills, /refactor-frontend and /refactor-backend (Claude Code:
           .claude/skills; Vibe: .agents/skills, the same text), and one Claude Code subagent, crissp-refactorer
           (.claude/agents), all crissp's own files (guards.py, repair). A skill runs in the main session, so it can
           talk with the developer: given a screen, a component, a folder or nothing (the worst parts of its side, from
           score and the complexity page), it calls explain, tells the developer in plain English what is going on and
           the options, asks which (the agent's own question tool), then hands each chosen step to crissp-refactorer:
           covered and pin first, then split, extract or move, check_refactor after each step, a commit per step with
           the score, and reports back in plain words what changed and what is next. The frontend helper knows component
           → hook → store → API client and the frontend standard (FE-CMP, FE-STATE); the backend helper knows route →
           service → domain → repository and works on Python once E11-F10-10 is there (until then it says what it can
           do: score and covered through the quality step). Neither pushes, nor changes a test's expectation to get
           green, nor raises a limit.
Done when  AC-1: crissp init and repair place both skills and the subagent, and the guard holds them as crissp's. AC-2:
           each skill explains first and asks before any change; each step it hands over ends green in check_refactor
           and is committed with its score. AC-3: the frontend helper refuses Python files and the backend helper
           TypeScript, each pointing to the other. AC-4: neither changes a test's expectation, a limit or a baseline to
           get green, nor pushes.
Tests      test_template.py and test_repair_agents.py: the files are placed, current, guarded, and name every refactor
           tool; test_guards.py: an agent's edit of them is refused; the skills' text checked for the explain-first and
           ask-before-change steps.
Standards  QA-FLOW-002, QA-SIM-001, AI-SDLC-001, AI-SDLC-011, SEC-INT-001
Depends    E11-F10-02 to E11-F10-09, E11-F10-11; Python for the backend: E11-F10-10

### E11-F10-13 · Test-first proven, frontend and backend: a new test fails on the code before it, a change keeps its tests apart [todo] [M]
Why        Coverage and approvals do not prove a test came first: code written first and a test that passes after it are
           green everywhere. The agreement says every change starts with a test that fails without it; crissp should
           check that, not trust it, for TypeScript and Python alike.
What       lib/test_first.py judges the changes between two commits (the staged ones for the hook, the ones since the
           last green state for crissp check). Rule 1, red first: every test case the changes add (pytest functions and
           parametrized cases; vitest and jest test and it blocks) is run against the code as it was before (a temporary
           worktree of the base commit with only the new test files put in) and must fail there; one that passes there
           tested nothing new, and is named. Rule 2, a change has a test: changed code that no test reached before the
           change (covered.tests_for for the frontend, coverage for Python) and that the changes add no failing-first
           test for is named: pin it first. Rule 3, tests apart from the code: a commit that changes an existing test's
           expectations (its assertions, expected values or snapshots) together with the code it covers is named, unless
           the test is new under rule 1 or the product owner approved that test (approvals.json, kind test). The hook
           runs rules 2 and 3 (fast, from the staged changes); crissp check and the full run run rule 1 too. A pure
           rename or a move (the move and extract tools) is no change of behaviour: its tests stay as they were and
           pass.
Done when  AC-1: a new test that passes on the base commit's code is red in crissp check, naming the test; one that
           fails there and passes now is green. AC-2: changed code with no test reaching it before and no red-first test
           is red, naming the function and "pin it first". AC-3: a commit that changes an existing test's expectations
           together with the code it covers is red in the hook and crissp check, unless the test is new (rule 1) or
           approved. AC-4: all three hold for Python (pytest) and TypeScript (vitest, jest). AC-5: the base commit's
           worktree is temporary and removed, and nothing in the project's tree is changed.
Tests      test_test_first.py: fixture git repositories with a Python package and a TypeScript package; a test written
           first (green), a test written after the code (red), code changed without a test (red), a test's assertion
           changed with its code (red), the same with an approval (green), a move with its tests unchanged (green);
           stand-ins for the test runners plus one real pytest run.
Standards  TEST-BEH-002, TEST-GATE-001, TEST-ROLE-002, QA-FLOW-002, AI-SDLC-011
Depends    E11-F10-03, E12-F2-06

### E11-F10-14 · The refactor tools on the website, with proof: a real run on a demo app, its transcript and screenshots made by a script [todo] [M]
Why        The product owner wants proper documentation on the crissp GitHub Pages, with screenshots that show the tools
           working, and proof. A screenshot made by hand proves nothing; a script that runs the real tools on a real
           app, and a test that holds the page to that run, does.
What       A small demo app in the repository (site/demo/refactor/: a React screen with a knot component, untested, and
           a Python service with a knot function once E11-F10-10 is there). site/refactor_proof.py drives the real
           crissp MCP server over stdio, as an agent does, through the whole loop on the demo: explain, covered, pin
           (the test written and run green), score, uses, split, extract, check_refactor, and the score before and
           after. It records every request and answer, with crissp's version and commit, in
           docs/refactor/transcript.json; renders it as transcript pages in crissp's look; and screenshots them, the
           demo screen before and after (the same pixels: the behaviour did not change), and the pinned test's green
           run, with the uxsuite's browser, into docs/images/refactor-*.png. site/refactor.html (linked from index.html,
           built by site/build.sh) shows the loop step by step from those files, and says plainly what each tool does
           and does not do yet. A test holds the page to the transcript (every tool named, the numbers shown are the
           transcript's) and the transcript to this crissp (its version; rerun when a refactor tool changes).
Done when  AC-1: site/refactor.html shows the whole loop on the demo app with the transcript's real requests and
           answers, and the before and after screenshots. AC-2: every screenshot and transcript is made by
           site/refactor_proof.py from a real run, never by hand; the transcript names crissp's version and commit.
           AC-3: the before and after screenshots of the demo screen are the same, and the pinned test ran green before
           and after. AC-4: a test fails when the page names a number or a tool the transcript does not have, or when
           the transcript is older than a refactor tool's change. AC-5: the page says what each tool does not do yet
           (Python before E11-F10-10, the limits the tools name themselves).
Tests      test_site.py (or the site's own tests): the page against the transcript, the transcript against the version
           and the tools; refactor_proof.py's steps with stand-ins; one real run in the lint or site step.
Standards  AI-SDLC-001, QA-FLOW-002
Depends    E11-F10-02 to E11-F10-09, E11-F10-11, E11-F10-12, E11-F10-13

### E11-F10-15 · Refactor traces: where the refactor tools answer wrong or are left, learned from real use [todo] [L]
Why        The refactor tools get better only from how agents really use them: which calls are refused, slow or ignored,
           which steps went red afterwards, where the agent left the loop. Today nothing is kept.
What       Design: refactor_tools.answer accepts Reply(text, facts), records the facts and passes on the text; a text-
           only answer still works, with no facts. lib/refactor_trace.py writes and reads one line per call, bounded,
           never breaking a call, with the clock passed in. Facts per tool: score (the numbers, the limits over),
           check_refactor (per file against HEAD, tests run and failed, lint findings, a gamed split, done or not),
           split (the parts proposed with kind and estimated score, or stays one), the other tools their counts. A new
           tool refactor_note: the agent says helped, wrong or partly, and why. lib/refactor_episodes.py (pure) groups
           the calls per session and unit into episodes. lib/refactor_report.py (pure) gives the report; --share
           replaces every path and name with a stable hash. Command: crissp refactor-report [--share]. No answer text
           and no code is kept. For crissp's development (from a trace a developer chooses to share) and for the project
           itself.
Done when  AC-1: every call through the registry is one line (when, tool, target file and name, session, crissp's
           version, ms, outcome answered, refused or failed with the reason), never the answer text or any code. AC-2:
           score, check_refactor and split record their facts as designed, the other tools their counts. AC-3:
           refactor_note records helped, wrong or partly with a why of at most 300 characters, per target and tool,
           offered to Mistral Vibe as to Claude. AC-4: the report groups calls into episodes (score before and after,
           check_refactor done or not, the steps, split followed or deviated from, the notes). AC-5: per tool: calls,
           refusals by reason, failures, median and slowest time, the notes' verdicts and reasons; per episode: how many
           ended under the limits with check_refactor done, and where the others left the loop (no covered or pin before
           the change, no check_refactor after). AC-6: --share gives the same report with every path and name replaced
           by a stable hash, nothing else changed. AC-7: kept in the project's git-ignored results, at most 5000 lines
           (the oldest first out); writing it never breaks a call (a full disk, an unwritable folder); standard library
           only.
Tests      test_refactor_trace.py (the line, the bound, a write that fails), test_refactor_episodes.py and
           test_refactor_report.py (pure, on fixture traces, --share included), test_refactor_tools.py (Reply and the
           facts per tool, a text-only answer), test_crissp_tool.py and test_vibe.py (refactor_note), the cli test
           (crissp refactor-report). Written by a test agent first, each seen red.
Standards  AI-SDLC-001, QA-FLOW-002
Depends    E11-F10-01
History    2026-12-14 amended. Title was: Refactor traces: every refactor tool call kept on the machine, as input to
           make the tools better; Size was: S; What was: Every call through the refactor registry is appended to
           crissp/testsuite/results/refactor/trace.jsonl in the project (git-ignored with the results, never sent
           anywhere): when, the tool, the file and name asked (not the code), how long it took, whether it answered, was
           refused (ValueError) or could not run (LookupError) and why, the answer (capped), the session when the
           agent's hook gives one, and crissp's version. The file is kept to a size (the oldest lines go first). A
           summary (lib/refactor_trace.py --summary) gives what improves the tools without the product's code: per tool
           the calls, refusals and their reasons, failures, the slow ones, and the loops (covered → pin → split →
           check_refactor) that were followed or left; that summary is what a developer may share with crissp on
           purpose.; Done when was: AC-1: every refactor tool call, answered, refused or failed, is one line in the
           trace, with its duration and outcome. AC-2: the trace stays in the project's results (git-ignored), under its
           size, and holds no code but the capped answers. AC-3: the summary names per tool its calls, refusals with
           their reasons, failures and slow calls, without the product's code. AC-4: writing the trace never breaks a
           tool call (a full disk or a read-only folder: the call still answers).; Tests was: test_refactor_trace.py: a
           call of each outcome is traced; the size cap; the summary without code; a trace that cannot be written leaves
           the answer as it is; the registry's answer goes through it.. Why: The product owner approved a redesign
           (F-225): the trace has to show where the refactor tools give wrong or useless answers and where agents leave
           the loop, without keeping any answer text or code.. Yes: akimosoft (terminal)

### E11-F10-16 · extract into an existing file leaves out what the target already declares (F-220) [todo] [S]
Why        F-220: extract into an existing file also carries the source's import of a name the target itself declares,
           and TypeScript then refuses it ("Import declaration conflicts with local declaration"); moving a group of
           helpers into one file one by one fails and leaves circular imports. E11-F10-07 waits for this before the
           product owner accepts it.
What       Design. crissp/testsuite/frontend-lint/refactor/extract-edits.mjs: the imports carried into the target drop
           every name the target declares itself and every import of the target file itself; the source keeps importing
           what it still uses from the target. Pure over the parsed files; the write path (type-checks no worse than
           before) is unchanged.
Done when  AC-1: extracting a function into a file that already declares a type the function uses writes no import of
           that name into the target, and the result type-checks no worse than before. AC-2: extracting three helpers
           one by one into the same file succeeds each time and leaves no import of a file by itself and no import cycle
           between the two files. AC-3: the dry run shows exactly the edits the write makes.
Tests      test_refactor_move.py (or a new file named for the subject) on the vitest demo's fixtures: the
           type-already-declared case, three helpers in a row, the dry run against the write. Written by a test agent
           first, each seen red.
Standards  TEST-ROLE-001, TEST-ROLE-002, TEST-ROLE-003, AI-SDLC-014, AI-SDLC-016
Depends    E11-F10-07, F-220
Coder      frontend
Stage      todo

### E11-F10-17 · split measures as score does, names parts by what they do, and says "stays one" (F-221) [todo] [M]
Why        F-221: on the vitest demo's OrdersScreen, split named two different parts CompactView, its numbers for the
           same unit differed from score's (complexity 41 and cognitive 96 against 24 and 35), and for a 4-line hook it
           proposed a part that gains nothing; no split fixture is over the limits. E11-F10-06 waits for this before the
           product owner accepts it.
What       Design. split-score.mjs measures every unit and proposed part through scores.mjs, score's one measure (no
           second count). split-propose.mjs names a part from what it does (its JSX's role, its handler's verb, its
           hook's state), and two parts never share a name; it answers "stays one" with why when no part would leave the
           unit within the limits or lower its score. A fixture over the limits (a component at complexity 11 or more)
           is split by the tests.
Done when  AC-1: for the same unit, split's numbers equal score's (complexity, cognitive complexity, lines, parameters).
           AC-2: two proposed parts never share a name, and each name comes from what the part does. AC-3: for a unit
           where no split gains anything (a short hook), split answers "stays one" with why and proposes no part. AC-4:
           on a fixture component over the limits, split proposes parts whose estimated scores are each within the
           limits.
Tests      test_refactor_split.py: score and split on the same units, the names on OrdersScreen's two branches, a short
           hook staying one, a new over-limit fixture. Written by a test agent first, each seen red.
Standards  TEST-ROLE-001, TEST-ROLE-002, TEST-ROLE-003, AI-SDLC-014, AI-SDLC-016
Depends    E11-F10-06, E11-F10-02, F-221
Coder      frontend
Stage      todo

### E11-F10-18 · uses reads a self-closing component's props right and names the barrel a use came through (F-222) [todo] [S]
Why        F-222: uses reads a sibling element's children as the component's own when the component is self-closing (the
           source of pin's bad children prop), and the `export *` barrel a use came through is not among the importers;
           two old tests (covered's AC-4, pin's AC-5) could never fail, and their real counterparts were written on the
           reviewers' branches but are not on main. E11-F10-04 waits for this before the product owner accepts it.
What       Design. uses-passes.mjs reads children only between a component's own opening and closing tags; a
           self-closing element has none. uses-via.mjs lists each barrel a use came through, `export *` included, in the
           order it was followed. The two tests that could never fail get real counterparts (the reviewers' versions, by
           the test agent).
Done when  AC-1: for `<Row />` followed by a sibling with children, uses gives Row no children prop. AC-2: a use that
           came through an `export *` barrel lists that barrel among its importers. AC-3: covered's AC-4 test fails when
           covered answers wrong (not compared with the module's own constant), and pin's AC-5 "writes nothing" runs
           with real node and fails when pin writes a file.
Tests      test_refactor_uses (or a new file named for the subject): the self-closing sibling, the export-star barrel;
           covered.test.mjs and the pin test rewritten so each can fail, each seen red against a broken copy. Written by
           a test agent first.
Standards  TEST-ROLE-001, TEST-ROLE-002, TEST-ROLE-003, AI-SDLC-014, AI-SDLC-016
Depends    E11-F10-04, E11-F10-05, F-222
Coder      frontend
Stage      todo

## E11-F11 · No rushing, enforced: the design, red first and no dodges held by code (D-12) [todo]
Why        An agent under pressure cuts the design, skips the red test or reshapes code just to get past a rule, and
           then reports it done. Prose does not stop that, and Mistral Vibe would do worse than Claude. AI-SDLC-016,
           -017, -018 and -014 are held at the points every agent must pass: the git hook, crissp check and the crissp
           tools. An agent-specific hook is never the only guard. Every refusal names the rule and the next step.

### E11-F11-01 · The refactor tools' tests run without git's environment, so a commit cannot corrupt the repository (F-217, F-223) [done] [S]
Why        A git hook sets GIT_DIR and GIT_INDEX_FILE. A test that runs git inside the hook writes into the real
           repository: twice on 2026-12-14 (every file recorded as deleted, then core.bare=true). Only one test helper
           strips them today.
What       Design: lint/refactor_tests.py runs `node --test` with without_git(env) -> dict (pure: every GIT_ variable
           dropped, everything else kept). Those tests read their own fixtures, never the commit. The hook's lint steps
           keep git's environment, because they read the commit's view with git ls-files, and a test pins that.
Done when  AC-1: with GIT_DIR and GIT_INDEX_FILE pointing at a real canary repository, a real node test that runs git
           init and git add in a temporary folder leaves the canary's config, index and HEAD byte-identical. AC-2:
           without_git keeps every variable that does not start with GIT_ and drops every one that does. AC-3: the
           hook's lint steps keep git's view of the commit: a file added with `git commit <paths>` is still linted.
Tests      test_refactor_tests.py: test_a_test_that_runs_git_under_the_hook_leaves_the_repository_alone (real node and
           git, seen red first), test_the_tests_run_without_gits_environment (seen red first); test_hook.py:
           test_the_lint_steps_keep_gits_view_of_the_commit (a pin).
Standards  AI-SDLC-002, AI-SDLC-004, TEST-ROLE-*
Depends    F-217
History    2026-12-14 amended. Title was: The hook and the checks run without git's environment (F-217); What was:
           Design: one function `clean_env(env) -> dict` in lib/hook.py's layer (pure: drops GIT_* except GIT_EDITOR-
           free names it needs, none today). The pre-commit and commit-msg hooks run every step with it; crissp check
           and run.sh do the same for their child steps. tool.mjs keeps its own guard as a second layer.; Done when was:
           AC-1: with GIT_DIR and GIT_INDEX_FILE set to a real repository, a hook step that runs `git init` and `git
           add` in a temp folder leaves that repository's config, index and HEAD byte-identical. AC-2: clean_env keeps
           every non-GIT_ variable and drops every GIT_ one. AC-3: crissp check's child steps get the same environment.;
           Tests was: test_hook.py: a stand-in step running git init/add under a hook environment pointing at a fixture
           repo (seen red first without the fix); clean_env unit tests; test_check.py for the child environment.. Why:
           The written design was wrong (F-223): stripping GIT_* from every hook step would let a newly added file
           escape the lint, because during `git commit <paths>` the commit's view is only in GIT_INDEX_FILE. The product
           owner approved the redesign that was built (7e4dcb0).. Yes: akimosoft (terminal)

### E11-F11-02 · Red first, proven, with no false pass (AI-SDLC-014; the rest of E11-F10-13) [review] [M]
Why        E11-F10-13's red_first counts a new test as red first when it fails at the base. If the runner's Python or
           node lacks the project's dependencies, every new test fails at the base on import and passes the check. A
           check that passes wrongly is worse than none.
What       Design. test_first_run.py: runner_for(root, rel, setup, steps) -> Runner(kind, argv) or why not, per test
           folder (the step's PY, else that folder's setup.venvs .venv/bin/python, else node_modules/.bin/<runner> in
           the package or a folder above; never sys.executable, uv run or npx); run_pytest and collect_pytest through
           the Runner's python, run_vitest and run_jest through node_modules/.bin. test_first.py: verdict(at_head,
           at_base) -> proven, 'was never red' or 'could not be run' (into test_first_judge.py if test_first.py would
           pass 400 lines); red_first(root, base, runners) runs HEAD and base each in its own temporary worktree.
           lib/commit_rules.py: Rule(name, check, engine_too, kind), Verdict(refused, notes), the STAGED table (gatekeep
           with engine_too False, touch, test_first.structural), staged(root) for the hook, since(root, base) for check,
           and refusal(rule, where, wrong, todo), which writes every refusal as `<RULE-ID>: <where>: <what is wrong>.
           <what to do>.` (where is path::name, a test id or a PBI id). hook.run runs the guards, then
           commit_rules.staged, collecting every refusal and saying them together. check.say_loosened calls
           commit_rules.since; check.verify calls red_first on the run path only, never --plan, never the hook. The new
           rules hold crissp's own checkout too; only gatekeep is skipped there. test_first_tree.git() and
           test_first_run's child runs drop every GIT_ variable (as lint/refactor_tests.py's without_git does), so a
           worktree made under the hook never touches the hook's index or repository; the overlay into a base worktree
           refuses a path that resolves outside it.
Done when  AC-1: a new test that fails at base and at HEAD because a dependency is missing is named `could not be run at
           HEAD: <why>`, and the check is red. AC-2: a new test green at HEAD and red at base passes, with no line.
           AC-3: a new test green at both is named 'was never red'. AC-4: pytest runs on the test folder's own venv
           python (the step's PY or setup.venvs), never sys.executable and never uv run; without a venv the test is
           'could not be run', naming setup.venvs. AC-5: vitest and jest run through node_modules/.bin/<runner>, never
           npx; without it the test is 'could not be run: npm ci in <dir>'. AC-6: the hook refuses changed code that no
           test reaches, and check refuses the AC-1 and AC-3 cases; each refusal is in the refusal format and names
           AI-SDLC-014. AC-7: crissp check --plan runs no test. AC-8: whatever the outcome, a run error included, `git
           worktree list` and `git status --porcelain` are unchanged. AC-9: hook and check run one table: a stand-in
           rule refuses in both; gatekeep is skipped in crissp's own checkout, and every other rule holds there. AC-10:
           with GIT_DIR and GIT_INDEX_FILE set as the commit hook sets them, structural and red_first leave that
           repository's index, config and HEAD byte-identical, and a staged file stays staged. AC-11: an approval of
           another path, or of other content (another sha256), does not excuse a changed test's expectations. AC-12: a
           file laid into the base worktree whose path resolves outside it is refused and nothing is written there.
           AC-13: a module a test loads by a literal path (importlib's spec_from_file_location or runpy.run_path with a
           literal file name) is reached by that test, as an import is; a test that existed before and that the change
           leaves alone still reaches what it reaches. AC-14: the touch rule counts fewer parameters as simpler, as it
           counts lower complexity, cognitive complexity and fewer lines, and its refusal says each score as it is now.
           AC-15: crissp's own check finds a runner for its own tests (its suites.json names the tools step's venv), so
           a new crissp test is judged red first, never 'could not be run' for want of a runner. AC-16: check judges
           tests apart from the code per commit since the last green one: a test changed in a commit of its own, with
           none of the code it reaches, is apart and passes, even when a later commit of the range changes that code; a
           test changed in the same commit as the code it reaches is still refused, in the refusal format; the hook,
           which judges one commit, is unchanged.
Tests      test_test_first_parts.py (runner_for per folder, the runners), test_test_first.py (verdict, red_first in
           temporary worktrees, the repository left as it was), test_commit_rules.py (the table, engine_too, the refusal
           format), test_hook.py and test_check.py (one table, --plan runs no test). Written by a test agent first, each
           seen red. test_test_first_parts.py also: a canary repository under the hook's GIT_DIR and GIT_INDEX_FILE
           (seen red first), the approval of another path and of other content, an overlay through a symlinked folder.
           For AC-13: a fixture test that loads its module by spec_from_file_location reaches it (seen red first). For
           AC-14: a function taken from five parameters to one typed object passes touch, and the refusal message shows
           today's scores. For AC-15: crissp's suites.json gives runner_for a runner for crissp/testsuite/tests. AC-16:
           a real git range test (test agent, seen red first): a test commit then a code commit passes; one commit with
           both is refused; the hook's single-commit view is pinned.
Standards  AI-SDLC-014, TEST-ROLE-001, TEST-ROLE-002, TEST-TRACE-001, QA-FLOW-*
Depends    E11-F10-13, E11-F11-01
History    2026-12-14 amended. What was: Design: a new test counts as red first only when it is green at HEAD and red at
           the base, both run by the project's own runner (its venv or uv run for pytest; its node_modules for vitest
           and jest). A test that cannot run at HEAD is named "could not be run", never passed. Runners chosen by a pure
           function `runner_for(project) -> Runner` (test_first_run.py). Wired: test_first.structural in the pre-commit
           hook (beside gatekeep.check), red_first in crissp check since the last green commit. The refusal names AI-
           SDLC-014 and the test.; Done when was: AC-1: a new test that fails at the base only because a dependency is
           missing, and also fails at HEAD, is named "could not be run" and the check is red. AC-2: a new test green at
           HEAD and red at the base passes. AC-3: a new test green at both is named "was never red". AC-4: the hook
           refuses changed code that no test reaches, and crissp check refuses a new test that was never red; both say
           AI-SDLC-014 and what to do. AC-5: no worktree or file is left behind.; Tests was: test_test_first.py: the
           missing-dependency case (seen red first against today's red_first), runner_for per project kind, the hook and
           check wiring with stand-in runners, one real pytest run.. Why: The lead architect's reconciled design (D-16,
           2026-12-14): this PBI also creates the one rule table that the hook and crissp check both read, and the one
           refusal format; it fixes E11-F10-13's red-first false pass (030cdb4).. Yes: akimosoft (terminal)
History    2026-12-14 amended. What was: Design. test_first_run.py: runner_for(root, rel, setup, steps) -> Runner(kind,
           argv) or why not, per test folder (the step's PY, else that folder's setup.venvs .venv/bin/python, else
           node_modules/.bin/<runner> in the package or a folder above; never sys.executable, uv run or npx); run_pytest
           and collect_pytest through the Runner's python, run_vitest and run_jest through node_modules/.bin.
           test_first.py: verdict(at_head, at_base) -> proven, 'was never red' or 'could not be run' (into
           test_first_judge.py if test_first.py would pass 400 lines); red_first(root, base, runners) runs HEAD and base
           each in its own temporary worktree. lib/commit_rules.py: Rule(name, check, engine_too, kind),
           Verdict(refused, notes), the STAGED table (gatekeep with engine_too False, touch, test_first.structural),
           staged(root) for the hook, since(root, base) for check, and refusal(rule, where, wrong, todo), which writes
           every refusal as `<RULE-ID>: <where>: <what is wrong>. <what to do>.` (where is path::name, a test id or a
           PBI id). hook.run runs the guards, then commit_rules.staged, collecting every refusal and saying them
           together. check.say_loosened calls commit_rules.since; check.verify calls red_first on the run path only,
           never --plan, never the hook. The new rules hold crissp's own checkout too; only gatekeep is skipped there.;
           Done when was: AC-1: a new test that fails at base and at HEAD because a dependency is missing is named
           `could not be run at HEAD: <why>`, and the check is red. AC-2: a new test green at HEAD and red at base
           passes, with no line. AC-3: a new test green at both is named 'was never red'. AC-4: pytest runs on the test
           folder's own venv python (the step's PY or setup.venvs), never sys.executable and never uv run; without a
           venv the test is 'could not be run', naming setup.venvs. AC-5: vitest and jest run through
           node_modules/.bin/<runner>, never npx; without it the test is 'could not be run: npm ci in <dir>'. AC-6: the
           hook refuses changed code that no test reaches, and check refuses the AC-1 and AC-3 cases; each refusal is in
           the refusal format and names AI- SDLC-014. AC-7: crissp check --plan runs no test. AC-8: whatever the
           outcome, a run error included, `git worktree list` and `git status --porcelain` are unchanged. AC-9: hook and
           check run one table: a stand-in rule refuses in both; gatekeep is skipped in crissp's own checkout, and every
           other rule holds there.; Tests was: test_test_first_parts.py (runner_for per folder, the runners),
           test_test_first.py (verdict, red_first in temporary worktrees, the repository left as it was),
           test_commit_rules.py (the table, engine_too, the refusal format), test_hook.py and test_check.py (one table,
           --plan runs no test). Written by a test agent first, each seen red.. Why: The independent review of
           E11-F10-13's modules (F-228) found what this PBI has to fix before it wires them into the hook: git's
           environment reaches their worktrees and test runs (staged files lost under the hook), and nothing tests that
           an approval is bound to its path and content.. Yes: akimosoft (terminal)
History    2026-12-14 amended. Done when was: AC-1: a new test that fails at base and at HEAD because a dependency is
           missing is named `could not be run at HEAD: <why>`, and the check is red. AC-2: a new test green at HEAD and
           red at base passes, with no line. AC-3: a new test green at both is named 'was never red'. AC-4: pytest runs
           on the test folder's own venv python (the step's PY or setup.venvs), never sys.executable and never uv run;
           without a venv the test is 'could not be run', naming setup.venvs. AC-5: vitest and jest run through
           node_modules/.bin/<runner>, never npx; without it the test is 'could not be run: npm ci in <dir>'. AC-6: the
           hook refuses changed code that no test reaches, and check refuses the AC-1 and AC-3 cases; each refusal is in
           the refusal format and names AI- SDLC-014. AC-7: crissp check --plan runs no test. AC-8: whatever the
           outcome, a run error included, `git worktree list` and `git status --porcelain` are unchanged. AC-9: hook and
           check run one table: a stand-in rule refuses in both; gatekeep is skipped in crissp's own checkout, and every
           other rule holds there. AC-10: with GIT_DIR and GIT_INDEX_FILE set as the commit hook sets them, structural
           and red_first leave that repository's index, config and HEAD byte-identical, and a staged file stays staged.
           AC-11: an approval of another path, or of other content (another sha256), does not excuse a changed test's
           expectations. AC-12: a file laid into the base worktree whose path resolves outside it is refused and nothing
           is written there.; Tests was: test_test_first_parts.py (runner_for per folder, the runners),
           test_test_first.py (verdict, red_first in temporary worktrees, the repository left as it was),
           test_commit_rules.py (the table, engine_too, the refusal format), test_hook.py and test_check.py (one table,
           --plan runs no test). Written by a test agent first, each seen red. test_test_first_parts.py also: a canary
           repository under the hook's GIT_DIR and GIT_INDEX_FILE (seen red first), the approval of another path and of
           other content, an overlay through a symlinked folder.. Why: The build showed three things the criteria miss,
           and without them the new hook refuses honest code (A-18 holds crissp's own checkout). The test reach follows
           only import names, while crissp's tests load lib modules by path (spec_from_file_location), so every change
           to check.py reads as untested. touch counts fewer parameters as no simplification (F-237), so bundling five
           parameters into one typed object is refused. And crissp's own suites.json names no venv, so red_first would
           say 'could not be run' for every new test of crissp itself.. Yes: akimosoft (terminal)
History    2026-12-14 amended. Done when was: AC-1: a new test that fails at base and at HEAD because a dependency is
           missing is named `could not be run at HEAD: <why>`, and the check is red. AC-2: a new test green at HEAD and
           red at base passes, with no line. AC-3: a new test green at both is named 'was never red'. AC-4: pytest runs
           on the test folder's own venv python (the step's PY or setup.venvs), never sys.executable and never uv run;
           without a venv the test is 'could not be run', naming setup.venvs. AC-5: vitest and jest run through
           node_modules/.bin/<runner>, never npx; without it the test is 'could not be run: npm ci in <dir>'. AC-6: the
           hook refuses changed code that no test reaches, and check refuses the AC-1 and AC-3 cases; each refusal is in
           the refusal format and names AI- SDLC-014. AC-7: crissp check --plan runs no test. AC-8: whatever the
           outcome, a run error included, `git worktree list` and `git status --porcelain` are unchanged. AC-9: hook and
           check run one table: a stand-in rule refuses in both; gatekeep is skipped in crissp's own checkout, and every
           other rule holds there. AC-10: with GIT_DIR and GIT_INDEX_FILE set as the commit hook sets them, structural
           and red_first leave that repository's index, config and HEAD byte-identical, and a staged file stays staged.
           AC-11: an approval of another path, or of other content (another sha256), does not excuse a changed test's
           expectations. AC-12: a file laid into the base worktree whose path resolves outside it is refused and nothing
           is written there. AC-13: a module a test loads by a literal path (importlib's spec_from_file_location or
           runpy.run_path with a literal file name) is reached by that test, as an import is; a test that existed before
           and that the change leaves alone still reaches what it reaches. AC-14: the touch rule counts fewer parameters
           as simpler, as it counts lower complexity, cognitive complexity and fewer lines, and its refusal says each
           score as it is now. AC-15: crissp's own check finds a runner for its own tests (its suites.json names the
           tools step's venv), so a new crissp test is judged red first, never 'could not be run' for want of a runner.;
           Tests was: test_test_first_parts.py (runner_for per folder, the runners), test_test_first.py (verdict,
           red_first in temporary worktrees, the repository left as it was), test_commit_rules.py (the table,
           engine_too, the refusal format), test_hook.py and test_check.py (one table, --plan runs no test). Written by
           a test agent first, each seen red. test_test_first_parts.py also: a canary repository under the hook's
           GIT_DIR and GIT_INDEX_FILE (seen red first), the approval of another path and of other content, an overlay
           through a symlinked folder. For AC-13: a fixture test that loads its module by spec_from_file_location
           reaches it (seen red first). For AC-14: a function taken from five parameters to one typed object passes
           touch, and the refusal message shows today's scores. For AC-15: crissp's suites.json gives runner_for a
           runner for crissp/testsuite/tests.. Why: F-241: crissp's own check refused four tests the test agent had
           changed in a commit of their own (6e597f5), because rule 3 judges the whole range since green as one change;
           its own answer says a test changed in a commit of its own is apart, and there is no route to approve a
           changed test file. The product owner chose to judge per commit (2026-12-14).. Yes: akimosoft (terminal)

### E11-F11-03 · The design is in the item before the code, and matches what is built (AI-SDLC-016) [todo] [L]
Why        "Design before code" is prose today. An agent can write the code first and a design afterwards, or none at
           all. When the shape changes while building, the design is never updated, so it stops describing the code.
What       Design. crissp/tool/pbi_design.py: Unit, render, units(block) -> list[Unit], from_args(list[dict]) ->
           list[Unit] or ValueError; each unit starts with `- `path::name`` so the text survives amend's quote; plus one
           RENDER row and the design row of AMENDABLE in pbi_format. lib/design.py: missing(units, changed) ->
           list[path::name] (the units a commit adds, by test_first_units.changed with new=True, not in the Design);
           held: item -> review refused without a Design for a PBI without a Stage. lib/commit_msg.py: parsed(message)
           -> Message (git's trailer rule in pure Python: Agent-Role and Agent-Session), named(message) -> the item from
           the subject prefix `E<n>-F<m>-<nn>: `, `E<n>-<nn>: ` or `F-<n>: ` only (a PBI: trailer is not read);
           backlog_root(root), the main working tree from `git worktree list --porcelain`; the MESSAGE rules named_item,
           item_ready and in_design in the refusal format. commit_rules gets MESSAGE, message(root, text, changes), and
           a per-commit loop in since, so crissp check catches a commit made with --no-verify. hook.main takes `commit-
           msg <file>` under the git-free environment where needed; MERGE_HEAD is not asked. template/githooks/commit-
           msg (and its .githooks copy) is a three-line launcher that runs the pre-commit launcher with `commit-msg <abs
           path>`; pre-commit passes "$@" on. Placement with no file growing: repair_git.fix_hook loops over
           template/githooks/, guards.OWNED holds `.githooks/*` and `template/githooks/*` on its one line,
           repair.drifted uses the prefix `.githooks/`, cli.plan_init a one- line comprehension. backlog_tools.NAMES
           gets design. stages.py, CRISSP.md and the template's agreement say the shape is in the PBI's Design (one
           commit, framework and template).
Done when  AC-1: item writes and shows a Design; units() reads back exactly what render() wrote, and so does a round
           trip through amend and crissp approve amendment. AC-2: a code commit whose subject names no item, an item not
           in doing, or one without a Design is refused; the refusal names AI-SDLC-016 and the next step. AC-3: a commit
           that adds a unit not in the Design is refused and names `path::name`; once the Design names it, the same
           commit passes. AC-4: moves, renames, changes to existing units only, commits that touch only docs, the
           backlog or tests, and merges are not asked about the design. AC-5: item refuses review without a Design.
           AC-6: amend can propose a design, and crissp approve amendment applies it, rendered as units. AC-7: the item
           is read from the subject prefix only; a PBI: trailer is not read. AC-8: crissp check names a commit since the
           last green state that breaks AC-2 or AC-3 (for example one made with --no-verify). AC-9: the commit-msg hook
           reads the backlog of the main working tree. AC-10: in a project crissp init brought in, the commit-msg hook
           is placed, guarded (an agent's edit and drift are refused) and turned on, and it refuses a commit made the
           way Vibe makes them; guards.py, repair.py and cli.py do not grow. AC-11: how an F-xx commit that adds units
           is treated follows the product owner's decision on it.
Tests      test_pbi_design.py (render and units round trip, through amend too), test_design.py (missing, held),
           test_commit_msg.py (parsed, named, backlog_root, the rules), test_commit_rules.py and test_check.py (MESSAGE,
           since per commit), test_hook.py (commit-msg, merges), test_repair.py, test_guards.py and test_cli.py
           (placement, guard, no file growing), the package test (a fresh project's commit-msg hook), test_stage and
           test_template. Written by a test agent first, each seen red.
Standards  AI-SDLC-016, AI-SDLC-010, AI-SDLC-005, QA-FLOW-*
Depends    E11-F10-13
History    2026-12-14 amended. What was: Design: the item tool takes a `design`: a table of units (name, owns, inputs,
           outputs, layer, tests), stored in the PBI under "Design". A pure parser `design.units(item_text) ->
           list[Unit]` (lib/design.py). The commit- msg hook: a commit that changes code (touch.judged) names one PBI or
           finding in its subject. That item must be in `doing` with a design, and every unit the commit adds
           (test_first_units.changed) must be named in it. Otherwise it is refused: "add `traced` to E11-F10-15's design
           first (AI-SDLC-016)". `item` refuses `review` without a design. A finding's fix that adds units needs a
           design on the finding the same way.; Done when was: AC-1: item writes and shows a design; design.units reads
           it back. AC-2: a code commit naming no item, an item not in doing, or one without a design is refused, with
           the rule and the next step. AC-3: a commit that adds a function or component not in the design is refused and
           names it; once the design names it, the same commit passes. AC-4: moves, renames and docs-only commits are
           not asked. AC-5: item refuses review without a design. AC-6: the same refusal reaches Mistral Vibe (git hook,
           crissp tools), proven in a project crissp init brought in.; Tests was: test_design.py (the parser, pure);
           test_hook.py commit-msg cases on a fixture repo (each seen red first); test_crissp_tool.py for item; the
           package test's fresh project.. Why: The lead architect's reconciled design (D-16, 2026-12-14): one commit-msg
           hook through the pre-commit launcher, its rules in lib/commit_msg.py on the shared rule table, the item read
           from the subject only, the backlog read from the main working tree, and the Design field's format in
           crissp/tool beside the PBI format.. Yes: akimosoft (terminal)

### E11-F11-04 · A dodge of a rule is named (AI-SDLC-017)                                [todo] [L]
Why        The limits only see the shape after a change. A function can drop under a limit because state moved to module
           level, its parameters folded into a catch-all bag, or its statements went into numbered parts. The number
           improves while the design gets worse, and today nothing notices.
What       Design. lib/dodges.py (pure): Pair (one function at base and at HEAD, frozen: rel, name, sources, lines);
           py_signature by ast and ts_signature by arch_lexer (standard library, no Node); module_state (a: state moved
           to module level) and arg_bag (b: a catch-all argument bag), both tied to the function's own diff, a test
           patch is evidence only; flag_folds (d: statements folded where they do not belong), a note that needs the
           callers (arch_calls); dodged(Pair) -> list[str] for (a) and (b). touch.check calls a new _judged per function
           (one typed object: rel, name, before, now, side, rules): verdict, gamed, dodged, skipped when
           approvals_file.approved; touch.check goes from 11 to at most 10. The gaming message names AI-SDLC-017 in the
           refusal format. commit_rules gets the REVIEW table with one row for (d), shown by crissp check only. The fold
           note is computed, never stored, so E11-F11-05's review can call flag_folds over the item's diff.
Done when  AC-1: (a) planted in Python (the 2026-12-14 module clock) and in TypeScript is refused, naming `rel::fn`, AI-
           SDLC-017 and 'inject it as a parameter or one typed object'. AC-2: (b) planted (`**kwargs`, `opts: dict`, TS
           `opts: any`) is refused. AC-3: a new `part1` or `helper2` is refused, and the message names AI- SDLC-017.
           AC-4: the honest shapes are not named: a frozen dataclass or TypedDict, a TS interface, an injected clock, a
           split into functions named for what they do, an untouched module seam, a test patching a constant. AC-5: a
           function that was never over a limit is not judged by (a), (b) or (d). AC-6: (d) appears as a note in crissp
           check's output, and the commit goes through. AC-7: after `crissp approve <file> --why`, that content passes
           and the entry is recorded with why, by and at; a later change is judged again. AC-8: Python that does not
           parse stops the commit with a message. AC-9: touch.check ends at a complexity of at most 10, and lizard runs
           once per commit.
Tests      test_dodges.py (pure: each pattern planted in Python and TypeScript, the honest shapes), test_touch.py
           (_judged, the approval, the parse error, one lizard run), test_commit_rules.py (the REVIEW row),
           test_check.py (the note shown). Written by a test agent first, each seen red.
Standards  AI-SDLC-017, AI-SDLC-011, QA-SIM-*, QA-FLOW-002
Depends    E11-F10-13
History    2026-12-14 amended. What was: Design: for each function a commit changes that was over a limit at the base
           and is under it now, compare base and HEAD (Python by ast, TypeScript by the kit's compiler). Patterns, each
           one pure detector in lib/dodges.py: (a) new module-level state the function now reads, and that a test
           patches (monkeypatch.setattr, vi.spyOn/vi.mock on a module value); (b) named parameters replaced by **kwargs,
           *args, an untyped dict or an options bag without a type; (c) new functions numbered or named
           part/step/helper<n> (check_refactor's detector, shared); (d) statements moved into a function that has other
           callers and gains a flag parameter. (a)–(c) refuse in the hook, naming AI-SDLC-017 and the better shape (one
           typed object, an injected dependency). (d) is listed for the independent review. The product owner can accept
           one with crissp approve and a reason.; Done when was: AC-1: each pattern, planted in a fixture that drops a
           function under the limit, is named with the function and the rule (Python and TypeScript). AC-2: the honest
           shapes (a typed object, an injected clock, a split by responsibility) are not named. AC-3: a function that
           was never over a limit is not judged. AC-4: refused in the hook for (a)–(c); (d) in crissp check's review
           list. AC-5: crissp approve with a reason lets one through, and that is recorded.; Tests was: test_dodges.py:
           one planted fixture per pattern, plus the honest counterpart (each seen red first); the 2026-12-14 module-
           level clock as a regression fixture; the node test for the TypeScript side.. Why: The lead architect's
           reconciled design (D-16, 2026-12-14): the dodges are judged inside touch.check, beside the limits and the
           gaming judge, so lizard runs once and touch.check (cyclomatic 11) gets split; the fold note is a review note
           in crissp check, never a refusal; TypeScript is read with the engine's own lexer.. Yes: akimosoft (terminal)

### E11-F11-05 · An independent review before review, as a step the tools hold (AI-SDLC-017, -018) [todo] [L]
Why        Today the independent reviewers caught weak tests that could never fail, and an unproven criterion. But they
           only ran because the product owner pushed. What a tool cannot judge (a dodge listed for review, a rushed
           design) needs a reader who did not write the code, every time.
What       Design: a crissp tool `review` gives a reviewer exactly what it needs: the item, its design, its acceptance
           criteria, the standard's rules it names plus AI-SDLC-014..018, the diff since the item started and the dodge
           list. The reviewer answers per criterion (proven, partly, not) and per rule. The verdict is written to the
           item's Review section with the reviewing session. `item` moves to `review` only with a verdict from a session
           other than the one in the commits' Agent-Session trailer, and only with no "not". Honest limit: a session id
           is not proof of independence. This makes skipping the review visible and deliberate, but cannot make it
           impossible. D-13 asks whether that is enough.
Done when  AC-1: review returns the item, design, criteria, the named rules and the diff, never the whole standard.
           AC-2: item refuses review without a verdict, with one from the authoring session, or with one that has a
           "not". AC-3: the verdict and its session are in the item. AC-4: works the same from Mistral Vibe (its task
           agent as the reviewer), proven in a fresh project.
Tests      test_crissp_tool.py for review and item (each seen red first); the package test's fresh project with Vibe's
           config.
Standards  AI-SDLC-014, AI-SDLC-017, AI-SDLC-018, AI-SDLC-005
Depends    E11-F11-03, E11-F11-04

### E11-F11-06 · Builder and reviewer check each other, then the product owner approves (D-13) [todo] [L]
Why        D-13: one reviewer who writes "proven" is again an agent grading its own claim. Two agents hold each other to
           the criteria and the rules, and the product owner has the last word.
What       Design: the review is rounds, kept in the item's Review section by the review tool (E11-F11-05). In a round
           the reviewer refuses (the criterion or rule, the file and line, why) or proves: a "proven" must name the test
           that proves it, and the tool checks that the test exists and carries `covers: <AC>`. The builder answers each
           refusal with a fix (a commit) or a reason. The reviewer checks again in the next round. The builder checks
           the reviewer's work too: a verdict naming a test that does not exist or does not cover the criterion is
           refused by the tool and sent back. `item` moves to review only when the last round has no open refusal. A
           refusal still disputed after two rounds goes to the product owner as an open point, never dropped. Then
           `crissp approve review` shows what waits (items, rounds, open points) and the product owner accepts the batch
           with one approval, D-11's way. That moves the items to done; agents never do.
Done when  AC-1: a round records refusals and proofs per criterion and rule. AC-2: a "proven" naming no test, a missing
           test or one without covers for that criterion is refused by the tool. AC-3: item refuses review while a
           refusal is open; an answered and rechecked refusal closes. AC-4: after two rounds a disputed refusal is an
           open point shown to the product owner. AC-5: crissp approve review accepts the batch with one approval and
           moves exactly those items to done; an agent's own call cannot. AC-6: the same from Mistral Vibe, in a fresh
           project.
Tests      test_review.py (rounds, the proof check against real test files with covers lines; each seen red first);
           test_crissp_tool.py for item; the approve tests for the batch; the package test's fresh project.
Standards  AI-SDLC-014, AI-SDLC-017, AI-SDLC-018, TEST-TRACE-001, SEC-INT-001
Depends    D-13, D-11, E11-F11-05

### E11-F11-07 · A PBI is amended only with the product owner's yes (amend, crissp approve amendment) [done] [M]
Why        AI-SDLC-016 says to change the design first when the shape changes, and TEST-ROLE-003 says the product owner
           approves the criteria. Today nothing can amend a PBI: the item tool only writes new ones and moves them. So a
           redesign lives in a finding while the PBI keeps describing what was not built (F-223, F-224).
What       Design. (1) lib/backlog_amend.py, pure apart from one write: parse(pbi_text) -> list[Amendment] (the waiting
           proposals); propose(root, Proposal) -> str (Proposal: the id, the fields to change: title, what, done_when,
           tests, standards, size, and why) writes the proposal below the PBI, leaves its text as it is, and answers
           with the command for the product owner; applied(pbi_text, Amendment, Said) -> str puts the new fields in and
           keeps the old ones in the PBI's History line, with why, who said yes and how. (2) The crissp tool `amend`
           calls propose; it is in Vibe's tool list too. (3) lib/approve_amendment.py: `crissp approve amendment
           [<id>]`, like approve_tests: shows each field now and proposed, asks on crissp approve's route
           (lib/approval_route.py: the agent's own question, a terminal, a trusted signature), and writes after the yes
           from one snapshot of the epic files, refusing with 'ask again' when a file changed since the question.
           Without an id, every waiting amendment is in one question (D-11). (4) backlog_amend.held refuses review while
           an amendment waits; server.py's item calls it, and crissp.item, which the UX suite's writers call, is that
           same held item (F-227). The tests are written first by a test agent from these criteria (D-15).
Done when  AC-1: amend writes a proposal (fields, why, date) below the PBI and leaves the PBI's text unchanged; it
           refuses an unknown id, a field a PBI does not have, an empty why, and a PBI that is done. AC-2: crissp
           approve amendment <id> shows each field now and proposed, and changes nothing without the product owner's yes
           on approve's route. AC-3: after the yes, the fields are the proposed ones, and the old text, why, who and via
           are in the PBI's history. AC-4: without an id, every waiting amendment is shown and applied with one yes.
           AC-5: item refuses review while an amendment waits, and names the command. AC-6: no tool an agent calls
           applies an amendment: only approve's route writes it. AC-7: amend is offered to Mistral Vibe as it is to
           Claude.
Tests      test_backlog_amend.py (parse, propose, applied: pure, on fixture epic files); test_approve_amendment.py (a
           stand-in Yes on each route, no yes, one yes for many, like test_approve_tests.py); test_crissp_tool.py (the
           amend tool, item refusing review); the Vibe config test. Written by a test agent first, each seen red.
Standards  AI-SDLC-016, TEST-ROLE-003, GOV-ROLE-002, SEC-INT-001
Depends    D-11, D-15, F-223, F-224
History    2026-12-14 amended. What was: Design. (1) lib/backlog_amend.py, pure apart from one write: parse(pbi_text) ->
           list[Amendment] (the waiting proposals); propose(root, Proposal) -> str (Proposal: the id, the fields to
           change: title, design/what, done_when, tests, standards, size, and why) writes the proposal below the PBI,
           leaves its text as it is, and answers with the command for the product owner; applied(pbi_text, Amendment,
           Said) -> str puts the new fields in and keeps the old ones in the PBI's history line, with why, who said yes
           and how. (2) The crissp tool `amend` calls propose; it is in Vibe's tool list too. (3)
           lib/approve_amendment.py: `crissp approve amendment [<id>]`, like approve_tests: shows each field now and
           proposed, asks on crissp approve's route (lib/approval_route.py: the agent's own question, a terminal, a
           trusted signature), and writes applied only after the yes. Without an id, every waiting amendment is in one
           question (D-11). (4) backlog_files.move refuses review while an amendment waits. The tests are written first
           by a test agent from these criteria (D-15).. Why: Point 4 of the design described a hold in
           backlog_files.move, but review showed that the machine writers (ux_verdicts, ux_backlog, rewrite) go past it
           and past server.py's wrappers (F-227). What was built and accepted in review round 4 is a hold around the
           tool's item that every writer reaches.. Yes: akimosoft (terminal)

## E11-F12 · The workflow: every PBI through Orchestrator, Architect, Tester, Coder, Reviewer and the human approver (D-16) [todo]
Why        D-15 keeps the roles apart only through the coordinator's care: it writes the briefs and checks every hand-
           off itself. A tired or hurried coordinator, or Mistral Vibe, can skip a stage. Here the stage is in the PBI,
           each hand-off is a check in code, crissp writes each role's brief, and the commit hook holds each role to its
           paths. A refusal sends the PBI back to the role that has to fix it, and only the human approver ends it.

### E11-F12-01 · A PBI's stage and its hand-offs, kept in the PBI (the workflow tool)    [todo] [M]
Why        Today a PBI only knows todo, doing, review or done. Which role has it, who handed it over and why it went
           back are known only to the coordinator's memory.
What       Design. lib/workflow.py (pure): Stage (todo, architect, tester, coder, reviewer, approver), STATUS per stage,
           next_stages(stage); stage_of(block) with fallbacks (todo -> todo, doing -> architect, review -> approver);
           history(block) -> list[Handoff(from, to, by, why, commit)], amend's entries skipped; handed_over(block,
           Handoff, date) sets Stage, the heading's status and one History entry through pbi_format. The History frame:
           one field line per entry, `<date> <verb>. <details>. Why: <why>. <Key>: <value>`, read from the right by
           known keys (Yes, By, Commit, Round); a hand-off is `2026-12-14 handed over. architect → tester. Why: … By: …
           Commit: <sha>`; amend's line stays as built. lib/workflow_tool.py: the `workflow` tool (read, refusals, one
           atomic write; a hand-off to approver checks backlog_amend.held) and held, the status lock: item id+status on
           a PBI with a Stage is refused, naming workflow. lib/backlog_tools.py is the one joiner and hold chain, built
           like refactor_tools: NAMES (workflow_tool, backlog_amend, later design and F12-03, -05), tools(), handlers(),
           held(root, args) running every module's held in order. In server.py amend's three join lines become the
           joiner's three, checked_item calls backlog_tools.held, item = checked_item, complexity passes the server
           module to rewrite; server.py ends at 493. backlog_amend.handlers is deleted, held stays. ux_verdicts hands a
           PBI with a Stage over through workflow (accept -> approver, send back -> coder). Both SKILL.md copies list
           workflow. The six stages (Discover to Release) stay the stage tool's. The board (dashboard,
           crissp/testsuite/dashboard/tests- board.js, data from lib/collect.py) shows the team: lib/collect.py adds per
           PBI its stage, coder and hand- offs (workflow.history) and, for a PBI without hand-offs, its commits by role
           from lib/pbi_roles.py (pure: role_of(subject) reads the role a commit subject names in its parenthesis, test
           agent, build agent, reviewer, the product owner, else the main session; commits(root, id) reads git log
           --grep of the id, git's environment dropped). A card shows its stage and coder; its details list the
           hand-offs, or the commits by role, above the block.
Done when  AC-1: workflow answers a PBI's stage, every hand-off in order (from, to, by, why, commit) and the next
           stages. AC-2: a hand-off to a stage that does not follow is refused, names the stages that do, and leaves the
           file unchanged; reviewer -> architect, tester, coder or approver passes. AC-3: one hand-off writes exactly
           one History entry in the frame, sets Stage and sets the heading status (architect to reviewer is doing,
           approver is review), all in one write. AC-4: no workflow call moves a PBI to done. AC-5: a PBI without a
           Stage reads todo when it is todo, architect when it is doing, and approver when it is in review. AC-6: item
           id+status on a PBI with a Stage is refused with 'use workflow', from the tool and from crissp.item (the UX
           suite); without a Stage it moves as before; a hand-off to approver is refused while an amendment waits. AC-7:
           an unknown, parked or done PBI, an empty why or by, and a commit that does not exist are each refused with
           the reason. AC-8: workflow is offered to Mistral Vibe as it is to Claude. AC-9: the board, stage, brief and
           dashboard read a PBI with a Stage and History as before. AC-10: the UX verdict moves a PBI with a Stage
           through workflow, and server.py does not grow past 493. AC-11: a board card shows the PBI's stage (the role
           that has it now) and its coder; a PBI without a Stage shows the stage AC-5 reads. AC-12: a card's details
           list the PBI's hand-offs in order, each with from and to, by, why and the commit's short sha, and its
           amendments with their date and whose yes, above the block. AC-13: for a PBI without hand-offs, the details
           list its commits in order, each with its short sha, subject and the role its subject names (test agent, build
           agent, reviewer, the product owner), or the main session when it names none; a PBI with no commits says so.
           Every text on the card is escaped.
Tests      test_workflow.py (pure: stages, stage_of, history, handed_over); test_crissp_tool.py (the workflow tool, the
           lock, the joiner, crissp.item held); test_backlog_amend.py green; the ux_verdicts tests; test_vibe.py; the
           board, stage and brief tests on a fixture with Stage and History. Written by a test agent first, each seen
           red. For AC-11 to AC-13: test_pbi_roles.py (pure: role_of per subject form; commits on a real git
           repository), test_collect.py (the stage, coder, hand-offs and commits in the board data), and the board's
           JavaScript test of the card and its details (an escaped subject included). Written by a test agent first,
           each seen red.
Standards  AI-SDLC-005, AI-SDLC-014, TEST-ROLE-001, TEST-ROLE-002, GOV-ROLE-002
Depends    D-16, E11-F11-07
History    2026-12-14 amended. What was: Design: the stages are architect, tester, coder, reviewer and approver. todo
           comes before architect, doing covers architect to reviewer, review is approver, and done is the product
           owner's. (1) lib/workflow.py, pure: Stage, Handoff(from_stage, to_stage, by, why, commit); next_stages(stage)
           -> tuple[Stage, ...] (the reviewer can go to architect, tester or coder as well as approver; every other
           stage only forward); history(pbi_text) -> list[Handoff]. (2) The crissp tool `workflow`: with an id, it gives
           the PBI's stage, its history and what comes next. With id, to and why, it hands over, writing one History
           line and the Stage field, and refuses a stage that does not follow, naming the ones that do. It refuses
           approver → done: only crissp approve ends a PBI. item's status follows the stage. (3) Offered to Vibe as to
           Claude.; Done when was: AC-1: workflow answers a PBI's stage, its hand-offs (from, to, by, why, commit) and
           its next stages. AC-2: a hand-off to a stage that does not follow is refused and names the ones that do;
           reviewer → architect, tester or coder is allowed. AC-3: each hand-off is one History line in the PBI, and the
           status follows the stage (architect…reviewer is doing, approver is review). AC-4: no workflow call moves a
           PBI to done. AC-5: a PBI already in doing without a Stage reads as architect, and its first hand-off says so.
           AC-6: offered to Mistral Vibe as to Claude.; Tests was: test_workflow.py (next_stages and history, pure, on
           fixture epic files); test_crissp_tool.py (the workflow tool, the refusals, the status); the Vibe test.
           Written first by a test agent, each seen red.. Why: The lead architect's reconciled design (D-16,
           2026-12-14): this PBI also owns the one chain of holds, which closes the bypass the UX suite's writers had
           (F-227), and the History frame every hand-off uses.. Yes: akimosoft (terminal)
History    2026-12-14 amended. What was: Design. lib/workflow.py (pure): Stage (todo, architect, tester, coder,
           reviewer, approver), STATUS per stage, next_stages(stage); stage_of(block) with fallbacks (todo -> todo,
           doing -> architect, review -> approver); history(block) -> list[Handoff(from, to, by, why, commit)], amend's
           entries skipped; handed_over(block, Handoff, date) sets Stage, the heading's status and one History entry
           through pbi_format. The History frame: one field line per entry, `<date> <verb>. <details>. Why: <why>.
           <Key>: <value>`, read from the right by known keys (Yes, By, Commit, Round); a hand-off is `2026-12-14 handed
           over. architect → tester. Why: … By: … Commit: <sha>`; amend's line stays as built. lib/workflow_tool.py: the
           `workflow` tool (read, refusals, one atomic write; a hand-off to approver checks backlog_amend.held) and
           held, the status lock: item id+status on a PBI with a Stage is refused, naming workflow. lib/backlog_tools.py
           is the one joiner and hold chain, built like refactor_tools: NAMES (workflow_tool, backlog_amend, later
           design and F12-03, -05), tools(), handlers(), held(root, args) running every module's held in order. In
           server.py amend's three join lines become the joiner's three, checked_item calls backlog_tools.held, item =
           checked_item, complexity passes the server module to rewrite; server.py ends at 493. backlog_amend.handlers
           is deleted, held stays. ux_verdicts hands a PBI with a Stage over through workflow (accept -> approver, send
           back -> coder). Both SKILL.md copies list workflow. The six stages (Discover to Release) stay the stage
           tool's.; Done when was: AC-1: workflow answers a PBI's stage, every hand-off in order (from, to, by, why,
           commit) and the next stages. AC-2: a hand-off to a stage that does not follow is refused, names the stages
           that do, and leaves the file unchanged; reviewer -> architect, tester, coder or approver passes. AC-3: one
           hand-off writes exactly one History entry in the frame, sets Stage and sets the heading status (architect to
           reviewer is doing, approver is review), all in one write. AC-4: no workflow call moves a PBI to done. AC-5: a
           PBI without a Stage reads todo when it is todo, architect when it is doing, and approver when it is in
           review. AC-6: item id+status on a PBI with a Stage is refused with 'use workflow', from the tool and from
           crissp.item (the UX suite); without a Stage it moves as before; a hand-off to approver is refused while an
           amendment waits. AC-7: an unknown, parked or done PBI, an empty why or by, and a commit that does not exist
           are each refused with the reason. AC-8: workflow is offered to Mistral Vibe as it is to Claude. AC-9: the
           board, stage, brief and dashboard read a PBI with a Stage and History as before. AC-10: the UX verdict moves
           a PBI with a Stage through workflow, and server.py does not grow past 493.; Tests was: test_workflow.py
           (pure: stages, stage_of, history, handed_over); test_crissp_tool.py (the workflow tool, the lock, the joiner,
           crissp.item held); test_backlog_amend.py green; the ux_verdicts tests; test_vibe.py; the board, stage and
           brief tests on a fixture with Stage and History. Written by a test agent first, each seen red.. Why: The
           product owner wants to see on the board who did what on a story and where it stands now (2026-12-14): today
           the roles are named only in commit messages and in the coordinator's memory, and AC-9 only kept the board
           reading a PBI as before.. Yes: akimosoft (terminal)

### E11-F12-02 · A new PBI is made for the workflow (item creation)                      [review] [S]
Why        A PBI written loosely ("works well", one line of criteria, no coder named) cannot be tested from its criteria
           or handed to the right coder. The orchestrator's PBI is the Architect's and the Tester's whole input.
What       Design. crissp/tool/pbi_format.py (pure, standard library only) is the one PBI format: BODY (Why, What,
           Design, Done when, Tests, Standards, Depends, Coder, Stage, History; labels with no colon, padded to 11
           columns), INDENT 11, WIDTH 120, the one heading regex (parked included), CODERS, AMENDABLE (title, what,
           design, done_when, tests, standards, size, coder; key -> label, description, enum), field_lines(label, value)
           through a per-label RENDER table, span, value, with_field, appended, criteria(done_when) -> list[Criterion(id
           'AC-n', number, text)] ([] when not numbered, never raises), unnumbered(text) -> reason or None,
           checked(fields) (the refusals of a new PBI: criteria, coder) and block(id, title, size, fields) (a new PBI
           with Coder and 'Stage todo'). backlog_files.item does dispatch and I/O only (cyclomatic 13 to at most 6),
           loads pbi_format by path, and its schema gets coder (an enum, required for a new PBI), numbered done_when and
           an optional design. backlog_amend drops its copies and generates amend's schema from AMENDABLE. rewrite._pbi
           and the UX suite's ux_backlog write numbered criteria and a coder (backend for Python, frontend for JS, CSS
           and UX proposals). The new-PBI refusals sit in the writer, so every writer gets them.
Done when  AC-1: item refuses a new PBI whose done_when does not start with `AC-1:`, has text before it, a gap, a repeat
           or an empty criterion; the answer shows `AC-1: … AC-2: …`, and nothing is written. AC-2: item refuses a coder
           that is missing or not backend, frontend or both, names the three, and writes nothing. AC-3: item refuses
           empty standards and accepts — (today's behaviour, pinned). AC-4: a written PBI carries `Coder <coder>` and
           `Stage todo` in BODY order; criteria() returns every id, number and text in order, wrapped lines included.
           AC-5: criteria() gives [] for unnumbered text and never raises; the old fixture epic is read, moved, shown
           and amended as before. AC-6: item's schema has coder (an enum) and describes numbered criteria; amend can
           propose coder, and any other value is refused. AC-7: the complexity proposal (write) and the UX proposal's
           approval write PBIs with numbered criteria and a coder, and get the same refusals. AC-8: there is one format:
           backlog_amend has no copy of the field layout, BODY, INDENT or the heading regex; backlog_files.py does not
           grow, and item ends at a complexity of at most 10.
Tests      test_pbi_format.py (pure: the constants, field_lines, span and value, criteria, unnumbered, checked, block);
           test_crissp_tool.py (item's refusals and schema); test_backlog_amend.py stays green and gains coder; the
           rewrite and ux_backlog tests and fixtures. Written by a test agent first, each seen red.
Standards  TEST-ROLE-003, TEST-TRACE-001, AI-SDLC-016
Depends    D-16
History    2026-12-14 amended. What was: Design: item, when it writes a new PBI, refuses one whose done_when is not
           numbered criteria (AC-1: …, AC-2: …). It also refuses one without `coder` (backend, frontend or both), or
           whose standards are empty and not "—". It writes Stage: todo and the coder. A pure function
           criteria(done_when) -> list[Criterion] (lib/workflow.py) reads them back, for the Tester's brief and the
           coverage check. The tool's input schema gains `coder`.; Done when was: AC-1: item refuses criteria that are
           not numbered, and says how they should look. AC-2: item refuses a PBI without coder backend, frontend or
           both. AC-3: a written PBI carries Stage: todo and its coder, and criteria() reads its criteria back in order.
           AC-4: PBIs written before this keep working: read, moved and shown as before.; Tests was: test_workflow.py
           (criteria, pure); test_crissp_tool.py (item's refusals and what it writes; the old fixture epic still read).
           Written first by a test agent, each seen red.. Why: The architects' designs for E11-F11-02, -03, -04,
           E11-F12-01 and -02 were reconciled into one by the lead architect (D-16, 2026-12-14), so there are no double
           decisions: this PBI owns the one PBI format, which the others use.. Yes: akimosoft (terminal)

### E11-F12-03 · crissp writes each role's brief                                         [todo] [M]
Why        Today the coordinator writes every brief by hand. A brief is only as good as its care: today one sent agents
           to a test helper that ran the main checkout instead of their worktree. Claude and Vibe should get the same
           brief for the same role, from crissp.
What       Design: one template per role (crissp/template/agents/roles/architect.md, tester.md, coder.md, reviewer.md:
           what the role owns, may touch and never touches, what it hands over, and how it reports). lib/briefs.py
           (pure): brief(role, pbi, rules) -> str fills in the PBI (why, what, design, criteria), only the standard's
           rules it names plus AI-SDLC-014..018, the paths the role may write, and how to run its tests in its own
           worktree. The crissp tool `brief_for` (id, role) answers it, and refuses a role that is not the PBI's stage.
           The coordinator passes the brief on whole; the agent skill says so. crissp init and repair place the
           templates, guarded as crissp's own files.
Done when  AC-1: brief_for answers, per role, the PBI's why, what, design and criteria, only the named rules plus AI-
           SDLC-014..018, the paths the role may write, and the commands to run in its worktree. AC-2: it refuses a role
           that is not the PBI's stage. AC-3: the Tester's brief lists every criterion it must cover; the Coder's says
           it never touches a test and names the tests to make green; the Reviewer's says it refuses or proves per
           criterion and rule, and names where a refusal sends the PBI. AC-4: a project crissp init brought in has the
           templates, and the guard refuses an agent's edit of them. AC-5: the same brief reaches Mistral Vibe.
Tests      test_briefs.py (per role, pure, on a fixture PBI); test_crissp_tool.py (brief_for, its refusal);
           test_template.py and the package test's fresh project (the templates placed and guarded). Written first by a
           test agent, each seen red.
Standards  AI-SDLC-001, AI-SDLC-010, AI-SDLC-015, TEST-ROLE-001, TEST-ROLE-002, SEC-INT-001
Depends    E11-F12-01, E11-F12-02

### E11-F12-04 · Each role is held to its paths in every commit (the commit hook)        [todo] [L]
Why        TEST-ROLE-002 says the implementing agent cannot edit test files. Today nothing stops that: only the
           coordinator's check of each commit.
What       Design: a commit for a PBI carries two trailers: `Role:` (architect, tester, coder or reviewer) and `PBI:`.
           The commit-msg hook (lib/role_paths.py, one pure function allowed(role, coder, path) -> bool plus the hook's
           check) refuses a commit whose role is not the PBI's stage, and a path the role may not write. Tester: tests
           and fixtures only. Coder: code, never tests, and backend or frontend paths only as the PBI's coder says (from
           suites.json's parts). Architect and reviewer: no code or test files; they write through the crissp tools. A
           commit with no PBI that changes code is refused (E11-F11-03 holds the design). The paths come from
           suites.json, so a product's layout is its own. Honest limit: a trailer can be written falsely by the agent;
           the hand-off history, the reviewer and the human approver are there for that.
Done when  AC-1: a tester commit touching code, and a coder commit touching a test or fixture, are refused, naming the
           path and the rule. AC-2: a coder commit outside its part (a backend coder in app/frontend) is refused. AC-3:
           a commit whose Role is not the PBI's stage is refused, and names the stage. AC-4: the allowed commits pass,
           and docs-only and backlog-only commits are not asked. AC-5: a product's own part folders are used, read from
           suites.json. AC-6: the same refusal for a commit made by Mistral Vibe, in a fresh project.
Tests      test_role_paths.py (allowed, pure, per role and part); test_hook.py (commit-msg cases on a fixture repo); the
           package test's fresh project. Written first by a test agent, each seen red.
Standards  TEST-ROLE-002, AI-SDLC-001, AI-SDLC-004, AI-SDLC-005, SEC-INT-001
Depends    E11-F12-01, E11-F12-02, E11-F11-01

### E11-F12-05 · Every hand-off is a check, and a refusal sends the PBI back to the role that fixes it [todo] [L]
Why        A stage that can be left on a say-so is no stage. Each hand-off needs its proof, and a refusal needs to reach
           the role that can fix it, not end in a note.
What       Design: workflow hands over only after the gate of the stage it leaves, each gate one function in
           lib/workflow_gates.py. - architect → tester: the design is in the PBI (E11-F11-03), and the criteria and
           design are approved by the product owner (D-15, TEST-ROLE-003; batched, D-11). - tester → coder: the tester's
           commit holds only tests, every criterion has a test with covers, and every new test is red at that commit
           (E11-F11-02). - coder → reviewer: the coder's commits touch no test, the tests are green, the units built are
           in the design, there is no dodge (E11-F11-04), and crissp check is green. - reviewer → approver: the last
           round has no open refusal (E11-F11-05, -06). A reviewer's refusal names architect (the design or a criterion
           is wrong), tester (a test is wrong or missing) or coder (the code is wrong), and workflow moves the PBI there
           with the refusal. Rounds are counted; after two on the same refusal it goes to the product owner. approver →
           done is crissp approve only.
Done when  AC-1: each hand-off is refused while its gate fails, naming what is missing. AC-2: each passes when its gate
           holds, proven on a fixture repo through the whole workflow. AC-3: a refusal to architect, tester or coder
           moves the PBI there with the refusal in its history. AC-4: the same refusal a second time goes to the product
           owner as an open point. AC-5: only crissp approve moves a PBI from approver to done. AC-6: the same from
           Mistral Vibe, in a fresh project.
Tests      test_workflow_gates.py (one per gate, refused and passed, on a fixture repo); an end-to-end test that walks
           one fixture PBI through every stage and one loop back; the package test's fresh project. Written first by a
           test agent, each seen red.
Standards  TEST-ROLE-001, TEST-ROLE-002, TEST-ROLE-003, AI-SDLC-014, AI-SDLC-016, AI-SDLC-017, GOV-ROLE-002
Depends    E11-F12-01..04, E11-F11-02..07

### E11-F12-06 · crissp approve's routes get a module of their own, so a new route never grows gatekeep [done] [S]
Why        gatekeep.py is at exactly its 400-line limit since E11-F11-07 added the amendment route (F-226). D-20 adds
           `crissp approve design`, and E11-F12-05 may add more. Squeezing each onto gatekeep's existing ROUTES line
           would be the dodge AI-SDLC-017 forbids.
What       Design: lib/approve_routes.py owns ROUTES (test → approve_tests, amendment → approve_amendment) and
           dispatch(argv, root), which returns the route's exit code, or None when argv names no route. gatekeep.main
           calls approve_routes.dispatch first and keeps only the gate's own approval. A new route is one row in
           approve_routes.ROUTES and never a gatekeep line. src/crissp/cli.py and the commands' behaviour stay as they
           are.
Done when  AC-1: `crissp approve test …` and `crissp approve amendment …` behave exactly as before (the same output and
           return codes, on every route). AC-2: a stand-in route added to approve_routes.ROUTES is reached by `crissp
           approve <name>` without any change to gatekeep.py. AC-3: gatekeep.py has no route table and no import of
           approve_tests or approve_amendment, and ends below its 400-line limit. AC-4: `crissp approve <file> --why` (a
           gate's change) is unchanged.
Tests      test_approve_routes.py (dispatch, a stand-in route, None for no route);
           test_approve_amendment.py::test_crissp_approve_amendment_goes_to_the_amendments_route and the approve_tests
           route test stay green; the gatekeep tests stay green; quality's line count of gatekeep.py. Written by a test
           agent first, each seen red.
Standards  AI-SDLC-016, AI-SDLC-017, TEST-ROLE-*
Depends    D-20, F-226, E11-F11-07
