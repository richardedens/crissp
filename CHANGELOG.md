# Release notes

What changed in C.R.I.S.S.P., newest first. One entry per version (the version is in `VERSION`).

## 0.3.0 — not released yet

- **The Backlog tab uses the whole width and has tabs (E3-F4-01).** The dashboard's Backlog tab now spans the
  window, so the board's five columns get the room, and it has four tabs under its counts: Board (the epics and
  their PBIs, as before), Findings (every finding, open first, with a search), Decisions (open first, then the
  decided ones) and Moves (how the backlog moved). The chosen tab is in the address (`#backlog/findings`), so a
  reload or a link opens it; the old `#board` links still open the board, with their search.
- **A new test must really have been red first, and a check never passes wrongly (E11-F11-02).** `crissp check`
  runs each new test at the commit it builds on and at the change, each in a temporary worktree, on the test folder's
  own runner: the step's Python or the folder's `setup.venvs` venv for pytest, `node_modules/.bin` for vitest and jest
  (never the engine's Python, `uv run` or `npx`). A test that passes at both sides is named "was never red"; one that
  cannot run at the change (a missing dependency, no venv, no `npm ci`) is named "could not be run", never counted as
  red first. The commit hook and `crissp check` now run one table of rules and write every refusal the same way:
  `<rule>: <where>: <what is wrong>. <what to do>.` The touch rule counts fewer parameters as simpler too, and says
  the scores as they are now. Nothing of this touches your repository's index or worktrees, and `--plan` runs no test.
  A test whose expectations changed is judged per commit: changed in a commit of its own, apart from the code it
  reaches, it passes, even when a later commit changes that code; a branch merged with a merge commit is judged by its
  own commits, so a branch that kept them apart passes and a squash of both is refused.
- **A new PBI is written for the workflow (E11-F12-02).** The crissp tool's `item` now asks for numbered criteria
  (`AC-1: … AC-2: …`) and a coder (`backend`, `frontend` or `both`), and refuses a new PBI without them, with an
  example, writing nothing. A written PBI carries `Coder` and `Stage todo`. The complexity proposal and the UX
  suite's approved proposals write PBIs the same way, and `amend` can propose another coder. PBIs written before keep
  working: they are read, moved, shown and amended as before.
- **Test files are held to 400 lines too (E11-F1-07, D-23, D-24).** A test file nobody can read is as hard to keep
  as code. The quality step now measures every test file's length (not its complexity or duplication), also under
  folders `suites.json`'s `exclude` names. Your first run after the upgrade takes in today's long test files as they
  are, so nothing turns red; from then on they only shrink, and a new test file over 400 lines, or one that grows, is
  red. The Complexity page shows long test files beside the code.
- **The agents' guard knows every way to approve (E12-F2-10).** An agent's own run of `crissp approve`'s modules is
  refused by the shape of their name (`approve_<route>`), so `approve_amendment` and a route added later are held
  too, not only the ones listed by name. Your own `crissp approve` and text that only talks about approving pass as
  before. Note: an agent's command that runs a product file named `approve_<something>` is refused too, for now
  (F-234).
- **An approved PBI changes only with your yes (E11-F11-07).** An agent that finds a PBI's criteria wrong no longer
  edits them. The crissp tool's new `amend` proposes the change and why, below the PBI; `crissp approve amendment
  [<id>]` shows you each field now and proposed and applies it only after your yes, on crissp approve's route (your
  Approve in the agent's own question, a terminal, or a trusted platform's signature). Without an id, every waiting
  amendment is in one question. The old fields stay in the PBI's History, with why and your yes. Only what you saw is
  applied: a proposal written while the question was open makes it ask again. While an amendment waits, the PBI does
  not move to review.
- **No rushing, in the standard (D-12).** Three new rules for every agent, Claude and Mistral Vibe alike:
  AI-SDLC-016 (the design is written into the backlog item before the code), AI-SDLC-017 (a failing limit or lint
  is a design signal, never reshape code just to get past it) and AI-SDLC-018 (no deadline shortens the design, the
  tests or the checks). AI-SDLC-014 now asks, per new test, whether it was seen to fail first. Why: an agent under
  time pressure reshaped working code only to satisfy the parameter rule, and called it done. The rules go into the
  framework, the template and the agent skill; the checks that enforce them follow (E11-F11).
- **Refactoring tools for agents, TypeScript and React first (E11-F10).** An agent that refactors a complex,
  barely tested frontend no longer works blind. Seven new crissp tool calls answer it in seconds while it works:
  - `covered`: which tests reach a file or function (through imports, barrels and path aliases, the uxsuite's
    journeys and screen tests, and the coverage report); none means pin it first.
  - `pin`: a characterization test for untested code, rendered or called the way its real callers do, queried by
    role, label and text, in the project's own runner (vitest or jest). It writes nothing.
  - `score`: one function's or component's numbers against crissp's limits, now and at HEAD.
  - `uses`: every caller and the props or arguments it passes, the props no caller passes, and the code's own
    imports, hooks and API calls.
  - `split`: where a component or function divides by responsibility (a hook, a sub-component, a helper, an API
    call), with each part's inputs, outputs and estimated score; or why it should stay one.
  - `move` and `extract`: a file moved, or a function, component, hook or type taken into its own file, with every
    import rewritten by TypeScript's own language service. A dry run first; `write: true` writes only when the result
    type-checks no worse than before.
  - `check_refactor`: one step proven: the tests that cover the changed files, the lint and the score against HEAD,
    and whether a split only moved the count around. It changes nothing.

  They use the TypeScript compiler crissp's frontend lint already pins, so a project installs nothing new. crissp's
  agent skill now gives the order: explain the code in plain English and let the developer choose first, then cover
  it with a test, then change it one checked step at a time. Python comes next (E11-F10-10).
- **A passkey for your project (E12-F2-07, D-10, D-11).** An agent runs as your OS user, so a file, a key on disk or a
  prompt does not prove that you said yes. A passkey does: your device signs only after your fingerprint, face or PIN.
  `crissp secure` opens the dashboard's Secure page on localhost. There you register a passkey (Touch ID, Windows
  Hello or a security key), with user verification required. Its public key, credential id and your name go into
  `crissp/testsuite/approvers.json` as an owner. approvers.json is a gate: approve it at a terminal and commit it. Once
  the project has an owner, another passkey needs that owner's touch first. crissp checks what the passkey signs in the
  standard library: the page's origin, crissp's challenge, the rp id, the user-verified flag, the counter and the
  signature (ES256 on P-256, or Ed25519). Its P-256 check passes Wycheproof's test vectors. Nothing secret is stored,
  and the page loads nothing from elsewhere. The passkey is opt-in (D-11): without an owner, nothing changes. Next, a
  registered owner's touch guards the release (E12-F9-09), and a project that wants it can have every approval
  confirmed with one touch (E12-F2-09).
- **You approve an item's tests, and only you (E12-F2-06).** `crissp approve test <item> [<criterion>]` shows the
  tests you are asked to approve, the API cases or the journey's words of `tests/api/<item>.json` and
  `tests/ui/<item>*.json` with their hash, before you say yes. Your yes counts only on crissp approve's route: your
  Approve in the agent's own question, `approve` typed at a terminal, or a platform's answer signed with a key the
  project trusts. A bad or unknown signature is refused, and the message says why. Each approval goes into
  `crissp/testsuite/approvals.json` as a kind-test entry with the item, criterion, file, hash, route and time. An
  agent's own write of that file is refused. A test approval that crissp approve could not have written makes the
  commit hook and `crissp check` red: a wrong hash, a missing field, or an unsigned unknown route.
- **Upgrading to stricter limits stays green (E12-F1-06).** 0.3.0's limits are stricter (complexity 10, 50 lines,
  4 parameters, nesting 3, files 400), and a product's old functions over them would have turned its lint and quality
  step red on code nobody touched. Now every baseline records the limits it was taken at. `uvx crissp@latest repair
  --yes` and the first full run take in what is over the stricter limits, once and as it is, and narrow
  `clean-paths.json` to the parts still clean; from then on a baseline only shrinks. A new function over the limits is
  still refused, a touched old one must still get simpler, and a recorded limit raised by hand is a loosened gate,
  refused at the commit until you approve it.
- **You close the tripwire hits you have seen (F-212).** `crissp check` read every session the project ever had, so an
  old hit came back on every check and a fresh trick drowned in old ones. `crissp tripwire --seen` closes the open
  hits with your own yes, the same as `crissp approve` (your Approve in the agent's own question, at a terminal, or
  signed by a platform the project trusts), in `crissp/testsuite/tripwire-seen.json`, a gate. `crissp check` then says
  only how many you closed, and the Activity page counts them. A hit is one session and trick: the same trick in a new
  session is open again. A list an agent writes by hand closes nothing.
- **The engineering standard (E12, D-08).** `crissp/standards` is the rulebook every product built with crissp
  follows: principles, threat model, architecture, backend, API, frontend, identity, tenancy, data, testing, quality
  gates, supply chain, operations, compliance (DORA, NIS2/Cbw, BIO2, the AI Act, the CRA, GDPR) and AI agents, each
  rule with an ID and a level. It is crissp's own file: the agents' guard refuses their edits of it, a hand edit stops
  the commit, and `crissp repair --yes` puts it back.
- **Each item names its standards, and the agent gets exactly those (E12-F1-02).** A new PBI written with the crissp
  tool `item` names the rules that apply (`standards`: rule IDs, families such as `API-SEC-*`, chapters such as `07`,
  or `—`), and the tool refuses a rule the standard does not have. The new crissp tool `standards` answers exactly
  those rules for an item. When the agent picks the item up, crissp puts its rules in front of it, within a budget,
  instead of the whole standard. The rewrite plans of `complexity` and the PBIs of approved UX designs name theirs.
- **The standard says crissp's way where D-08 chose it (E12-F1-03).** No suppression comment is allowed, not even
  with a rule and a reason (QA-SUP-001): an exception is your approval (`crissp approve`). The standard's baselines and
  exceptions are crissp's own files (`crissp/testsuite/*baseline.json`, `approvals.json`, `accepted-risks.json`,
  `lint-exceptions.json`), and the git flow stays yours: you push; signed commits, pull requests and CODEOWNERS are a
  project's own choice. The exception file template is gone. Every path and command the standard names is crissp's,
  or planned by its PBI.
- **The standard lands in every project (E12-F1-05).** The package carries `crissp/standards`; `crissp init` lays it
  down next to `CRISSP.md`, and `uvx crissp@latest repair --yes` puts a removed chapter back and brings a newer
  standard over an older one. The agents' rules in a new project say to load an item's rules with the crissp tool
  `standards`, never by reading the folder.
- **One source of limits, the stricter (E12-F1-04).** The limits for readable code now come from the engineering
  standard's `crissp/standards/thresholds.toml`, at the stricter of the standard's and crissp's: complexity and
  cognitive complexity 10, 50 lines a function, 4 parameters, nesting 3, 400 lines a file, a React component 150
  lines (8 props, 5 hooks, JSX 5 deep). ruff, ESLint, stylelint, lizard and the commit hook hold them; a new function
  at complexity 11 is refused, an existing one over them may only get simpler. A project's `suites.json` may still make
  a limit stricter, never looser. Taking in a project's existing code over the new limits on upgrade is next (E12-F1-06).
- The README and the website show readable code, enforced (E11), with the Complexity page.

## 0.2.8 — 2026-12-11

Readable code, enforced (E11): crissp's limits for readable code are now held by the tools, in every product and in
crissp itself, and the old debt is made visible and turned into work.

- **The limits are lint rules (E11-F1).** A backend's lint now has ruff's complexity rules on top of the project's own
  configuration (complexity, cognitive complexity, length, nesting, parameters, returns), with thresholds no ruff
  configuration can loosen; the frontend lint has ESLint's and stylelint's (complexity, function length, parameters,
  nesting, specificity). What a project already had is held per function in `crissp/testsuite/lint-baseline.json`:
  upgrading never blocks on old code, a new or grown knot does, and the baseline only shrinks.
- **The commit hook judges each changed function (E11-F2).** A new function must be within the limits; an old one
  over them that a change touches must get simpler, and a split that only moves the knot is refused. With
  `"on_touch": "strict"` in suites.json a touched function must be within the limits. A part with nothing over the
  limits is written into `crissp/testsuite/clean-paths.json` and stays clean.
- **Never silenced (E11-F3).** A disable comment for a complexity rule (ESLint's, lizard's, a noqa) is refused like
  any other suppression, and every complexity check proves itself each run on a planted knot: ruff, lizard and ESLint
  must catch it, or the lint is red.
- **Right the first time (E11-F4).** The framework and every agent's rules say how: design the shape before the first
  line, small layered testable units. crissp tells the agent when it picks up work and before its first edit (Claude
  Code and Mistral Vibe hooks, written by `crissp init` and `crissp repair --yes`), and at the end of every turn it
  sends a grown knot back to the agent to split before you see it.
- **The Complexity page (E11-F5).** `crissp dashboard` has `/complexity`, like SonarQube: the gate, a rating per
  part, the distribution and its trend, the functions over the limits with their tests and the backlog item that takes
  them, a treemap and the clean parts. Stage Build names the debt, its trend and the next rewrite.
- **The crissp tool `complexity` (E11-F6).** It proposes the rewrite as an epic, a feature per area and a PBI per
  function, worst felt first, each with its target shape and the tests to pin first; it writes them only when you say
  so. Deadlines (`complexity.steps` in suites.json: a ceiling by a date) make the old knots go; a deadline may come
  sooner or lower without an approval, never later or higher.
- **The Architecture page (E11-F7).** `/architecture` draws how the frontend and the backend work together, read
  from the code and the tests: the layers, the screens and the endpoints they call, the tests on each part, and what
  has none; rebuilt once per commit.
- **crissp itself meets its limits (E11-F8).** No function in crissp is over them any more (41 were), no file is over
  500 lines, and the whole engine is a clean part.
- **The agents' guard refuses what it cannot judge (F-211).** A command with `~$(…)` crashed the guard, and Claude Code
  runs a call whose hook crashed. The guard now reads it, and refuses any call it cannot judge.
- **Smaller fixes.** A Vibe session without an id no longer lists every other session as its agents on the Activity
  page (F-208); the audit says what a listed finding without a fix is about instead of "fixed in " (F-210).

## 0.2.7 — 2026-12-10

Two things a project upgrading to 0.2.6 ran into.

- **The backend's environment is made with your project's Python (F-206).** Setup made each part's `.venv` with the
  Python crissp itself runs on (3.12 under `uvx`), also in the clean checkout a full run tests, whatever
  `suites.json` said in `"python"`. Code that needs a newer Python then failed at its first import, and the backend
  tests and the coverage gate never ran on the product's Python. Setup now asks uv for the Python `suites.json`
  names (and installs it with `uv python install` when it is not there), and a `.venv` made with another Python is
  made anew. When uv cannot provide it, setup stops and says how to fix it.
- **`crissp repair --yes` replaces an older git hook (F-205).** After an upgrade the commit check refused the older
  `.githooks/pre-commit`, but repair only wrote the hook when it was missing, so it had to be copied in by hand.
  Repair now puts crissp's hook back whenever it differs. A hook of your own goes under your own `core.hooksPath` and
  calls crissp's from there.

## 0.2.6 — 2026-12-10

What two projects needed to run on one published crissp, without a fork or a workaround.

- **The tripwire no longer writes your backlog (F-195).** It filed what it saw as findings in
  `crissp/backlog/FINDINGS.md` while `check` ran, so the tree was dirty and `check` refused to go on; even
  `check --plan` wrote. Its hits are now printed (marked "new" the first time) and kept in the results, which the
  Activity page shows. `check --plan` writes nothing.
- **The guard reads a command the way bash does (F-196, F-192).** The agents' guard and the tripwire share one shell
  reader. Reading is no longer taken for writing: `git ls-tree`, `git grep`, `cat` or `grep` of a log, `crissp approve`
  with a pipe, `git add` and `git commit` of a gate file all pass. Every in-place editor is caught (`sed -i` in any
  spelling, `perl -pi`, `python -c`, `tee`, `dd of=`, `find -delete`, `bash -c`, `git apply`), and a commit message
  or a here-document is never read as a write. What it cannot read for sure is refused, as before.
- **Your own files under `crissp/` are yours (F-196).** Journeys, deploy tests, scans and other files a project keeps
  under `crissp/` no longer count as crissp's; what crissp owns is what its template ships. Writes in an agent's
  worktree (`.claude/worktrees/agent-*`), Claude's memory notes, and `docker compose down -v` of crissp's own
  throwaway stacks (`crissp-*`) are no longer refused or reported.
- **Skipping the git hook is refused at the agent (F-191).** `git commit --no-verify`, `-n` in combined flags,
  `-c core.hooksPath`, changing `core.hooksPath`, `HUSKY=0` and their like.
- **The tripwire reports only what got through (F-193).** Each tool call is paired with what came back: refused by
  the guard, asked and allowed, or got through. Only the last is a hit; the others show as "Stopped" on /activity.
- **The engine runs on crissp's own Python (F-186).** Every script, step helper and git hook starts Python through
  `CRISSP_PYTHON`, which the `crissp` command sets to its own interpreter, and crissp's `uv run` calls get
  `--python`. An older `python3` first on your PATH no longer breaks a commit.
- **A local build of the pinned crissp is no local problem (F-197).** `0.2.5+devos.1` is ordered correctly and
  counts as a build of the pinned 0.2.5: `crissp version` says so, without a "newer than the pin" warning.
- **`check-all`'s clean checkout works for a project with a backend venv (F-200).** The checkout linked the working
  tree's `.venv` in, so setup could not make it there and nothing ran, and an editable install wrote into the working
  tree. The checkout now makes its own venvs, its steps get none of the calling shell's venv, and their PATH keeps
  `/usr/local/bin`, Homebrew and Docker Desktop's folder, so `docker` is found when crissp is started from an app.
- **`crissp repair` moves every pin the agents run (F-201).** Besides `.mcp.json` and `.vibe/config.toml`, the
  crissp pin in `.claude/settings.json`, `.claude/settings.local.json` and Codex's `.codex/*.toml` and `.json` moves
  too, tracked or not, and each file is listed.
- **Pins that disagree are named (F-202).** The one-version warning, `crissp version` and the crissp tools list each
  file with the crissp it pins and end with the command to run (`uvx crissp@<version> repair --yes`). The git hook
  says when the crissp on your PATH is not the pinned one, instead of skipping it.
- **A document that names a suppression needs no approval (F-198).** A decision against `noqa` or `nosemgrep`
  written in the backlog, a README or other Markdown is a sentence, not a suppression, and documents drive no gate.
  A suppression in code or configuration still needs `crissp approve`, and a text file that configures a scan (ZAP
  rules) is still a gate.
- **`crissp repair` never overwrites a product's chart (F-199).** It used to put crissp's chart back and park the
  product's templates in `crissp/not-crissp/`. Now a changed chart is listed under "Needs you". A product with its own
  chart puts it in its own folder (for example `deploy/helm/<product>`) and names it in `deploy.json`
  (`cluster.chart`); repair leaves it alone.
- **Approvals from a platform you trust (F-203).** An agent on a platform without a session log or a terminal can
  run `crissp approve <file>... --why "..." --by "Name <email>" --via <platform> --answer <token>` with an answer the
  platform signed (Ed25519). It counts only for the key `crissp/testsuite/approvers.json` trusts for that platform,
  for exactly the files, content, reason and person asked, within 24 hours. `crissp init --baseline <file> --trust
  <platform>=<key>` records a new project's signed starting gates, so its scaffold's first commit passes.
  `approvers.json` is a gate itself, never approved by a signed answer.

## 0.2.5 — 2026-11-29

- **Vibe: `crissp approve` finds your Approve in the same turn (F-190).** In 0.2.4 an agent in Mistral Vibe that asked
  the question and ran `crissp approve` again in the same turn heard "Not approved yet": until the turn ends, Vibe keeps
  the answer in its journal in another shape. crissp now reads it there too, bound to the question tool's own call by
  its id, so another tool's output that prints the same answer still counts for nothing. Claude Code was not affected.

## 0.2.4 — 2026-11-29

- **`crissp approve` no longer needs a terminal (F-187, D-03).** The agent may run it now: it names one question,
  which the agent asks with its app's own question tool (Claude Code's AskUserQuestion, Mistral Vibe's
  ask_user_question), and it approves once you chose **Approve** there. The model writes the question but never the
  answer: the app records your click in its own session log, and crissp reads it there. The yes holds for exactly the
  content and the reason it asked about; a "Not approved" for it anywhere, a yes in chat, or a subagent's answer
  counts for nothing. The agents' guard (Claude Code and Vibe alike) refuses running the gatekeeper by hand and any
  write into the session logs, and the tripwire files one as a finding. `approvals.json` says how each yes was given
  (`via`).
- **At a terminal, `crissp approve` asks again (F-183).** In 0.2.3 it answered "Not approved" at every real terminal
  without showing the question: a terminal cannot seek, and opening `/dev/tty` for reading and writing at once failed
  silently. It now opens the terminal once to ask and once to read, and says on stderr why when there is none.
- **crissp's own tools no longer block the licence check (F-189).** The pip requirements under `crissp/` pin crissp's
  own test, lint and deploy tools, which never ship with a product: like npm dev packages, they are listed and never
  block (pylint, the duplicate-code check, is GPL). A product's own requirements still block on a copyleft licence.
- **A fresh project starts on the newest Python, 3.15 (F-184).** `crissp init` without `--python` (and `repair`, for
  a project that names none) took the Python that crissp happened to run on, and `uvx` picks the oldest that fits
  (3.12). `--python` still chooses another. A project that already names its Python keeps it.

## 0.2.3 — 2026-11-28

- **One crissp version per project, and loud when another one runs (F-170).** The `crissp==<version>` in `.mcp.json`
  is the one pin; `.vibe/config.toml`, the git hook, deploy scripts and docs follow it. Every `crissp` command (so the
  hook, `deploy` and the checks too) says on stderr, with `!! crissp:`, when the crissp that runs is not the pinned
  one, or, at a terminal, older than the newest on PyPI (asked at most once a day; `CRISSP_OFFLINE=1` never asks).
- **The one upgrade: `uvx crissp@latest repair --yes`.** It moves the pin and every copy of it (now also
  `crissp@<version>`) to the newest crissp, and then says to restart the crissp tools of open sessions. An older
  crissp no longer moves a project's pins back: it says it is older and leaves them. A `.vibe/config.toml` written anew
  never pins lower than `.mcp.json`.
- **Open sessions no longer quietly run the older crissp.** The crissp tools (Claude Code, Vibe) check the pin on every
  call; once it moved past them, they answer with how to restart them (Claude Code: `/mcp`, crissp, Reconnect; Vibe:
  restart it) and do nothing else. They name their real version (they said 0.1.0). This works from the tools of
  0.2.3 on: a session still on 0.2.2 tools needs one restart by hand.
- **The dashboard follows the upgrade.** `crissp dashboard` stops this project's dashboard when another crissp started
  it, and starts its own on the same port.
- **`crissp version`** names the crissp that runs and from where, the project's pin, the newest on PyPI and every other
  `crissp` on PATH (an old `uv tool install` or `pipx` one) with how to bring it level. `crissp --version` still prints
  just `crissp <version>`.
- The docs say `uvx crissp@latest init`: a bare `uvx crissp` keeps running the version uv cached first. Right after a
  release, `uvx --refresh crissp@latest` asks PyPI anew. A test holds every tracked file of crissp, and a freshly
  brought-in project, to the one version.
- **An agent never grades its own work.** Every rule an AI agent works under is now also a check that refuses, never
  only a line in CLAUDE.md or AGENTS.md (README, *Guardrails for AI agents*, says which layer holds what):
  - **The gates are the product owner's (F-176).** The git hook and `crissp check` stop a commit that loosens a lint,
    test, scan or CI setting, adds a suppression comment (`# noqa`, `# nosec`, `eslint-disable`, `@ts-ignore`, ...)
    or loosens a baseline, until `crissp approve <file> --why "..."`. It asks at the terminal itself, so an agent's own
    command cannot answer it, and approves exactly the content shown. A baseline may always get stricter.
  - **The agents' own tools refuse what crissp owns (F-175).** `crissp guard` is the pre-tool hook of Claude Code
    (`.claude/settings.json`, with deny rules) and Mistral Vibe (`.vibe/hooks.toml`): an edit of the backlog, the
    results, the baselines, the approvals or crissp's own files is refused with the crissp tool to use; the product's
    gate files and `crissp/` ask first, and so do `docker compose down -v` and `docker rmi`. `crissp init` and
    `crissp repair --yes` put it in place and keep your own settings.
  - **crissp's own files stay crissp's (F-171).** A changed `crissp/CRISSP.md`, git hook, crissp skill or chart
    template stops the commit and the full run; `crissp repair --yes` puts crissp's copy back (a file of your own in
    the chart's templates is moved to `crissp/not-crissp/`, never deleted).
  - **CVE-free base images (F-172).** `audit.image_policy` in `suites.json`: `dhi.io` (Docker Hardened Images) first,
    then the official images, every image pinned by digest. A floating tag or another registry stops the commit, and
    the crissp tool `images` says which image to use, and loudly when `dhi.io` does not answer here (`docker login
    dhi.io`). `crissp repair --yes` adds the policy to a project that has none.
  - **One Python (F-173).** `python` in `suites.json` (`crissp init --python 3.15`; the default is the one crissp runs
    on). A Dockerfile, `requires-python`, ruff's `target-version` or `.python-version` that names another stops the
    commit and the full run, and every brief, AGENTS.md and the agreement say it.
  - **An image's accepted CVE holds for that image only (F-174).** An acceptance in `accepted-risks.json` for a
    finding in an image names the image (`image`), one entry per image.
  - **Suppression comments do nothing (F-177).** ruff runs with `--ignore-noqa` and crissp's own required rules
    (syntax errors, undefined names and the security rules `S`), ESLint with `--no-inline-config`, stylelint with
    `--ignore-disables`, and coverage no longer honours `# pragma: no cover`. A rule or a line that is honestly off
    goes in `crissp/testsuite/lint-exceptions.json` (`rule`, `why`, `by`, `since`, and `file` or `match`), and holds
    only once the product owner ran `crissp approve` on it. **After the upgrade, a `# noqa` or `eslint-disable` you
    relied on shows its finding again.**
  - **No vague red (F-178).** Every failed step says one next action read from its log: the failing test, the
    uncovered line, the file and line a tool names, the function the quality ratchet names; else to stop and ask the
    product owner. After two failures of a step in a row it says to stop, never to loosen a gate. The git hook no
    longer mentions `--no-verify`.
  - **The grader is separate from the worker (F-179).** `crissp check` and the full run test a fresh checkout of the
    commit (a git worktree; on CI the checkout is fresh already), never the working tree an agent works in. The
    certificate says where it ran, and only a clean run moves it: **run `crissp check-all` once after the upgrade.**
  - **A tripwire in the agents' own session logs (F-180).** `crissp check` reads every tool call of this project's
    Claude Code and Mistral Vibe sessions for the known tricks (`--yes` on a prompt, `--no-verify`,
    `core.hooksPath`, crissp's engine by hand, `crissp@latest`, `sed -i` on a guarded file, `crissp approve`,
    `down -v`, `docker rmi`, a guarded file written with the agent's own tools), files each new one as a finding for
    the product owner, and shows them on the Activity page.
  - **Red-team tests (F-181).** crissp's own suite has a stand-in agent try every known trick on a sample project, and
    proves which layer catches each. It found one hole, now closed: **a project without `audit.image_policy` now has the
    default policy** (`dhi.io`, then the official images, by digest) instead of none.
  - **Accepted risks hold only as approved (F-182).** `accepted-risks.json` accepts nothing until the product owner
    ran `crissp approve` on it; three or more acceptances with the same why all fail (one reason per risk); `image`
    names one image, never a pattern. **After the upgrade, approve your existing file once.**
  - What no check on your machine stops: an agent with a shell can still write the certificate or `approvals.json`
    itself. CI on the pushed commit and the product owner's review of the pull request (CODEOWNERS, branch protection)
    are the graders no agent reaches.

## 0.2.2 — 2026-11-28

- **The frontend lint switches itself on in a project that already has code (F-155).** `crissp repair --yes` and
  `crissp init` write the lint baseline of every frontend lint step that has none
  (`crissp/testsuite/lint-baseline.json`: commit it), so the step is green from the first run and the findings only
  go down from there. `crissp lint --baseline` writes them all again, with no paths to type.

## 0.2.1 — 2026-11-28

- **Code quality, held by a ratchet (F-142).** A new `quality` step measures the cyclomatic complexity of every
  function (lizard, pinned) and the copied blocks (ten lines or more, in any language), in `crissp check` for every
  change under `app/`. A new complex function (above 15), a more complex one or more duplicated lines fail it; old code
  does not, and a green run lowers the baseline (`crissp/testsuite/quality-baseline.json`). For an honest reason:
  `python3 crissp/testsuite/lib/quality.py --accept "why"`. The dashboard has a Code quality tile beside the gate.
- **The running app is scanned (F-143).** The full run of a project with a `docker-compose.yml` runs OWASP ZAP (the
  image pinned by digest) on a throwaway stack of its own (built fresh, removed with its volumes afterwards). A canary
  comes first: ZAP must find the missing headers of a page crissp serves, else the scan proves nothing. Then the
  passive baseline of `http://127.0.0.1:8080`, and where `audit.dast` says so, a sign-in through the app's first-run
  setup (a fresh password per run; the token goes to ZAP from a private file) and the API scan of its OpenAPI
  definition. A high or medium risk blocks unless accepted in `accepted-risks.json`; the project's own
  `zap/rules.tsv` can make a rule FAIL or IGNORE it. It needs Docker.
- **Licences checked and an SBOM (F-144).** The full run checks the licence of every dependency (`package-lock.json`,
  and the requirements resolved with their transitive packages, licences from PyPI) and writes a CycloneDX SBOM to
  `crissp/testsuite/results/sbom.cdx.json`. GPL, AGPL, SSPL and other licences a product may not ship block;
  LGPL, MPL and unknown licences are listed; dev-only packages never block. `audit.licenses.allow` allows a package
  for good, with why.
- **`crissp repair` and `crissp init` turn the new steps on in projects brought in earlier (F-145).** It adds the template's `quality`,
  `licenses` and `dast` steps and their `audit` settings to a project's `suites.json` where they are missing, and
  leaves the project's own steps and settings as they are; `crissp init` over such a project does the same.
- **The lint and the scans skip build output (F-150).** crissp's frontend lint linted a git-ignored `dist/`
  (thousands of findings in minified bundles): its ignore patterns were read from crissp's own cache, never from the
  project. ESLint and stylelint now get the project's own files by name, as git lists them (every `.gitignore`
  counts), and never a build folder (`dist`, `build`, `node_modules`, `coverage`, `.next`, `.nuxt`, `.svelte-kit`,
  `.turbo`), even where nothing ignores it. Semgrep and `trivy fs` leave the build folders out as well.
- **The frontend lint finds mistakes, not layout (F-151).** stylelint uses its recommended rules, as crissp's own
  CSS does (no layout rules, no `no-descending-specificity`), and React hooks are held to `rules-of-hooks` and
  `exhaustive-deps`. A project that uses the React Compiler gets the compiler's rules too: `frontend_lint
  --react-compiler` in its `frontend-lint` step.
- **Switch the frontend lint on in a project that already has code (F-152).** `frontend_lint --baseline`
  writes what the lint finds now into `crissp/testsuite/lint-baseline.json` (commit it). From then on the findings
  only go down, like coverage only goes up: an unchanged file may keep its count of each rule, a new or changed file
  must be clean, and a green run with fewer findings shrinks the baseline. Without a baseline every finding blocks,
  as before.
- **Switch one lint rule off, with a reason (F-153).** `crissp/testsuite/lint-exceptions.json` lists rules the
  project switches off, each with `rule`, `why`, `by` and `since` (like `accepted-risks.json`). Their findings are
  not counted, every run says how many there were, and the dashboard's Lint tile lists the rules that are off. An
  incomplete entry is red and switches nothing off.
- **`crissp repair` names every template step a project lacks, and `--yes` adds it (F-160).** A project brought in by
  an older crissp could miss `frontend-lint`, `audit`, `secrets`, `sast` and the audit block, and repair said
  "nothing out of place". Now each missing step is named; `--yes` adds the ones whose part is there (with their path
  rules, the shared ground and the audit block), and a step whose part is somewhere else is said under "Needs you". A
  step the project keeps under its own name (the same `run`) is not missing.
- **`crissp repair` moves every older `crissp==<version>` in the tracked files (F-161).** Not only `.mcp.json` and
  `.vibe/config.toml`: a deploy script, the README, the agreement, deploy settings and their tests named the old
  crissp too, so the release gate ran an older crissp than the session. Each file is listed and moves with `--yes`;
  the history (`CHANGELOG.md`, the backlog, `changes.json`) stays as it was.
- **`crissp repair` says when a scan of the project's own does what a crissp step does (F-162).** bandit (ruff's S
  rules in `backend-lint` are the same checks), gitleaks on the files or the history (the `secrets` step scans the
  whole history) and Grype (the `audit` step scans the same images with trivy), each with the one to keep. Nothing is
  changed.
- **The audit labels build-stage images apart from the ones that ship (F-163).** An image only a build stage uses
  (`FROM node:22-alpine AS build`) is "build stage, never ships"; its CVEs still count.
- **The audit says when it scanned this machine's copy of an image (F-164).** trivy scans a local image as it is, so a
  stale local build showed CVEs its Dockerfile no longer has. The report gives the image's build date and "local",
  and for an image a compose file builds, the command that builds it fresh; `audit.build_images: true` builds those
  before the scan.
- **The Verify stage no longer calls a dirty tree green (F-165).** "Green on <commit>, the last commit; uncommitted
  changes" instead of "this commit".
- **A secret found in a test file says: check first whether it is a fake (F-166).** Before, every hit said "rotate it,
  then remove it from the history", also for test keys and variables named token.
- **The pre-commit hook lints only what you commit (F-154).** A part with nothing staged is skipped, and the
  backend and frontend lint look at the staged files only, so an old finding elsewhere no longer blocks a commit.
  `crissp check` and CI still lint everything.

## 0.2.0 — 2026-11-28

The first minor release: crissp now lints and secures what it tests, shows where the work is in six stages, works
with Mistral Vibe as well as Claude Code, and has a UX suite that discovers what users need. In short:

- **Lint:** backend and frontend lint for a product, with crissp's own pinned tools (nothing written into the
  product's files), and a pre-commit hook that runs them; crissp's own Python has one layout.
- **Security:** secrets in the git history (gitleaks), unsafe code (Semgrep with crissp's rules), and an audit of the
  pinned tools, the images and the deploy chart.
- **Stages:** Discover, Plan, Build, Verify, Review and Release, on a dashboard page and as a crissp tool, with Ask
  Claude and Ask Vibe per stage.
- **Vibe:** the crissp tools, the skill and the UX team run on Mistral Vibe too.
- **UX suite:** a map of every screen, the personas' jobs, discovery rounds, a review screen and designs to approve.
- **Dashboard:** one top bar, the workers page, the activity page with every Claude and Vibe session, and fresh
  pictures.

0.1.10 was never released: its changes are in this one.

### Everything in this release

- **The website names the released version as soon as VERSION changes (F-141).** It was rebuilt only when its pages,
  pictures or look changed, so the bump to 0.2.0 left it saying 0.1.10.
- **crissp's own Python has one layout (F-97).** It was formatted once with `ruff format`, and the `python-lint`
  step now checks the layout (`ruff format --check`) and the line length. `git blame` skips the layout commit
  (`.git-blame-ignore-revs`; locally `git config blame.ignoreRevsFile .git-blame-ignore-revs`).
- **See where the work is in the six stages, and get help with each (F-130).** The dashboard has a Stages page
  (`/stages`, first in the top bar): Discover, Plan, Build, Verify, Review and Release, which stage the work is in now,
  and per stage what is in it and whose move it is (to set up, work to do, waits for you, clear). It is read from the
  backlog, the release certificate, git, `VERSION`, `CHANGELOG.md` and the UX team's state. Ask Claude and Ask Vibe copy
  the command that starts a session on that stage (`claude "crissp: help me with Plan"`, the same with `vibe`), and
  Discover can start the UX team's rounds right there. The crissp tool has a new `stage` tool, so Claude Code and
  Mistral Vibe both get the same answer and the same instructions per stage. Helping never pushes, tags, publishes or
  deploys.
- **Every session opens with the stage and offers its help (F-131).** At the start of a session, and on every
  `<!-- CRISSP … -->` prompt, Claude and Vibe now say which stage the work is in and offer the next step, for example
  setting up the UX suite when there is none yet. It is a new section of the agreement, *The six stages*; `crissp
  repair --yes` brings it into projects brought in earlier.
- **Vibe's crissp skill knows the stages too (F-140).** The `crissp` skill and the root `AGENTS.md` name the `stage`
  tool, so a Vibe session asks where the work is before it starts; `crissp repair --yes` updates the skill.
- **Decide once, for a whole rule, area or screen (E7-F4-02).** In the review screen's verdict bar, press `s` to give
  your verdict to the advice's screen, its area or its rule instead: it then holds for every piece of advice under it
  that has no verdict of its own (the nearest one wins, and your verdict on one piece of advice always wins). Advice you
  agreed with that comes back on two screens or more is proposed as a rule in the **Rules** tab; make it a rule and it
  is written to `crissp/uxsuite/rules/`.
- **One screen at a time, from the keyboard (E7-F4-01).** The UX page's new **Review** tab shows how far the product
  is (every screen new, seen, discussed, decided, designed, approved, built or accepted, as one bar) and goes through
  the screens that wait for you first. Per screen: the shot with the team's advice pinned where it is, next to the
  design; the advice must first; and one verdict bar at the bottom of the window. 1 2 3 give the verdict, ← → go to the
  previous or next screen, ↑ ↓ to the previous or next item; after a verdict it moves on to the next open one.
- **The browser measures what it can, so the team does not guess (E7-F2-02).** A rule can say what the browser checks
  for it at every shoot: text that is cut off or runs past the screen, tap targets under 44 × 44 on a phone, the
  primary action below the fold, a see-through dialog, a control without a visible focus. Tick them in the Rules tab
  (or write `measure:` in the rule's file, or "Measured by the browser: ..." under a section of PRINCIPLES.md; the
  template's principles 1, 6, 7 and 8 do). Each shot keeps what was found; the enlarged screenshot draws a numbered box
  where it is, and the team reports it as a fact under its rule.
- **Accept what was built, or send it back (E7-F5-01).** Once an approved design is built and its walk shot again, the
  Designs tab puts the new screens next to the design. **Accept** moves its backlog item to review; **Not good…** moves
  it back to doing and writes your reason as a finding for that item. Screenshots taken before the approval are never
  judged as the build.
- **Discovery: can every persona do their jobs? (E7-F3-02).** `crissp ux --discover` (or the new **Jobs** tab) asks
  the team about the whole product: every persona tries their own jobs on the mapped screens and says done, hard or
  impossible, where they gave up and why. The moderator turns what cannot be done into needs. Approve a need and it
  becomes a design request (a walk with the need as its brief) whose first design starts at once; reject it with a
  reason and the next discovery round reads why.
- **A map of every screen, and the gaps (E7-F3-01).** `crissp ux --map` lists the product's screens in the UX page's new
  **Map** tab, so the team looks at more than the walks someone wrote. It crawls the running product read-only (its own
  links only, never one that signs out or deletes, at most `map.max` pages per device), adds the screenshots your E2E
  tests list in `crissp/uxsuite/results/test-shots/screens.json` (`map.tests` points elsewhere), and the walks' own. Per
  area you see every screen with its pictures, how it was found and its gaps: no link reaches it, the crawl could not
  open it, or no walk looks at it.
- **Vibe's desktop app gets the crissp tools (F-100).** A Vibe desktop session listed only Vibe's own tools: the
  desktop app starts MCP servers from its own folder with only a few environment variables, so the server was not
  found (a relative path) or did not know the project. `.vibe/config.toml` now names the project's folder (`cwd` and
  `CRISSP_ROOT`), starts `uvx` by its full path and gives the first download 60 seconds. `crissp init` writes it, and
  `crissp repair --yes` writes it anew for a project brought in earlier (when it holds only crissp's server; it says
  what to add when it has servers of its own). Because the file names your machine's folder, `.vibe/` is now kept out
  of git as a whole: each clone runs `crissp repair --yes` once (which it already does for the git hook). If your
  project committed `.vibe/config.toml`, repair tells you to `git rm --cached` it. Restart Vibe afterwards.
- **Checks started from Vibe run with your terminal's tools (F-107).** Vibe's desktop app gives the crissp server
  its own PATH, so a check started through the crissp tool could pick up a Mac's old bash 3.2 and fail where the
  same check from a terminal passes. `.vibe/config.toml` now carries the PATH of the shell that ran `crissp init` or
  `crissp repair --yes`; run `crissp repair --yes` once from your terminal and restart Vibe.
- **An agent starts working at once (F-110, F-111).** The root `AGENTS.md`, which Mistral Vibe reads as its
  instructions, now gives the first moves itself: `brief`, `backlog`, `run` and `status`, and what waits for your yes
  (the full run, a push, a deploy). Before, it pointed at two long files, and a session spent its first steps reading
  them. A new crissp skill (`.agents/skills/crissp/SKILL.md`) is the playbook for the crissp tools: which tool for
  which question, the order of a session, and what to do when a call is slow. `crissp init` writes both;
  `crissp repair --yes` brings them to a project brought in earlier, without touching an `AGENTS.md` you wrote yourself.
- **The crissp tools answer within a minute (F-108).** Vibe cancels a tool call after 60 seconds. The dashboard,
  a plan and `status` now answer within 45 seconds and say to ask again when something is still going. A dashboard
  that already runs is answered at once instead of being started a second time.
- **The full run starts only when you asked for it (F-112).** Through the crissp tool, `check-all` now needs
  `asked: true`, which an agent may only pass when you asked for the full run. For its own work it uses `check`.
- **The agreement says how a Vibe session stays small (F-102).** "Sessions that stay small" now names Vibe's own
  commands next to Claude Code's: `/clear` or a new desktop session per item, `/compact <what to keep>`, Vibe's
  automatic compaction threshold, and the `task` tool's `explore` agent for heavy output. `crissp repair --yes` brings
  the section into projects brought in earlier.
- **The Activity page shows Mistral Vibe's sessions too (F-101).** `/activity` lists the Vibe sessions working in
  the repository next to Claude Code's, read from Vibe's own session logs (`VIBE_HOME`, else `~/.vibe`): the last
  prompt, the latest step, its subagents, and the history the last request carried, with the same "start fresh"
  warning past 300k tokens. Each session says whether it is Claude Code or Mistral Vibe. It also reads the turns Vibe
  packs away in a long session, and shows a crissp call Vibe makes from a program as the tools it used (F-109).
- **The Activity page warns about the context budget (F-104).** Besides the 300k-token history, a session's card
  now says when its main thread holds 10 or more images (screenshots belong in a subagent that reports text) or read
  a file of more than 800 lines whole (read the part needed). For Claude Code and Mistral Vibe sessions alike.
- **The UX team walks on Mistral Vibe too (F-103).** Rounds and designs run on an agent CLI that is installed:
  Claude Code, or Mistral Vibe when Claude Code is not there; `CRISSP_UX_CLI=vibe` (or `claude`) picks one. On Vibe a
  run stays as safe as on Claude Code: it works in its own results folder and Vibe refuses a write anywhere else, it has
  no shell, no web and no MCP servers, it reads only the UX suite and the agreement and never a `.env` file. It plays
  the personas itself, one after the other, since Vibe gives a headless run no agents.
- **crissp's own lint holds the engine to the standard library and finds copied code (F-93).** The `python-lint`
  step also scans every import in the engine's runtime code (anything outside the standard library and the engine's
  own modules fails, by file and line) and runs pylint's duplicate-code check (six similar lines or more).
- **crissp's own Python is held to more of ruff's rules (F-92).** Besides the defaults: bugbear's likely bugs, bandit's
  security rules (a shell stays forbidden), simpler forms, import order, names, comprehensions, ruff's own rules (a
  `noqa` that suppresses nothing fails) and a docstring per module. The rules live in `pyproject.toml` alone, so an
  editor or a hand-run `ruff check` gives the step's answer.
- **The crissp tool only probes this machine's dashboard (F-91).** Checking whether the dashboard is up, it now opens
  only `http://127.0.0.1` addresses, never a file or another host named in the dashboard's log.
- **A test that could not fail now can (F-90).** A `pytest.raises(match="cannot hold a |")` matched every message,
  since `match=` is a regular expression. ruff's RUF043 is now part of crissp's own lint, and 19 patterns are escaped
  or made raw.
- **The dashboard opens with a verdict (F-70).** The Overview first says whether the last run is ready to release,
  and when it is not, which steps failed, each linked to its own log. Tiles have short names, say what is not right
  yet and link to it ("3 changes without a passing test" opens just those changes); line and branch coverage share
  one tile; steps and test suites sit side by side. On Runs & logs a failed step's log is open and a passed one folded.
- **A Security tile (F-73).** The CVE audit, the secrets scan and the unsafe-code scan get a tile with what each found
  ("nothing found", or how many findings block the release), next to the Lint tile. Scans and suites without tests no
  longer appear in the suites table as "0 tests".
- **The Tests tab shows failures first and stays in the page (F-71).** One long failing assertion no longer makes the
  table thousands of pixels wide.
- **Easier on a phone, and readable buttons (F-72).** The top bar no longer makes pages scroll sideways on a phone: the
  sections get a row of their own. Text on the purple accent is dark in the dark theme, so primary buttons pass WCAG AA
  contrast.
- **See the debate, and enlarge a design (F-80).** A round on the UX page now shows the debate itself, not only the
  moderator's summary: each persona's first look (score, what is good, the problems with a link to the screenshot,
  ideas) and every answer per debate round (who agrees, who disagrees with whom and why, who changed their mind), live
  while the round runs. Every screenshot and design opens big over the whole page: before, side by side or after, at
  fit, 100%, 150% or 200% (keys 1-3 switch the view, + - 0 zoom, Esc closes).
- **git lints before every commit (F-50).** `crissp init` writes `.githooks/pre-commit` and sets
  `core.hooksPath .githooks`, so a commit runs the project's lint steps first (`lint` and every `*-lint` step, such as
  `backend-lint` and `frontend-lint`) and a red lint stops it. The hook runs the crissp `.mcp.json` pins (the new
  `crissp hook` command), without fetching it when that version is installed. For projects brought in earlier, and in
  every fresh clone (`core.hooksPath` is not committed), `crissp repair --yes` makes the hook and turns it on. Neither
  ever switches off hooks a repository already has (its own `core.hooksPath`, or hooks in `.git/hooks`): they say
  what to do instead. `git commit --no-verify` skips the hook once.
- **Lint has its own tile on the dashboard (F-41).** The Overview shows a Lint tile next to the tests: "Clean", or
  how many problems each lint step found (ruff, Biome, ESLint, Stylelint and shellcheck are read from their logs),
  red when one failed. A lint step is a step whose key is `lint` or ends in `-lint`, like the template's
  `backend-lint` and `frontend-lint`. Lint steps no longer appear in the Suites table as "0 tests".
- **"Changes proven" on this repository's dashboard counts the package tests (F-40).** The `package` step now writes
  its test results for the dashboard, so the changes proven by `test_cli` and `test_package` no longer show as
  "missing" while they pass.
- **The UX suite's team and rules are yours to edit (E7-F1-01, E7-F2-01).** The UX page has a **Team** tab that adds,
  edits, switches off and removes a persona (name, role, device, moderator, the brief and the jobs they come to do),
  and a **Rules** tab that does the same for the rules the team judges by (title, weight must · should · could, on or
  off). Each persona is a file in `crissp/uxsuite/personas/` and each rule a file in `crissp/uxsuite/rules/`, in git
  and editable by hand; the first change in the page moves the personas out of `team.json` and the rules out of
  `PRINCIPLES.md` (which keeps its introduction), so there is one place for each. A persona that is off takes no part
  in a round and brings no device to a shoot; a rule that is off is left out. Every round and design gets the rules
  that hold, and the advice names the rule it is about. Projects that have not changed anything keep working as they
  are; `crissp repair` leaves both folders where they are.
- **Several backends and frontends, and the advice to split (F-60).** When a project is brought in, Claude now first
  asks how many backends and frontends the product has and will have, and advises a part of its own for each
  (`app/backend-<name>/`, `app/frontend-<name>/`, each with its own steps; CRISSP.md, *Several parts*). `crissp check
  --plan` advises splitting a part whose tests take more than about three minutes (the last run's time, else
  `suites.json`'s), because every change in that part runs all of them.
- **Static security analysis (SAST) for every project (F-44).** A new `sast` step runs Semgrep (pinned, offline, no
  metrics) with crissp's own rules on `app/`: Python, JavaScript, TypeScript and JSX. It blocks on eval or exec of a
  value, a shell command built from a value, `yaml.load`, switched-off TLS checks and a debug server, and lists for
  review pickle, SQL built from strings, HTML put into the page from a value and `dangerouslySetInnerHTML`. A project
  can add its own rules folders (`"sast_rules"` in `suites.json`'s `audit`); its `.semgrepignore` counts. The
  backend's lint now also runs ruff's security rules (`S`, from Bandit) on top of the backend's own ruff
  configuration (`ruff_check .`), with `assert` and made-up passwords allowed in tests. Projects brought in earlier
  can copy the `sast` step and change their `backend-lint` run to `ruff_check .`.
- **The git history is scanned for secrets (F-43).** A new `secrets` step runs gitleaks (pinned) over every commit
  and is red on a key, token or password that reached git. It says the file, line, commit and rule, never the value.
  It runs in `crissp check` for every change under `app/`. The project's own `.gitleaks.toml`, `.gitleaksignore` and
  `gitleaks:allow` count; a finding that is no secret is best allowed in `.gitleaks.toml` by its file
  and value, since a `.gitleaksignore` fingerprint names a commit and misses in a shallow clone (F-51). A step runs it as `audit secrets`.
- **Every project is audited in its full run (F-42).** `crissp init` now gives a project an `audit` step (full run
  only, once `app/` exists): pip-audit of `app/backend/requirements.txt`, npm audit of `app/frontend`, trivy for the
  dependencies, the Dockerfiles, the Helm chart, Terraform and the images the compose file and the chart name. A
  place the project does not have yet is listed as "not there yet", not red (`"missing": "skip"` in `suites.json`'s
  `audit`). Projects brought in earlier can copy the step and the `audit` section from the template. A step runs it
  as `audit run`.
- **The scanners are pinned, and checked before they run (F-42).** The audit no longer runs whatever `trivy` a machine
  has on its `PATH`: crissp fetches trivy 0.76.2 (and, for the new secrets step, gitleaks 8.30.1) once from the
  release, checks it against the SHA-256 crissp ships, and keeps it in its cache (`CRISSP_CACHE`, else
  `~/.cache/crissp`). A download that differs is refused. Linux and macOS, x86_64 and arm64; on Windows the guards
  run in WSL 2.
- **New projects lint the frontend too (F-30).** The project template gets a `frontend-lint` step next to
  `backend-lint`, there once `app/frontend/package.json` is and run by `crissp check` for every change under
  `app/frontend/`. It lints with crissp's own tools (F-34), so a frontend needs no lint setup of its own: ESLint
  9.39.5 with `@eslint/js`, typescript-eslint 8.72.2 (TypeScript 6.0.3), eslint-plugin-react-hooks 7.1.1,
  eslint-plugin-jsx-a11y 6.10.2 and eslint-plugin-react 7.37.5 (only `react/no-danger`), and stylelint 17.16.0 with
  stylelint-config-standard 40.0.0. They are pinned with their lockfile in crissp, installed once into crissp's cache
  (`~/.cache/crissp`) with `npm ci`, and never touch the project's `package.json`. It needs Node.js (`npm`).
  `crissp repair` gives projects with no steps the same default.
- **The dashboard no longer misses a change, and the board shows the open decisions and findings (F-32).** The open
  page already rebuilt its data when the backlog, `changes.json` or a run's results changed, but a change made while a
  rebuild ran was skipped until the next one; now it is picked up. When a rebuild fails, the page says "not current"
  with the reason instead of "live". The Backlog board lists the open decisions and the findings (newest first, with
  how many are not fixed yet) above the lanes.
- **A check started with `run` no longer stays a zombie, and `status` can wait (F-31).** The crissp MCP server now
  reaps every check it starts the moment it ends; before, a finished check stayed a zombie that `kill -0 <pid>` still
  found alive, so an agent waiting on the pid hung until its own timeout. `status` takes `wait: true` (and `timeout`,
  default 300 s, at most 3600 s) and answers as soon as the run has ended, with its exit code and the end of its log.
  `run` now says to wait with `status`, not on the pid.
- **`crissp init` onboards Mistral Vibe as well as Claude Code (F-24).** A new project also gets `.vibe/config.toml` —
  the same crissp MCP server, pinned `uvx crissp==<version> mcp` like `.mcp.json`.
  When Vibe is installed (`VIBE_HOME`, else `~/.vibe`), init also adds the project folder to `trusted_folders.toml`,
  so Vibe loads the project-local config; `crissp repair` puts the same in place in projects brought in earlier.
  Nothing is overwritten, nothing is committed.
- **The Vibe onboarding detects the system and the installation (F-25).** `crissp init` says one line — Windows,
  macOS or Linux, whether `vibe` was found on `PATH` or only its home (`VIBE_HOME`/`~/.vibe`) exists — and what it
  did: trusted, already trusted, start Vibe once first, or not installed. The project path lands in
  `trusted_folders.toml` as valid TOML on every system (Windows backslashes escaped, and Vibe's own forward-slash
  entry is matched, never duplicated). On native Windows init also says that the bash guards (`check`, `deploy`,
  `ux`, `dashboard`) run inside WSL 2 (F-14); the Vibe onboarding itself works natively.
- **Vibe's `trusted_folders.toml` is read, never patched line by line (F-26).** init and repair share one function
  that reads the file as TOML: a Windows folder is no longer added again on every run, a one-line `trusted = [...]`
  no longer turns into invalid TOML, a folder you marked untrusted stays untrusted, and a file in a shape crissp
  does not know is left alone (it says so; trust the folder from Vibe itself).
- **`crissp repair` moves the Vibe pin too (F-27).** After an update, `uvx crissp==<new> repair --yes` moved the
  crissp pinned in `.mcp.json` but not the one in `.vibe/config.toml`, so Vibe kept the old crissp tools. Both now
  move together; only the pin changes, the file's comments and other servers stay.
- **`crissp init` asks before it trusts the folder in Vibe (F-28).** Trusting a folder lets Vibe load its
  project-local config, which is exactly what Vibe's own prompt guards. Without `--yes`, init now asks
  (`[Y/n]`, Enter is yes); with `--yes` it trusts as before. When it trusts, it says how to undo it.
- **`.vibe/config.toml` is committed, like `.mcp.json` (F-29).** It holds the same pin and nothing tied to one
  machine, so a teammate's Vibe gets the crissp tools from the clone, without `crissp repair`. The `.gitignore`
  rules are `.vibe/*` and `!.vibe/config.toml`: whatever else Vibe keeps in `.vibe/` stays local.
- **The README says it at the top: crissp works with Claude Code and Mistral Vibe**, with a badge for each.
- **New pictures** in the README and on the website, from a fresh 0.2.0 demo project (a small sample shop): the
  Stages page, the UX page's Map, Jobs and Review tabs, and the Tests dashboard's Security and Lint tiles, green and
  red; the other pictures show the new top bar.

## 0.1.9 — 2026-11-24

- **An option with a long dash works.** Teams, Outlook and Word turn `--` into `—`, so a copied
  `crissp repair —yes` stopped with "unrecognized arguments: —yes". crissp now reads a leading `—` or `–` as `--`.

## 0.1.8 — 2026-11-24

- **`crissp repair` brings the agreement's sessions section up to date.** A project brought in before 0.1.7 did not
  get "Sessions that stay small" in its `crissp/CLAUDE.md`. The section is crissp's own, so repair now puts this
  version's text in place: it replaces an older one, or adds it before "Working with the product owner" (else at the
  end). The rest of the agreement stays as the project wrote it.

## 0.1.7 — 2026-11-24

- **Sessions that stay small.** Every step Claude takes resends the whole conversation, so a long session costs more
  with every step. The framework and a new project's agreement now say how to keep sessions short: a fresh session per
  item (`/clear`), `/compact` in the middle of a long one, browser checks and screenshots in a subagent, the checks
  through `run` and `status`, searches in an Explore agent, narrow questions, and the lighter model for routine work.
- **The Activity page shows each session's history**: what its last request carried, measured as the sessions report
  does. Past 300k tokens the session gets a *long history* mark with what to do: `/clear` between items, `/compact` in
  the middle of one.

## 0.1.6 — 2026-11-24

- **The PyPI page is up to date.** It shows this README: `crissp repair` with its two new repairs (and to run it after
  an update), and the dashboard with the workers and the Activity page.
- **The website takes its version from `VERSION`** (it said 0.1.0 in its example) and lists `crissp repair`.

## 0.1.5 — 2026-11-24

- **The dashboard reads a change's source as you wrote it.** A plain path in `changes.json` is shown as that file from
  the top (it used to stop the dashboard), and a folder is found and shown by its files. The template's `changes.json`
  now says the format: `{file, symbol}`, where the symbol is the line of the fix to show.
- **`crissp repair` puts two more things in place**: plain-path sources in `changes.json` become `{file, symbol}`, and
  the crissp pin in `.mcp.json` moves to the crissp you run repair with, so the MCP tools follow the new version.

## 0.1.4 — 2026-11-24

- **One top bar on every page.** The Tests dashboard, the backlog board, the UX suite, the workers page and the Claude
  sessions pages now show the same sections in the same order (Tests · Backlog · UX · Workers · Activity · Sessions), with the
  open one marked. Backlog is a section of its own, and opens the board. The title follows the open section
  ("Shop · Backlog" on the board), the menu starts at the same place on every page, and a page's own tabs (Tests, UX)
  get a row of their own instead of wrapping.
- **The board shows how the backlog moves.** "Moved recently" above the lanes lists the newest moves (from → to, how long
  ago, and the commit, or "not committed" for a move in the working tree). Each card says how long it has stood in its
  column, and its details list every move. A commit shows on the board within seconds.
- **An Activity page** (`/activity`) shows live what Claude is doing in this repository: per session the last prompt,
  what the orchestrator (the main thread) is doing now and for how long, and every agent it started, running ones first,
  each with its own current step; agents that finished more than an hour ago are counted, not listed. It reads Claude
  Code's own transcripts on this machine and shows only what Claude sent to its tools.
- **New pictures** in the README and on the website, from a fresh 0.1.4 demo project, including the Activity page,
  the workers and the board's movement.

## 0.1.3 — 2026-11-24

- **The dashboard opens in every project, whatever its history holds.** An old commit with a backlog file saved in
  another encoding (Windows' cp1252) stopped it before it served anything; now that file is read as it was meant, with
  its items' statuses. The dashboard also reads and writes its pages as UTF-8 under any locale (a Latin-1 locale
  failed before).
- Tests that need a database share **one PostgreSQL server, with a database per worker** (named after
  `PYTEST_XDIST_WORKER`), never a server per worker. The framework and the template agreement say so, and the
  testsuite README has the session fixture.

## 0.1.2 — 2026-11-17

- **Tests run in parallel, sized to the machine.** A step that says `"parallel": true` spreads its tests over as many
  workers as this machine can take. That is the tightest of three limits: the CPUs less one, three quarters of the
  available memory per worker (`memory_mb`, default 256), and the step's test files. It works on a Mac and on Linux,
  including a CI runner's cgroup limits; `CRISSP_WORKERS=<n>` sets the count yourself.
  - Coverage still counts every worker, so the gate sees the same numbers.
  - The run says how many workers it used (`passed (11s, 15 workers)`), and `crissp check --plan` says how many a step
    will get and why.
  - The template's backend step is parallel. crissp's own tests run in 11 s instead of 37 s on a 16-CPU Mac.
- **A `/workers` page** on the dashboard server (`crissp dashboard`, linked from Tests and UX) shows the run spread over
  the machine, live:
  - the CPUs, the memory and what is available, and how many workers a parallel step gets here and why;
  - per step, how far it is, about how long is left, and what passed or failed;
  - one lane per worker: the test it runs now and for how long (marked quiet after a minute), what it finished, and
    how much of the step it was busy.

  Every test is recorded as it finishes, per worker, in `crissp/testsuite/results/timing/`.

## 0.1.1 — 2026-11-10

- **The product has a default place**: `app/backend/`, `app/frontend/` and `docker-compose.yml` at the root. A new
  project's steps (`backend`, `backend-lint`, `frontend`) appear once their part exists, so `crissp check-all` is green
  before there is any code. The UX suite walks the local stack (`http://127.0.0.1:8080`) instead of a dev server. Until
  that stack runs, a design is `crissp ux --propose`; `crissp/uxsuite/` holds only its configuration. CRISSP.md has a
  new section, *The product's place*.
- **`crissp repair`** says what a project brought in earlier has out of place, and `crissp repair --yes` puts it in
  place:
  - the old template's steps on `src/`;
  - a UX suite walking `127.0.0.1:5173`;
  - files such as a prototype in `crissp/uxsuite/`, which move to `docs/ux/`;
  - the agreement's old `crissp/tool` line;
  - template files missing from `crissp/`;
  - an old `crissp/CRISSP.md`;
  - missing `.gitignore` rules.

  It also says what needs you, such as no commit yet or no `docker-compose.yml`. It never deletes, never commits and
  never changes the backlog's content.
- **A design has the moderator's check**: the moderator now writes down what it found in a design (a verdict: ready,
  ready with remarks or not ready; what the designer fixed; what still stands), and the UX suite shows it under the
  design. A finished design without a check says so. Before, the check happened but left nothing behind.
- The template's agreement says the crissp tools come from the crissp MCP server in `.mcp.json`, not from a
  `crissp/tool` folder that an installed project does not have.

- `crissp dashboard` opens this project's dashboard, never another one. With a dashboard of another project already on
  the port (8766, or `CRISSP_DASHBOARD_PORT`), it leaves that one running, takes the next free port and says so
  ("Port 8766 serves the dashboard of …: this project gets port 8767."). Before, it opened the other project's
  dashboard, so this project's tests and UX results seemed missing. The crissp tool's `dashboard` action follows the
  same rule.
- The coverage baseline is rewritten only when a number moves, so a green `crissp check-all` no longer asks for an
  extra commit that only records a commit hash.

## 0.1.0 — 2026-11-05

The first standalone release of C.R.I.S.S.P. (Consistent, Repeatable, Innovative, Secure, Scalable, Programming), the
agentic SDLC framework for Claude Code: AI colleagues (Claude, its agents, the UX team and a designer) plan, build,
review and test the product, guards prove every change, and the product owner decides. Every piece of work can be
traced from the first observation to the release that delivered it.

- **Install it as a package**: `uvx crissp init` brings a folder in. It runs `git init` when the folder is not a
  repository yet, then writes the agreement, the backlog, the product's configuration and the deployment template. It
  never overwrites a file and never commits. Then `crissp check`, `check-all`, `deploy`, `dashboard`, `ux` and `mcp`
  run the framework for the project in the current folder, and every message names those commands. The first full
  run says what is left: commit the coverage baseline it wrote, then `crissp check`. `.mcp.json` pins the project's
  crissp version.
  Requires Python 3.12 or newer; the engine uses only the standard library.
- **The framework** (`crissp/CRISSP.md`): the six letters and how each one is checked, the artefacts every
  C.R.I.S.S.P. repository has, the formats of findings, decisions, epics, features and items, who does what, and the
  guards.
- **The agreement** (`crissp/CLAUDE.md`, loaded by a short root `CLAUDE.md`): how one product is built, tested,
  released and run, read first in every session. `crissp/AGENTS.md` tells an agent working next to the main session
  what its part is, where its limits are and how to report.
- **The backlog** (`crissp/backlog/`): PLAN, DECISIONS (D-xx), FINDINGS (F-xx) and one file per epic, in three levels
  (epic → feature → item), with statuses `todo` · `doing` · `review` · `done`. Only the product owner accepts work.
- **The crissp tool** (`crissp/tool/`, registered in `.mcp.json`): an MCP server that uses only the standard library.
  `brief` and `backlog` give Claude the lines it asks for, so it doesn't have to read the files. `finding`,
  `decision`, `epic`, `feature` and `item` write entries in the backlog's own format under the next free number. `run`,
  `status` and `dashboard` start the checks in the background. It never deploys and never marks work as done.
- **The guards**:
  - `crissp/check.sh` runs only what a change can affect (the impact plan). With `--plan` it shows what it would run.
  - `crissp/check-all.sh` is the full run.
  - The coverage gate only lets coverage go up.
  - The release certificate records exactly which commit was tested.
  - `crissp/deploy.sh` deploys only behind the release gate, which has no bypass: a green full run at most 7 days
    old, plus a green check for every change since.
- **The dashboard** (`crissp/test.sh --dashboard`): what the last runs proved, and the backlog board. It never runs a
  test.
- **The UX suite** (`crissp ux`): fictional users walk through the running product, debate it from their own point of
  view, and a moderator turns that into advice. A designer makes proposals on request. Every design shows **before and
  after** side by side (what people see now on a laptop or a phone, next to the design), with *Approve*, *Approve with
  a remark…*, *Again, with…* and *Reject* right under it. An approved design becomes a backlog item, and the remark is
  the first thing in it.
- **One dashboard, one look**: `crissp dashboard` serves the Tests dashboard, the backlog board and the UX suite on one
  local server (127.0.0.1), with links between them, in one dark theme (a light theme can be chosen and is
  remembered).
- **The deployment template** (`crissp/deploy/`): a Helm chart (backend, nginx frontend, PostgreSQL with a nightly
  backup, behind Traefik with security headers, redirects and NetworkPolicies, non-root and read-only) and Terraform for
  the cluster side (namespace, pull secret, default-deny, quota, limits). `crissp deploy --cluster` reads everything
  from `deploy.json`: the release gate, then terraform plan, a y/N, apply, the images, helm and the health check.
  `--cluster-plan` shows what it would do and changes nothing.
- The product's parts, its steps and its coverage rules are configured in `crissp/testsuite/suites.json`, so the
  guards work for any stack.
- **The template** (`crissp/template/`): what a repository gets when it is CRISSPified. It includes the agreement, the
  agents' rules, the backlog skeleton, the release notes, the ignore rules, the testsuite and the UX team, with
  placeholders Claude fills in from the real repository. Nothing is committed before the product owner has reviewed
  the diff.
