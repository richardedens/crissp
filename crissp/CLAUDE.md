# C.R.I.S.S.P. — how we work in this repository

Read this first in every session (the root CLAUDE.md loads it). It is the agreement between the product owner and
Claude on how C.R.I.S.S.P. itself is built, tested, released and run. Keep it current: when a way of working changes,
change it here (in the same commit). The backlog (`crissp/backlog/`) holds *what* to build; this file holds *how*. It is
the framework ([CRISSP.md](CRISSP.md): Consistent, Repeatable, Innovative, Secure, Scalable, Programming) applied to
itself. Where the work stands and the backlog: ask the crissp tools (`brief`, `backlog`; registered in `.mcp.json`)
instead of reading the backlog files; write findings, decisions, epics, features and PBIs with `finding`, `decision`,
`epic`, `feature` and `item` instead of editing them (never `done`); every new PBI names the rules of the
engineering standard (`crissp/standards`, D-08) that apply in its `standards` (IDs, families such as `API-SEC-*`,
chapters such as `07`; `—` for none), and `standards` with `item` loads exactly those, never the whole standard;
`complexity` proposes the rewrite of the functions over the limits as backlog work (written with `write: true` only
after the product owner's yes). The backlog has three levels: epic (E2) → feature (E2-F1) → PBI (E2-F1-01).

## The product

- **C.R.I.S.S.P.** is open source (Apache-2.0, see LICENSE and NOTICE) and ships as the Python package `crissp` on
  PyPI. People run `uvx crissp@latest init` to bring a project in, then `crissp check`, `check-all`, `deploy`, `dashboard`,
  `ux`, `repair` and `mcp`. A product's default place is `app/backend/`, `app/frontend/` and `docker-compose.yml`
  (D-02). Texts, code, commits, docs, backlog and release notes are English.
- This repository is both the source of the package and a C.R.I.S.S.P. project of its own:
  - `src/crissp/` — the `crissp` command (`cli.py`). Installed, the engine is package data under `crissp/engine/`.
  - `crissp/` — the engine, exactly as it ships: the guards (`check.sh`, `check-all.sh`, `deploy.sh`, `test.sh`,
    `ux.sh`), the crissp MCP tool (`tool/server.py`), the testsuite (`testsuite/lib`, `dashboard/`, and
    `frontend-lint/`: the pinned tools a product's frontend is linted with), the uxsuite, the shared look (`look/`,
    dark by default), the deploy template (`deploy/`: a Helm chart and Terraform) and the project template
    (`template/`).
  - This project's own data, never in the wheel: this agreement, `crissp/backlog/`, `crissp/testsuite/suites.json`
    (its parts), `changes.json`, `accepted-risks.json`, `coverage-baseline.json`, and the results (git-ignored).
- **The engine finds the project through `CRISSP_ROOT`** (the `crissp` command sets it), else the current directory;
  never from its own file location. Engine files (the look, the dashboard, the template) are found next to the code.
- The engine uses the **Python standard library only** at runtime (Python 3.12 or newer). Test tools are pinned in
  `crissp/testsuite/requirements.txt` (and `crissp/deploy/requirements.txt` for the chart's tests); a product's
  frontend lint tools in `crissp/testsuite/frontend-lint/` (npm, with their lockfile).
- Runtime dependencies are local: the dashboard and the uxsuite load nothing from a CDN; the font is bundled (OFL-1.1).

## Testing — the product owner drives, never on a schedule

| Command | What it does |
|---|---|
| `crissp/check.sh --plan` | Shows what changed since the last green state, what it would run and how long |
| `crissp/check.sh` | Runs only what the changes can affect (`crissp/testsuite/lib/impact.py`, from `suites.json`), then moves the release certificate to this commit |
| `crissp/check-all.sh` | The full run: every step below, plus the CVE audit of the pinned tools |
| `crissp/test.sh --dashboard` | One local server (127.0.0.1:8766, `CRISSP_DASHBOARD_PORT`; this project's dashboard is reused, another project's is left alone and the next free port taken): `/stages` (where the work is in the six stages, with Ask Claude and Ask Vibe), the Tests dashboard, the backlog board (with how it moved), `/complexity` (the functions too complex to keep, like SonarQube: the gate, ratings per part, the candidates with their tests and PBI, the trend), `/architecture` (the layers, parts to modules to functions, the flows and the findings, drawn per commit), the UX suite, `/workers` (the run spread over this machine, live; never runs a test) and `/activity` (what Claude's sessions and their agents do now), one top bar on every page |

This project's steps (`crissp/testsuite/suites.json`):

- `tools`: the testsuite's, uxsuite's and crissp tool's own tests, held at **100% lines and branches**, spread over
  the workers this machine has (`parallel`: on a 16-CPU Mac 15 workers, about 11 s instead of 37 s).
  Its pinned tools are also set up in `crissp/testsuite/.venv` (`setup.venvs` in `suites.json`, from
  `requirements-dev.txt`, git-ignored): that is the runner red first judges crissp's own new tests on (E11-F11-02).
- `gate`: the coverage gate (coverage only goes up).
- `python-lint`: `crissp/testsuite/lint/python_lint.py`, over this repository's Python (`src/`, `crissp/`, `site/`): the
  pinned ruff with the rules in `pyproject.toml` (`[tool.ruff]`) and its layout (`ruff format --check`; git blame skips
  the one layout commit, `.git-blame-ignore-revs`), crissp's limits for readable code as ruff's rules (`lib/ruff_limits.py`,
  as for every product; the knots crissp's code had are held per function in `crissp/testsuite/lint-baseline.json`,
  `lib/ruff_hold.py`: a new one is red, the baseline only shrinks), an import scan that holds the engine to the standard
  library, and pylint's duplicate-code check (pinned in `crissp/testsuite/lint/requirements.txt`, `[tool.pylint]`).
- `deploy`: `crissp/deploy/check.sh`, with helm lint and template, `terraform fmt` and `validate` when Terraform is
  installed (otherwise a visible "skipped"), and the chart's structure tests.
- `lint`: `crissp/testsuite/lint/lint.sh`, shellcheck on every tracked bash script, ESLint on every tracked
  JavaScript file (the look, the dashboard, the uxsuite's page) and stylelint (its recommended rules) on every tracked
  CSS file, both with crissp's limits (`lib/limits.py`) and held by the lint ratchet (`lint/own_lint.py`,
  `crissp/testsuite/lint-baseline.json`: what was there is held, a new or changed file is clean), and code planted one
  over each limit (`lint/planted.py`) proves this configuration and the frontend-lint kit's. Dev-only tools, pinned
  in `crissp/testsuite/lint/` (`requirements.txt` for shellcheck-py, `package.json` and its lock for ESLint,
  eslint-plugin-sonarjs and stylelint) and never in the wheel; it needs uv and Node.js (20 or newer), and says FAILED,
  never a silent pass, without them.
- `package`: builds the wheel, installs it into a throwaway venv, runs `crissp init` in an empty git repository, and
  then that project's full run.
- `secrets`: gitleaks (pinned) over the whole git history; it says where a secret is, never its value. A finding that
  is no secret is allowed in `.gitleaks.toml` by its file and value, with why; never by a commit fingerprint (a shallow
  clone misses it).
- `sast`: Semgrep (pinned) with crissp's own rules on `src`, `crissp` and `site`, after the rules' own tests
  (`crissp/testsuite/sast/tests`). An ERROR blocks, a WARNING is listed for review.
- `quality`: complexity (the pinned lizard) and duplication of `src`, `crissp` and `site`, held by a ratchet
  (`crissp/testsuite/quality-baseline.json`, written by the step; `lib/quality.py --accept "why"` for an honest reason),
  and red past a deadline of `suites.json` `complexity.steps` while a function is still above its ceiling (E11-F6-02).
- `licenses`: the licences of the pinned tools and a CycloneDX SBOM of them (full run only).
- `audit`: pip-audit and npm audit of the pinned tools, the lint tools too, and trivy config of the deploy chart and
  Terraform (full run only; trivy is pinned and checksum-checked, `crissp/testsuite/lib/tools.py`).

What `crissp/check.sh` runs per change:

- notes and backlog → nothing;
- `CHANGELOG.md`/`VERSION` → a file check;
- every part below → also secrets, and its code (everything that runs tools or package) → sast and quality;
- `crissp/testsuite/`, `uxsuite/`, `tool/`, `look/`, `template/`, the website (`site/`) → tools (and python-lint, except
  `look/` and `template/`); the JavaScript and bash among them (the dashboard, `look/`, `uxsuite/web/`, `uxsuite/measure.js`, `ux.sh`,
  `site/`, `testsuite/frontend-lint/`) → lint instead of python-lint;
- `crissp/testsuite/lint/` → lint;
- `crissp/deploy*` → deploy (and python-lint for `crissp/deploy/`; `deploy.sh` and `deploy/check.sh` → lint instead);
- `src/`, `pyproject.toml` → package and python-lint;
- `.githooks/` and `crissp/template/githooks/` → tools and lint;
- shared ground (the check scripts, the gate, the certificate, `.mcp.json`, anything unmapped) → it stops and asks
  for `crissp/check-all.sh`.

- Directly: `crissp/testsuite/run.sh --quick tools gate python-lint deploy lint package secrets sast quality`. CI
  (`.github/workflows/ci.yml`) runs the same.
- **The lint runs before every commit**: `.githooks/pre-commit` (the template's, the same file) runs the lint steps
  (`python-lint` and `lint`) with the engine in this checkout. Turn it on once per clone:
  `python3 crissp/testsuite/lib/repair.py --yes` (here it only sets `core.hooksPath .githooks`). Never `--no-verify`
  to get past a red lint; fix it.
- **Commit first**: the scripts test what is committed. **One run at a time** (a lock in `crissp/testsuite/results/`).
  Claude may run `crissp/check.sh` for its own work; the full run is the product owner's to start unless they ask.
- Tests never read a developer's `.env`, never touch a real cluster, registry or PyPI, and never start a real Claude
  round (they use stand-ins). They never start the real dashboard either: a test that needs the engine's scripts gives
  the tool an empty engine.

## Releasing — nothing goes live untested

- The version is in `VERSION` (semver); the package's version is read from it.
- **One version** (F-170): a project runs the `crissp==<version>` its `.mcp.json` pins, and upgrades with
  `uvx crissp@latest repair --yes`. No tracked file names another crissp version than `VERSION` outside the history
  (`test_pin.py` holds it, and the package test holds a fresh project to it): a bump changes only `VERSION` and the
  release notes.
- **Release notes are Claude's job, always, without asking**: every change a user of crissp would notice goes into
  the top entry of `CHANGELOG.md` (newest first), for the version in `VERSION`.
- A release is a tag the product owner pushes, `v<VERSION>`. Then `.github/workflows/publish.yml`:
  1. builds the package and checks the tag against `VERSION`;
  2. installs the wheel and runs `crissp init`;
  3. waits for approval in the `pypi` environment;
  4. publishes to PyPI by trusted publishing (no token anywhere).

  "Run workflow" publishes `<VERSION>.dev<n>` to TestPyPI instead.
- PyPI never accepts the same version twice: try on TestPyPI first. Claude never tags, pushes or publishes.
- Git: the product owner pushes. Never commit generated or large files (builds, `dist/`, results, caches).

## Security

- **Never in git, never in the package**: `.env*` (except the examples), keys, kubeconfigs, Terraform state and real
  `*.tfvars`, dumps and backups, results. `.gitignore` says so. The wheel is built from an explicit list
  (`pyproject.toml`), and the package test proves what is and is not in it.
- No private names: `crissp/testsuite/tests/test_private_names.py` and `test_generic_names.py` keep the names of
  private projects, people and clusters out of every file. The names are held as hashes, so the guards don't name them.
- The deploy template:
  - every container runs non-root, with a read-only root file system and NetworkPolicies;
  - secrets come only from untracked files, are written into private mode-600 files, and those are removed afterwards;
  - `--cluster-plan` changes nothing.
- The release gate has no bypass, and Claude never builds one.
- **An agent never grades its own work** (CRISSP.md, *The guards*): a rule is a check, not prose alone. In a project
  crissp brought in, the commit guard and `crissp check` refuse a loosened gate until `crissp approve` (the product
  owner's Approve in Claude Code's or Vibe's own question, or at a terminal), crissp's own files changed by hand,
  another Python and an image off the policy; `crissp guard` refuses an agent's own edit of what crissp owns
  (`lib/guards.py`, `lib/gatekeep.py`) and its writes into the session logs that hold the product owner's answers
  (`lib/asked.py`). This checkout is held by its own review instead (it is the engine).
- Secrets never go through chat, logs or the Claude panel: print that a secret is present, never its value.

## Readable code — right the first time

The product owner wants code written right the first time, with as little rewriting as possible, never the fastest
path to green. Growing a function or a component one branch at a time builds complexity that no one can maintain,
the agent that wrote it included. E11 makes the tools hold this; until they do, this agreement holds it:

- **Design before code**: before the first line of a PBI, name its shape: the components and what each owns, the
  functions with their inputs and outputs, the layer each sits in (route → service → domain → repository; component →
  hook → store → API client), and the tests for each. If describing one function needs "and" twice, it is two.
- **No rushing** (AI-SDLC-016, -017, -018): the design is written into the PBI before the code, and changed first
  when the shape changes. A failing limit or lint is a design question, never a puzzle: no state moved to module level,
  no catch-all argument bag, no split by line count, no statement moved where it does not belong. A deadline never
  shortens the design, the tests or the checks: say what will not be done instead. The report says, per new test,
  whether it was seen red first.
- **The limits** (`crissp/standards/thresholds.toml`, read by `crissp/testsuite/lib/limits.py`; D-08: the stricter of
  the standard's and crissp's): complexity at most 10, cognitive complexity at most 10, at most 50 lines (aim for 40),
  nesting at most 3, at most 4 parameters (more: one typed object), a file at most 400 code lines, a React component
  one job and at most 150 lines.
- **How**: guard clauses instead of nesting; a table instead of an if/else chain; one component or handler per kind;
  pure logic apart from I/O, so it tests without stand-ins; names from the domain; no clever compression.
- **Touched means simpler**: a function over the limit that a change touches leaves simpler. Pin its behaviour with a
  test first, split it by responsibility (never `part1`/`part2`), and put the score in the commit message
  (`project.py::parse 33 → under 10`).
- **Never silenced**: no disable comment, noqa, per-file ignore or raised limit.

## Fixing — every fix proves itself

- **Test first, always**: every PBI and every fix starts with a test that **fails without the change** (write it, see
  it red, then build until green). New and changed Python code is fully covered; the gate only goes up
  (`crissp/testsuite/lib/gate.py --accept "reason"` only for honest reasons, stated in the commit).
- One commit per finding or PBI: `F-xx: <what>` or `E2-F1-01: <what>`, with what was wrong or missing, how it was
  done, the proof. Fixes are recorded in `crissp/testsuite/changes.json` (problem, fix, sources, tests).
- **The roles are apart** (D-15, D-13; TEST-ROLE-001..003, AI-SDLC-002). Per item:
  1. The product owner approves the criteria (a changed criterion through `amend`, applied only with their yes).
  2. A test agent, in its own worktree, writes the tests from the criteria and shows each one red. It never writes the
     code.
  3. A build agent, in another worktree, writes the code until the tests are green. It never edits the tests: a test
     it thinks is wrong goes back to the test agent.
  4. A reviewer agent checks both against the criteria and the named rules, and refuses what is wrong. The builder
     answers every refusal.
  5. The main session (Claude) only coordinates: it briefs the agents, merges, runs `crissp/check.sh`, and updates the
     backlog and the release notes. It does not build on `main`.
  6. The product owner approves the result.

  Agents never edit `crissp/backlog/`. Parallel work is grouped by part (testsuite, uxsuite, deploy, package).

## Documentation

- `README.md` (also the PyPI page) says how to install and use crissp.
- `crissp/CRISSP.md` is the framework, and this file says how we work.
- `crissp/testsuite/README.md`, `crissp/uxsuite/README.md` and `crissp/deploy/README.md` describe their parts.
- The template follows the framework: a change to the framework changes CRISSP.md and the template in one commit.
- Docs never contain real customer data, real names of private projects or real infrastructure.

## The backlog

- `crissp/backlog/`: README (item format, definition of done), PLAN, DECISIONS (D-xx), one file per epic
  (`E<n>-<slug>.md`), and FINDINGS (observations F-xx, collected while working).
- Status: `todo` · `doing` · `review` (built, waiting for the product owner) · `done`. Only the product owner accepts;
  accepted work moves to `crissp/backlog/done/`.
- New observations go to FINDINGS.md right away (`F-next | where seen | what | goes to`).

## The six stages

The work moves through six stages, the agentic SDLC (CRISSP.md, *The six stages*): **Discover** (the UX team walks the
product and finds what its users need) → **Plan** (findings and approved needs become PBIs, choices become decisions)
→ **Build** (the next PBI, test-first) → **Verify** (`crissp/check.sh`) → **Review** (what waits for the product
owner) → **Release** (the release notes; the product owner tags). The crissp tool `stage` says where the work is,
read from the backlog, the release certificate, git and the UX suite; the Stages page of the dashboard (`crissp
dashboard`, `/stages`) shows the same, with Ask Claude and Ask Vibe per stage.

- **At the start of a session, and on every `<!-- CRISSP … -->` prompt** (bringing the project in, filling a block):
  call `stage`, open with the stage the work is in and why, in a sentence or two, and offer the help for that stage;
  for example, when Discover is not set up yet, offer to set up the UX suite with the product owner.
- **"crissp: help me with <stage>"** (what Ask Claude and Ask Vibe start): call `stage` with that stage and do what it
  says.
- Mistral Vibe works the same: its crissp tools (`.vibe/config.toml`) include `stage`.
- Helping with a stage never pushes, tags, publishes or deploys, and never moves work to done.

## Sessions that stay small

Every step Claude takes resends the whole conversation so far, so a long session costs more with every step; the fixed
context (this agreement, the tools) is small. Keeping sessions short saves the most:

- **A fresh session per item**: `/clear` when one item is done and the next starts; `brief`, `backlog` and git bring
  back what is needed. `/compact` in the middle of a long item, steered (`/compact keep E6-F1-02 and the failing test`).
- **Heavy output stays out of the conversation**: a browser check and its screenshots run in a subagent that reports
  what is wrong; the checks start with `run` and are read with `status`, only the failures; searching the code is an
  Explore agent's job, so the files it reads stay in its context.
- **Narrow questions**: name the file or the function, one screen or flow at a time. Every file read stays in the
  history for the rest of the session.
- **Agents on separate parts**, each briefed narrowly, so they do not each rediscover the same files.
- **The lighter model and effort for routine work** (release notes, small fixes), the strongest for design and hard bugs.
- The Activity page (`crissp dashboard`, `/activity`) shows each session's history, Claude Code's and Vibe sessions too;
  past 300k tokens it says to start fresh.

The same in **Mistral Vibe** (the same habits, its own commands):

- A fresh session per item: `/clear` in the terminal, or a new session in the desktop app; `/compact <what to keep>`
  in the middle of a long item. Vibe compacts by itself at `auto_compact_threshold` (400k tokens unless set lower in
  `~/.vibe/config.toml`): start fresh before that, a summary loses what a new session asks for again.
- Heavy output in a subagent: the `task` tool starts one that reports text (the `explore` agent for searching the
  code, another for a browser check and its screenshots), so its files and images stay out of the main session.
- The crissp tools come from `.vibe/config.toml` (crissp repair writes it for this machine): `brief` and `backlog`
  instead of reading the backlog files; restart Vibe after a change to it.

## Working with the product owner

- Act when the intent is clear; ask only for real choices that are expensive to undo, with a recommendation.
- Be honest about what is and is not done; never report something as green that was not run.
- Anything that leaves the machine or cannot be undone (push, tag, publish, deploy, delete) waits for an explicit yes
  for that action.
