# 10 — Quality gates and tooling

Guards are deterministic. They read limits from `thresholds.toml` on the base ref
(SEC-INT-002). Two kinds of limits:

- **Ceilings** apply to new code (new functions, new files).
- **Ratchets** apply to existing code: a touched unit may not get worse than its
  baseline in `crissp/testsuite/*baseline.json`. The baseline is updated automatically only when
  numbers improve.

## Gates per stage

| Stage | Runs | Blocks on |
|-------|------|-----------|
| Pre-commit (local, agent hooks) | format, lint on changed files, secret scan, protected-path check | Any failure |
| `crissp check` (impact-based) | types, lint, affected tests, complexity ratchet, suppression ratchet, architecture rules | Any failure |
| `crissp check-all` (full run) | everything above on all code + contract/fuzz, security, isolation, e2e, a11y, coverage ratchet, SAST, SCA, licence check | Any failure |
| Nightly | fuzzing, mutation on hotspots, DAST against staging, dependency update PRs | Opens backlog items |
| Release gate | fresh green full run, SBOM, signatures, provenance, config hash, human y/N | Any failure |

## Tooling per stack

### Rust

| Concern | Tool | Setting |
|---------|------|---------|
| Format | rustfmt | default, enforced |
| Lint | clippy | `-D warnings`, plus `clippy::pedantic` (selectively allowed in `clippy.toml`), deny `unwrap_used`, `expect_used`, `panic`, `todo`, `dbg_macro`, `indexing_slicing` in non-test code |
| Complexity | clippy `cognitive_complexity`, `too_many_lines`, `too_many_arguments` | thresholds from `thresholds.toml` |
| Unsafe | `#![forbid(unsafe_code)]` | per crate; exceptions by ADR |
| Dependencies | cargo-deny (advisories, licences, bans, sources), cargo-audit | in check-all |
| Unused deps | cargo-machete | in check-all |
| Tests | cargo-nextest, proptest, cargo-llvm-cov, cargo-mutants, cargo-fuzz | |

### Python

| Concern | Tool | Setting |
|---------|------|---------|
| Packaging | uv (lockfile committed) | `uv sync --locked` in CI |
| Format + lint | ruff | `select = ["ALL"]` with a short, reviewed ignore list; `C901`, `PLR0911–PLR0915` thresholds from `thresholds.toml`; `FBT` (boolean trap) on |
| Types | pyright `strict` (or mypy `--strict`) | no `Any` in public signatures |
| Complexity | ruff + radon/lizard for the ratchet | |
| Security | bandit rules via ruff `S`, semgrep | |
| Architecture | import-linter | layers + module contracts |
| Dependencies | pip-audit, deptry (unused/missing) | |
| Tests | pytest, hypothesis, pytest-cov, mutmut, atheris | |

### TypeScript / React

| Concern | Tool | Setting |
|---------|------|---------|
| Format | Prettier (or Biome) | enforced |
| Lint | ESLint flat config with `typescript-eslint` strict-type-checked, `react`, `react-hooks`, `jsx-a11y`, `security`, `sonarjs` | `complexity`, `max-lines-per-function`, `max-params`, `max-depth`, `sonarjs/cognitive-complexity` from `thresholds.toml` |
| Types | `tsc --noEmit` strict (FE-001) | |
| Architecture | dependency-cruiser | feature boundaries, no cycles |
| Duplication | jscpd | threshold in `thresholds.toml` |
| Dependencies | npm/pnpm audit, Renovate | lockfile committed |
| Tests | vitest, Testing Library, Playwright, axe-core, Stryker, Lighthouse CI | |

### Cross-stack

| Concern | Tool |
|---------|------|
| SAST | Semgrep (with crissp rule pack in `crissp/testsuite/sast/`), CodeQL |
| Secrets | gitleaks (pre-commit + CI + build output) |
| IaC | tflint, checkov or trivy config, `helm lint`, kubeconform |
| Containers | trivy image scan, hadolint |
| API | Spectral, oasdiff, Schemathesis |
| DAST | OWASP ZAP baseline against staging (nightly) |
| SBOM | syft or cargo-cyclonedx / cyclonedx-py / cyclonedx-npm → CycloneDX |
| Signing | cosign (Sigstore), SLSA provenance |
| Markdown/docs | markdownlint, lychee (links) |
| Hotspots | git log churn × complexity (crissp `hotspots` report) |

## Suppressions

- **[QA-SUP-001] MUST NOT** Add an inline suppression (`noqa`, `nosec`, `nosemgrep`,
  `eslint-disable`, `type: ignore`, `@ts-ignore`), not even with a rule and a reason.
  A suppression does nothing: the guards ignore it and the commit guard refuses a new
  one. An exception is the product owner's approval (`crissp approve`), held in
  `crissp/testsuite/lint-exceptions.json` or `crissp/testsuite/approvals.json`.
  guard: `quality.suppression-format`
- **[QA-SUP-002] MUST** The suppression count only goes down (SEC-INT-005).
- **[QA-SUP-003] MUST** File- or directory-level excludes in tool configs are
  suppressions too, and live only in protected config.

## IDE setup (developer and agent see the same thing)

- **[QA-IDE-001] SHOULD** The repo ships `.vscode/settings.json` and
  `.vscode/extensions.json` that run the same formatters, linters and type checkers
  on save as CI (rust-analyzer with clippy, Ruff, Pyright/Pylance strict, ESLint,
  Prettier, markdownlint).
- **[QA-IDE-002] MUST** Pre-commit hooks (`pre-commit` or `lefthook`) run the fast
  gates locally. Agents' harness runs the same hooks after every edit (Claude Code
  PostToolUse hook), so they see failures immediately instead of at the end.
- **[QA-IDE-003] SHOULD** The crissp dashboard shows the ratchet deltas per change:
  complexity, suppressions, coverage, mutation score.
