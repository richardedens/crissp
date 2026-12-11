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
