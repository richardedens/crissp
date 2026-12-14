# testsuite: proof that the product works

What `crissp/check.sh`, `crissp/check-all.sh` and `crissp/test.sh` run and show. What differs per product is one
configuration, [suites.json](suites.json); everything else here is the framework's and the same in every product.
This repository is a product of its own: its parts are the framework's tests, the deploy template and the audit of the
pinned test tools.

## The product's parts: suites.json

`lib/project.py` reads and checks it; a mistake is a message that says where, never a confusing run.

| Field | What it says |
|---|---|
| `product`, `monogram` | the name in the top bar (default: the folder's name and its first letter) |
| `steps` | the suites of a run, in order: `key`, `label`, `dir` (where it runs), `run` (a bash command), `seconds`, `coverage`, `gate` (the coverage gate holds it), `sources` / `omit` / `fail_under` (what coverage measures, leaves out, the least it accepts), `tests` (where its test files are, for the dashboard), `full_only` (a build, a browser check), `when` (the step exists while this path does), `parallel` / `memory_mb` (its tests spread over the workers this machine has, and what one worker needs) |
| `paths` | what `crissp/check.sh` runs when a file changes: `{match, steps}`, first match wins; a match is a path, a folder `…/` or a name anywhere `*/name` |
| `shared` | the product's shared ground (`{match, why}`): a change there needs the full run |
| `notes` | what needs no test, besides Markdown, the backlog and `docs/` |
| `setup` | `venvs` (a part's `.venv` from its `requirements-dev.txt`), `npm` (a part's `node_modules`), `needs` (`{command, hint}`: never installed, the hint says how) |
| `audit` | what `lib/audit.py` scans: `pip`, `npm`, `fs`, `config`, `dockerfiles`, `images`, `own_images`, `python`; `sast` (the code Semgrep scans) and `sast_rules` (the project's own rules folders); `missing: "skip"` lists a place that is not there yet instead of failing on it (the template names the default places) |
| `texts` | the dashboard's texts for the product (`e2e`, `journeys`) |

A step's command gets `CRISSP_ROOT`, `RESULTS`, `STEP`, `JUNIT`, `COVERAGE_JSON`, `COVERAGE_FILE`, `TOOLS` and the
helper `covered <pytest arguments>` (`lib/steps.sh`): pytest under coverage, lines and branches, of the step's
`sources`, with the JUnit XML and the coverage JSON where the dashboard and the gate read them. `PY=.venv/bin/python
covered …` runs it in a part's own venv; without `PY` it runs with the pinned tools ([requirements.txt](requirements.txt))
through `uv`. The helper `frontend_lint` (`lib/frontend_lint.py`) lints the step's folder with crissp's own tools:
[frontend-lint/](frontend-lint/) pins ESLint 9 and stylelint with their plugins at exact versions, with the lockfile and
the configs. They are installed once per toolkit with `npm ci` into crissp's cache (`CRISSP_CACHE`, else
`$XDG_CACHE_HOME/crissp`, else `~/.cache/crissp`), never into the project, and both always run (a warning counts
too). They lint the project's own files only (`lib/sources.py`): what git lists, so every `.gitignore` counts, and
never a build folder (`dist`, `build`, `node_modules`, `coverage`, `.next`, …). ESLint holds React hooks to
`rules-of-hooks` and `exhaustive-deps` (`frontend_lint --react-compiler` adds the React Compiler's rules); stylelint
uses its recommended rules, as crissp's own CSS: mistakes, not layout. Both hold crissp's limits for readable code
(`lib/limits.py`, from the standard's `thresholds.toml`, E11-F1-03/04, E12-F1-04): complexity and cognitive complexity 10
(eslint-plugin-sonarjs), nesting 3, 50 lines a function and 150 a `.tsx` component, 400 a file, 50 statements, 4
parameters, 3 nested callbacks, no nested ternary, no `else` after a `return`, JSX 5 deep, one class component a file; a `*.test.*` file may be long, never branchy;
CSS at most 3 rules deep, 4 compound selectors, specificity 0,4,0 and no id. crissp's own JavaScript and CSS are held
to the same (`lint/own_lint.py`, through the lint ratchet), and `lint/planted.py` proves both configurations with code
planted one over each limit.
A project that already has code gets its lint baseline from `crissp repair --yes` or `crissp init` (each
`frontend_lint` step without one, and each `ruff_check` step whose folder is there, held per function: below), and `crissp lint --baseline` writes them all again: what is found now goes into
`crissp/testsuite/lint-baseline.json` (commit it), and from then on the findings only go down (`lib/lint_ratchet.py`:
an unchanged file keeps at most its counts per rule, a new or changed file is clean, a green run with fewer shrinks
it). A rule the project switches off goes into `crissp/testsuite/lint-exceptions.json`, `{"exceptions": [{"rule",
"why", "by", "since"}]}` (with `file` for one path, as a glob, or `match` for one line, as a pattern: `"rule": "no
cover"` and a `match` take a line out of coverage): its findings are not counted, every run and the dashboard's Lint
tile say so. The file switches nothing off until the product owner ran `crissp approve
crissp/testsuite/lint-exceptions.json --why "..."` on it as it is now (F-177). Suppression comments do nothing: ruff
runs with `--ignore-noqa --extend-select E9,F63,F7,F82,S`, ESLint with `--no-inline-config`, stylelint with
`--ignore-disables`, and coverage ignores `# pragma: no cover`.
A product's other frontend commands are its own (`npm test`, …).

**A parallel step** (`"parallel": true`) gets `WORKERS` and `WORKERS_WHY` from `lib/workers.py`: the tightest of the
CPUs less one, three quarters of the available memory per `memory_mb` (default 256), and the step's test files; at
least 1, `CRISSP_WORKERS=<n>` to set it. With more than one, `covered` runs pytest-xdist (`-n $WORKERS --dist loadfile`:
a test file stays on one worker) and coverage measures every worker (`results/coverage-<step>.rc`: `parallel`,
`patch = subprocess`) and combines them, so the gate sees the whole. A part's own venv (`PY=…`) then needs pytest-xdist
and coverage 7.10 or newer. The run prints the count (`passed (11s, 15 workers)`), `crissp check --plan` says it and why,
and `python3 crissp/testsuite/lib/workers.py` shows this machine. Tests in a parallel step must not share a fixed port
or file with each other.

**A database in a parallel step**: one PostgreSQL server for the whole run, never one per worker (a server per worker
costs its memory and start-up per CPU, and `memory_mb` would have to carry it). A session fixture gives each worker a
database per worker on that server, named after `PYTEST_XDIST_WORKER`:

```python
@pytest.fixture(scope="session")
def database_url():
    name = f"test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"  # test_gw0, test_gw1, … or test_main
    with admin() as db:  # the one server, its maintenance database
        db.execute(f'DROP DATABASE IF EXISTS "{name}"')
        db.execute(f'CREATE DATABASE "{name}"')
    url = SERVER_URL.rsplit("/", 1)[0] + "/" + name
    migrate(url)
    yield url
    with admin() as db:
        db.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
```

The server is the Compose `postgres` service or one the step starts before pytest; the workers only make databases.

The coverage gate is a step of its own, `gate`, right after the last gated step. A step a change touches that is gated
brings the gate along.

## The commands

| Command | What it does |
|---|---|
| `crissp/check.sh --plan` | what changed since the last green commit, what it would run and how long |
| `crissp/check.sh` | runs only what the changes can affect (`lib/impact.py`), then moves the release certificate to this commit |
| `crissp/check-all.sh` | every step: the full run, the release certificate (`lib/release.py`) |
| `crissp/test.sh --dashboard` | the Tests dashboard and the UX suite on one local server, 127.0.0.1:8766 (`CRISSP_DASHBOARD_PORT`); `--ux` opens the UX suite |
| `crissp/testsuite/run.sh [--quick] [step…]` | the steps themselves (after `setup.sh`), without the certificate |

The scripts are doors: the logic is Python in `lib/` (`check.py`, `run.py`, `setup_plan.py`), tested at 100% lines and
branches. Commit first: the checks test what is committed. One run at a time: a lock in `results/.run.lock`.

Without git there is nothing to compare with: `check.sh` says so and stops (exit 2, "run git init and commit");
`check-all.sh` still runs every step for proof, but writes no certificate.

The project is `CRISSP_ROOT`, or the current directory: the scripts export it, so the libraries never find the project
from their own place. The engine's own files (the dashboard page, `crissp/look`, the UX page) are found next to the code.

## What a change runs (lib/impact.py)

In order, the first that matches decides: shared ground of every project (the check, run and setup scripts, the gate,
the certificate, this map, `suites.json`, the pinned tools, `.gitignore`) and the product's `shared` → the full run;
`CHANGELOG.md` and `VERSION` → a check of the release notes; Markdown, the backlog, `docs/`, the coverage baseline and
the product's `notes` → nothing; the product's `paths` → those steps; anything else → the full run, because a targeted
run cannot vouch for a file no rule names.

## The coverage gate (lib/gate.py)

Coverage may only go up, per gated step: its total lines and branches may not drop; a file may not drop; a file at 100%
stays there; a new file starts at 100%; every line added or changed since the baseline's commit is covered and every
branch on it taken both ways (file:line when not); `# pragma: no cover` only with a reason after a dash. Files are named
by their path in the project, however coverage named them. `coverage-baseline.json` starts absent: the first green
full run with a commit sets it. `python3 crissp/testsuite/lib/gate.py --accept "reason"` only for honest reasons.

## The release certificate (lib/release.py)

A full run writes `results/release.json`: the commit, whether tracked code had uncommitted changes or changed during
the run, every step's result. `crissp/deploy.sh` asks `release.py check`: green, at most 7 days old, about exactly the
code being deployed, every step of the product's full run among its results. `crissp/check.sh` moves it on for the
changes it tested.

## Approvals from another platform (lib/approvers.py, lib/signed.py)

`crissp approve` records the product owner's yes from their agent's own question (Claude Code, Vibe) or their
terminal. Where an agent has neither, as in a platform's container (DevOS, for example), the platform gives it (F-203):

1. The agent runs `crissp approve <file>... --why "..."`. It prints the one question, which starts with the approval
   id: `crissp approve A-xxxxxxxx: approve, as the product owner, ...`. The id is bound to every file's content now
   and to the reason (`lib/asked.py`, `code`).
2. The platform shows the product owner that question in its own app. On *Approve*, it signs their answer (below)
   with its Ed25519 key and hands it to the agent. The model never sees the key.
3. The agent runs `crissp approve <file>... --why "..." --by "Name <email>" --via <platform> --answer <signed
   answer>`. All three flags or none. crissp checks the answer and records `{file, sha256, why, by, at, via}` in
   `approvals.json`, like any approval (`at` is the time of the yes). Anything off refuses with one sentence and
   records nothing.

**The signed answer** is the platform's token, the same form as a signed baseline (`crissp init --baseline`):
`base64url(payload) + "." + base64url(signature)`: base64url (RFC 4648, `-` and `_`), without `=` padding (padding is
tolerated, `+` and `/` are not). The payload is canonical JSON, byte for byte:

- UTF-8; an object with exactly these six keys, all strings except `files`, an object of strings:
  `approval` (the id crissp asks), `at` (ISO 8601 with its zone, e.g. `2026-12-06T10:00:00+00:00`), `by` (the person,
  as in `--by`), `files` (each path as crissp names it, relative to the project root, with forward slashes → the
  lowercase hex SHA-256 of the file's content now, `""` for a file that is removed), `via` (as in `--via`), `why`
  (the reason, as in `--why`, without leading or trailing whitespace);
- keys sorted by code point, at every level; no whitespace between tokens (separators `,` and `:`);
- non-ASCII characters as themselves (UTF-8), never `\u` escapes.

That is Python's `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()`. crissp
refuses a payload that is not exactly this form. The signature is Ed25519 (RFC 8032, pure, not prehashed) over exactly
the payload's bytes: 64 bytes. `lib/signed.py` is crissp's one Ed25519, in the standard library, tested with RFC
8032's vectors; it checks a signed baseline and a signed yes alike.

**The trusted approvers**: `crissp/testsuite/approvers.json`, read from the commit (`HEAD`), never the working tree:

    {"approvers": [{"via": "<platform>", "key": "<the 32-byte public key, standard base64>"}]}

`crissp init --baseline <file> --trust <platform>=<key>` writes it (and vouches for it as crissp's own). It is a gate:
changing it needs the product owner's `crissp approve` in their own question or at their terminal, and a signed answer
never approves it. As committed it must also be approved (its content in `approvals.json`), else no key is trusted.

**What crissp checks**, in this order: the files do not include `approvers.json`; a key is trusted for `--via`; the
answer has the form above; its signature is one of those keys'; the payload is canonical with the six fields; `via`,
`by` and `why` equal the flags; `files` names exactly the files given, each with its content now; `approval` equals
the id crissp asks for them now; `at` has a zone, is at most 5 minutes ahead of this machine's clock and at most 24
hours old.

**A new project's starting gates** (`crissp init --baseline <file> --trust <platform>=<key>`): a platform's scaffold
writes its template's gate files (a `pyproject.toml`, a `tsconfig.json`, `suites.json` ...) before the first commit,
and the hook would refuse that commit until each is approved. The platform signs a baseline, the same token form, with
the payload `{"at", "baseline" (the repository's folder name), "by" (who created the project), "files" (each gate
file → its sha256), "via" (the platform)}`, nothing else. `crissp init` checks it with the key `--trust` gives (or the
one `approvers.json` already trusts for that platform; another key for it is refused) and records each file as
approved (`via: <platform> (signed baseline)`, the token kept as `signed`), then writes the key into `approvers.json`
next to the ones it trusts. Refused, nothing recorded: unsigned, changed after signing, another key, another
repository, a file that is no gate or not the content signed, or a repository that already has commits. A later
loosening of those files still needs `crissp approve`.

## Approving an item's tests (lib/approve_tests.py, lib/approval_route.py)

The tests the customer approves are the specification (D-09). `crissp approve test <item> [<criterion>]` approves an
item's tests, those of one acceptance criterion or every one. The tests are `tests/api/<item>.json` (the API cases)
and `tests/ui/<item>.json` or `tests/ui/<item>-<screen>.json` (the journeys). A test is every JSON object in them that
names its `criterion` (`AC-1`). The command shows what is approved before the yes: each case or journey as written,
and the sha256 of its file's normalised content (LF line endings, no trailing whitespace). It takes the product owner's
yes on the same route as a gate's change, and on no other (`lib/approval_route.py`):

1. their Approve in their agent's own question tool (the question starts `crissp approve A-xxxxxxxx:`), read from the
   session log the agents' guard protects;
2. `approve` typed at a terminal (`/dev/tty`, never an agent's piped stdin);
3. a platform's signed answer (`--by "Name <email>" --via <platform> --answer <signed answer>`), checked against the
   key `approvers.json` trusts for it, as committed and approved. Its payload is the gate's, with the files' hashes of
   their normalised content and the reason the question names.

Each test gets an entry `{kind: "test", item, criterion, path, sha256, route, by, at}` in `approvals.json`, plus the
platform's `signed` answer on route 3. Approving the same test again replaces its entry. The agents' guard refuses an
agent's own write of `approvals.json`. The commit hook and `crissp check` are red on a kind-test entry that crissp
approve could not have written: a field missing, a hash that is not the test's content, or a route that is none of
the three without a trusted platform's signature of that very content. A hand-written entry with the right hash and
one of the three routes still passes, as a gate's does: the review of the pull request is the backstop.

## Amending a PBI (lib/backlog_amend.py, lib/approve_amendment.py)

An approved PBI changes only with the product owner's yes (E11-F11-07, TEST-ROLE-003). The crissp tool's `amend`
proposes: the new fields (title, what, done when, tests, standards, size) and why, written as a quote below the PBI,
so its own text stays as it is and no backlog reader takes the proposal for its fields. `crissp approve amendment
[<id>]` shows each field now and proposed, and why, and applies the proposal only after the yes on crissp approve's
route (above); without an id, every waiting amendment is in one question and one yes. Applied, the old fields go into
a History line with the why and who said yes on which route. What is written is what was shown: the epic files are
read once, and a file that changed after the question (a late proposal) is refused with "ask again", nothing written.
While a proposal waits, the PBI does not move to review, through the tool's `item` and the UX suite's writers alike.

## Setup (setup.sh, lib/setup_plan.py)

Installs only what is missing or out of date, quiet when everything is there: a part's venv (missing, broken, moved or
stale), a part's `node_modules`; it asks for `uv` and for what `setup.needs` names, never installs them.
`CRISSP_PYTHON` picks the python3 for the venvs.

## The CVE audit (lib/audit.py)

The scanners the product names, decided from their JSON, never their exit codes: pip-audit on resolved requirements
(every finding blocks: PyPI gives no severity), npm audit (high and critical block), trivy fs, config and image (high
and critical block when a fix exists). A scanner that cannot run is a problem, never a pass. `accepted-risks.json`
accepts a finding for at most 90 days, with why and by whom. A project's own `.trivyignore` is read by trivy as usual.
A project's step runs it as `audit run` (a helper of `lib/steps.sh`); the template has it as a full-run step.

trivy (and gitleaks, below) are pinned in `lib/tools.py`: one version, fetched once from its release for this system
(Linux or macOS, x86_64 or arm64), checked against the SHA-256 written there and kept in the crissp cache
(`CRISSP_CACHE`, else `XDG_CACHE_HOME/crissp`, else `~/.cache/crissp`). A download that differs is refused. The version
on a machine's `PATH` is never used. `python3 crissp/testsuite/lib/tools.py path trivy` says where it is.

## Secrets (lib/audit.py secrets)

`audit secrets` runs the pinned gitleaks over the whole git history (over the files when there is no git) and writes
`results/secrets.json`. A finding says where (file, line, commit) and which rule, never the value: gitleaks redacts it
and crissp never reads it. Every finding blocks. The project's own gitleaks configuration counts, as gitleaks reads
it: `.gitleaks.toml` (rules and allowlists), `.gitleaksignore` (fingerprints) and `gitleaks:allow` on a line. A finding
that is no secret is best allowed in `.gitleaks.toml` by its file and value (`[[allowlists]]` with `condition = "AND"`,
`paths` and `regexes`, and a description saying why). A fingerprint names a commit, and a shallow clone (CI, a cloud
container) sees the line in its top commit instead, so there it no longer matches. A real leak is rotated first,
then removed from the history.

## SAST (lib/audit.py sast, sast/)

`audit sast` runs Semgrep (pinned in `lib/audit.py`, through uv) offline: metrics off, no registry, only crissp's own
rules (`sast/python.yaml`, `sast/javascript.yaml`: Python, JavaScript, TypeScript and JSX) plus the rules folders the
project names in `audit.sast_rules`, on the code it names in `audit.sast` (the template: `app`). An ERROR blocks
(eval or exec of a value, a shell built from a value, `yaml.load`, TLS checks off, a debug server); a WARNING is
listed for review (pickle, SQL built from strings, HTML put into the page from a value, `dangerouslySetInnerHTML`,
`mktemp`). A finding names the file, the line, the rule and why, never the code. The project's `.semgrepignore`
counts; without one, Semgrep's defaults apply (they skip tests). Every rule has tests in `sast/tests/` (a line under
`ruleid:` must match, one under `ok:` must not): `audit rules` runs them, and this repository's `sast` step does so
before it scans `src`, `crissp` and `site`.

The backend's lint (`ruff_check`, a helper of `lib/steps.sh`) adds ruff's Bandit rules (`S`) on top of the part's own
ruff configuration; in tests an `assert`, a made-up password and `random` are allowed. It also adds crissp's limits
for readable code (`lib/ruff_limits.py`, E11-F1-02): complexity (`C90`), pylint's refactoring rules (`PLR0`, `PLR1`,
`PLR5`: branches, statements, arguments, returns), `RET`, `PIE` and commented-out code (`ERA`), with four preview rules
(nesting, public methods, locals, positional arguments) and no other. The thresholds are `lib/limits.py`'s hard limits
(complexity 10, branches 12, statements 50, arguments 4, positional 4, returns 6, nesting 3, public methods 20, locals
15), passed as `--config` overrides: the part's `pyproject.toml` or `ruff.toml` may set one lower, never higher, and
suites.json `complexity.limits` may make one stricter. The findings are held per function (`lib/ruff_hold.py`): the
folder's entry in `crissp/testsuite/lint-baseline.json` ("functions", written by `crissp init`, `crissp repair --yes`
or `crissp lint --baseline` when the folder is there) keeps the knots it had, a new function over a limit or one more
finding is red, a full green run with fewer shrinks it, and a one-line fix in a file with old knots is not blocked.
crissp's own `python-lint` step holds crissp's code the same way (the entry ".").

## Code quality (lib/quality.py)

The `quality` step measures what Sonar measures, and holds it by a ratchet the way the coverage gate holds coverage:

- **Complexity**: the cyclomatic complexity of every function, by lizard (pinned in `lib/quality.py`, run through uv;
  Python, JavaScript, TypeScript, Go, Java, C#, C/C++, Ruby, PHP, Rust, Swift, Scala, Lua and more). A function
  above `audit.quality.complexity` (default 15) is complex.
- **Duplication**: the same `audit.quality.duplicate_lines` lines (default 10) or more in two places, in one file or
  two, whatever their indent. Blank lines, comments and lines of only brackets do not count.

`audit.quality.paths` names the code (the template: `app`); tests, `node_modules`, builds and vendored code are left
out, and `exclude` adds globs. Only tracked files count in a git repository.

The baseline is `crissp/testsuite/quality-baseline.json`, written by the step: the complex functions with their
complexity, and the number of duplicated lines. A complex function that is new, a complex function that got more
complex, or more duplicated lines, fail the step; old code does not. A green run lowers the baseline where the code
got better, so it only goes down. For an honest reason, `python3 crissp/testsuite/lib/quality.py --accept "why"` takes
the numbers as they are, with why. The baseline, `clean-paths.json` and each folder of `lint-baseline.json` record the
limits they were taken at (E12-F1-06, `lib/baseline_limits.py`; none recorded: the limits before E12-F1-04). When
crissp's limits are stricter than the record, `crissp repair --yes` (the lint baselines) and the first complete run
take in what is over them, once and as it is: the limit rules' findings, the functions and files that were within the
recorded limits; the clean parts narrow to what is still clean. On any other change a baseline only shrinks, and a
recorded limit that went up is a loosened gate (`lib/baseline_moves.py`). The dashboard's Code quality tile says whether it holds, how many functions are
complex and how much is duplicated. crissp's own Python also gets pylint's duplicate-code check in its lint (six lines,
blocking); this step measures every language and holds the totals. It also writes what the Complexity page shows
(`lib/quality_map.py`: the distribution, every function over a limit with all its scores, every file's size and worst
score) and adds the run to the page's trend (`results/quality-history.jsonl`).

## Refactor tools (lib/refactor_tools.py, lib/refactor_node.py, frontend-lint/refactor/)

What an agent calls while it splits a knot (E11-F10), each a tool of the crissp MCP server and one module of its own:
`lib/refactor_<name>.py` holds its schema (`TOOLS`) and `answer(root, tool, args)`, and `lib/refactor_tools.py` loads
the ones that are there, so a new tool changes no other file. A tool's TypeScript side is a script in
`frontend-lint/refactor/`, run by `lib/refactor_node.py` with the frontend-lint kit's pinned TypeScript (installed into
crissp's cache, as the frontend lint is): a JSON request on stdin, a JSON answer on stdout, `{"error": why}` for a wrong
question. `frontend-lint/refactor/ts.mjs` holds what the scripts share: the compiler, a file's functions, components
and hooks, one found by name. Nothing speaks on stdout but the answer: it is the MCP channel. The scripts' tests
(`frontend-lint/refactor/tests/*.test.mjs`) run in the lint step with `node --test` and the real compiler
(`lint/refactor_tests.py`), without git's environment: the commit hook's GIT_DIR and GIT_INDEX_FILE never reach
a test that runs git in a folder of its own (F-217). They are not in the package.

## DAST (lib/audit.py dast)

`audit dast` (full run only) runs OWASP ZAP (the image pinned by digest in `lib/audit.py`) against the app.
`audit.dast`:

- `targets`: the app's local URLs (the template: `http://127.0.0.1:8080`, the URL the UX suite uses);
- `compose`: the compose file of a **throwaway stack**: the scan starts its own (`docker compose -p crissp-dast up -d
  --build --wait`, built fresh) and removes it afterwards with its volumes (`down -v --remove-orphans`), so nothing the
  scan does stays. Something that already answers at a target is a problem: stop it first. Without `compose` the scan
  looks at the app that runs, the baseline only;
- `signin` (on the throwaway stack): first-run setup, `{"setup": {"path": "/api/setup", "body": {"email":
  "dast@example.org", "password": "{password}"}}}`, optionally a `login` of the same shape, and where the token is in
  the answer (`token`, default `access_token`, dotted for nested; `header`, default `Authorization`; `scheme`, default
  `Bearer`). `{password}` is a fresh random password per run, never stored or said; ZAP gets the token from a private
  mode-600 env file, never on a command line;
- `api` (on the throwaway stack): `{"definition": "http://127.0.0.1:8080/openapi.json", "format": "openapi"}`, the API
  scan (`zap-api-scan.py`, an active scan: it attacks, which is why it only runs on the throwaway stack; `format`
  openapi, soap or graphql);
- `rules`: the project's ZAP rules file (`<id>\tIGNORE|WARN|FAIL\t(why)`, as ZAP's `-c` reads it; the template:
  `zap/rules.tsv`, absent until the project writes one).

First a **canary**: a page without any security header, served on this machine. ZAP must find something on it, else
the scan proves nothing and says so. Then the baseline (`zap-baseline.py`, passive: it requests the pages and reads the
answers) of every target, and the API scan. A high or a medium risk blocks, and so does every rule the rules file makes
FAIL; low and informational are listed. A finding is accepted for a while in `accepted-risks.json` by its rule's id and
the site (`package`: the target's origin, as the report shows it). It needs Docker; an app that does not answer is a
problem, never a pass. On Linux ZAP shares the host's network; on macOS it reaches the app through
`host.docker.internal`.

## Licences and the SBOM (lib/audit.py licenses)

`audit licenses` (full run only) reads every package of the places the audit names: `npm` folders' `package-lock.json`
(name, version and licence as the lock file records them, dev-only packages marked) and `pip` requirements files,
resolved with every transitive package (`uv pip compile`, as the CVE audit does), their licences from PyPI (the SPDX
expression, else the licence field, else the classifiers; cached in the crissp cache, as a release never changes).

- Forbidden (AGPL, SSPL, BUSL, non-commercial) and copyleft (GPL) licences block: a product may not ship them unseen.
- Weak copyleft (LGPL, MPL, EPL) and a package without a licence are listed for review.
- A dev-only package never ships: it is listed, whatever its licence.
- `audit.licenses.allow` (`{package: why}`) allows a package for good, `block` adds SPDX ids that block, `product`
  names the SBOM.

It writes `results/licenses.json` and `results/sbom.cdx.json`, a CycloneDX 1.6 SBOM of every component (version,
purl, licence; dev-only ones scope `excluded`), to attach to a release.

## The dashboard (dashboard/, lib/collect.py, lib/serve.py)

`crissp/test.sh --dashboard` builds the data (`results/data.js`, generated, not in git) and serves the page with the UX
suite on 127.0.0.1 only: `/dashboard/` the Tests, `/ux/` the UX suite, `/look/` the shared look (crissp/look: the
tokens, the Figtree font, the theme, the water), `/results/` the run output. Nothing else of the repository. The page
asks for a stamp every few seconds and reloads when the backlog, `changes.json` or a run's results changed; a change
made while the data was being rebuilt is picked up by the next ask, and a rebuild that failed is said next to the stamp
("not current", with the reason) instead of "live". It never runs a test. Dark by default, light when chosen
(remembered per viewer).

**The board's decisions and findings**: above the lanes, the open decisions (`DECISIONS.md`, not yet taken) and the
findings (`FINDINGS.md`, newest first, with how many are not fixed yet), read with the crissp tool's own parser.

**/stages** (`dashboard/stages.html`, its data `/dashboard/stages.json` from `lib/stages.py`, F-130): where the work is
in the six stages of the agentic SDLC (Discover, Plan, Build, Verify, Review, Release), read from the backlog (with the
crissp tool's own parser), the release certificate, git, VERSION and CHANGELOG.md, and the UX suite's state. Per stage
what is in it and whose move it is (to set up, work to do, waits for you, clear), and Ask Claude, Ask Vibe and Copy the
sentence: they copy `claude "crissp: help me with Plan"`, `vibe "…"` or the sentence for an open session, and the
crissp tool `stage` gives that session the stage's instructions. Discover can start the UX team's rounds there (as the
UX page does); nothing on the page starts a check, tags, pushes or publishes. The page asks every five seconds.

**/secure** (`dashboard/secure.html`, its routes `POST /secure/begin` and `/secure/register` from `lib/secure.py`,
E12-F2-07): `crissp secure` opens it at `http://localhost:<port>` (WebAuthn's rp id: a passkey takes no IP address) to
register the product owner's passkey for the project, with user verification required. `lib/passkey.py` verifies what
the browser hands back in the standard library (the CBOR subset of `lib/cbor.py`, ECDSA P-256 of `lib/p256.py`,
Ed25519 of `lib/signed.py`): the clientDataJSON's type, origin and challenge, the authenticatorData's rp id hash,
user-present and user-verified flags and counter, and the signature. The public key, the credential id and the person
go into `crissp/testsuite/approvers.json` as an owner (`lib/owners.py`). Only the page's own origin is answered, and a
challenge holds once and for five minutes. When approvers.json as committed has an owner, a new passkey needs that
owner's touch first. approvers.json is a gate either way: it holds once approved (the first owner at a terminal) and
committed. Nothing secret is kept.

**/activity** (`dashboard/activity.html`, its data `/dashboard/activity.json` from `lib/activity.py`): what this
repository's Claude Code sessions do now, read from their transcripts (the ones written in the last half hour): per
session its title, the last prompt, the orchestrator's latest step and since when (busy while it wrote in the last two
minutes), and every agent it started, running first, each with its own latest step. Only what Claude sent to its tools,
masked like the session pages. The page asks every two seconds while it is open.

**The board's movement** (`lib/movement.py`): every PBI's moves, replayed from the commits that changed the epic files
(with the crissp tool's own parser) plus what the working tree holds beyond the last commit. The board shows "Moved
recently" and, per card, how long it has stood in its column.

**One top bar**: the sections (Stages · Tests · Backlog · Complexity · Architecture · UX · Workers · Activity · Sessions) are one list in `crissp/look/look.js`;
every page has an empty `<nav class="sections" data-current="…">` that it fills.

**/complexity** (`dashboard/complexity.html` and its `cx-*.js`, its data `/dashboard/complexity.json` from
`lib/complexity_page.py`, E11-F5-01): the functions too complex to keep, like SonarQube, with the scores the quality
step wrote (`results/quality.json`, never measured here). The quality gate (new code within the limits, legacy not
grown, everything measured); ratings A–E per part (backend and frontend as `suites.json` `architecture` names them, and
every folder) by the share of the code in functions over the limits (A ≤ 5%, B ≤ 10%, C ≤ 20%, D ≤ 50%, E above;
`lib/complexity_parts.py`); every candidate (a function over one of the limits: complexity, cognitive complexity,
length, nesting, parameters) with its scores, its tests from the architecture map (`lib/arch_cache.py`) and the PBI
that already takes it (an open epic that names it as `file::function`, `lib/backlog_refs.py`), or "Plan a rewrite",
which shows `crissp: plan a rewrite of <file>::<function>` to copy; filters per part (a side or a folder) and language;
the distribution in Sonar's bands (≤10, 11–15, 16–29, 30–49, 50–99, 100+) and its trend, one column per run of the
quality step (`results/quality-history.jsonl`, `lib/quality_trend.py`); a treemap of the files sized by code lines and
coloured by their worst score; and the clean paths (`clean-paths.json`). The page asks every five seconds.
A part's link from the Architecture page opens it filtered to that part (`#part=<part>`).

**/architecture** (`dashboard/architecture.html` and its `arch-*.js`, its data `/dashboard/architecture.json` from
`lib/architecture_page.py`, E11-F7-04): the architecture map (`lib/architecture.py`) drawn as SVG, with nothing loaded
from elsewhere. The layers go left to right (screens → components → API client → endpoints → services → domain → data,
then the rest) where they fit, top to bottom on a phone; zoom from the parts to their modules to a module's functions.
A click (or Enter) on a node shows its callers, callees, endpoints, tests and complexity (the worst scores from
`results/quality.json`, with a link to /complexity for that part). Below: a flow per screen down through the API
client, the endpoint and the backend, and the map's findings (cycles, unmatched calls, untested and risky code). The
map is rebuilt and cached per commit (`lib/arch_cache.py`: `results/architecture.json` is rebuilt when its `commit` is
not HEAD). The page asks every ten seconds.

**/workers** (`dashboard/workers.html`, its data `/dashboard/workers.json` from `lib/workers.py`): this machine's CPUs,
memory and what is available, how many workers a parallel step gets here and why, and per step that runs or ran (from
`results/timing/`, written by `lib/pytest_plugin/crissp_timing.py`) its workers, how far it is and about how long is
left, its outcomes, and one lane per worker: what it runs now and since when (quiet after a minute), what it finished,
how much of the step it was busy, what failed. It asks every two seconds while it is open.

Tabs: Overview, Backlog (epic → feature → PBI, read by the crissp tool; a PBI an approved UX design became links back
to it), Changes (`changes.json`: what was wrong, the fix, the code, the proof), Tests, Coverage (with the gate), Runs &
logs, Known gaps; and Capabilities, Journeys, Threat model and E2E once the product has them (`results/capabilities.json`,
`results/journeys/`, `threats.json`, an `e2e` step).

`lib/measure.py` and `lib/sessionview.py` turn Claude Code's transcripts into the Sessions pages (`results/sessions/`,
not in git: they hold the prompts).

## Files

| Path | What | Whose |
|---|---|---|
| `suites.json` | the product's parts | the product |
| `changes.json` | every fix with its proof; the known gaps | the product |
| `accepted-risks.json`, `threats.json` | accepted CVEs; the threat model (optional) | the product |
| `coverage-baseline.json` | the gate's baseline (written by the gate) | the product |
| `results/` | everything a run writes | local, not in git |
| `lib/`, `dashboard/`, `run.sh`, `setup.sh`, `requirements.txt`, `tests/` | the engine and its tests | the framework |
