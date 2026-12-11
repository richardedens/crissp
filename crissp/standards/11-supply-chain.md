# 11 — Software supply chain and release

## Dependencies

- **[SC-DEP-001] MUST** Lockfiles are committed and CI installs from them only
  (`cargo --locked`, `uv sync --locked`, `pnpm install --frozen-lockfile`).
- **[SC-DEP-002] MUST** New dependencies need a reason in the PR and pass a check:
  maintained (release in the last 12 months), licence on the allow-list, no known
  critical vulnerabilities, reasonable transitive footprint. guard: `sc.new-dep-review`
- **[SC-DEP-003] MUST** Licence allow-list in `thresholds.toml` (default: MIT, Apache-2.0,
  BSD-2/3, ISC, MPL-2.0, Zlib, Unicode, OFL for fonts). Copyleft needs an ADR.
  guard: `sc.licences`
- **[SC-DEP-004] MUST** Known vulnerabilities: critical fixed or mitigated within 7 days,
  high within 30 days, tracked as backlog items with an owner. Exceptions are
  time-limited and approved by the product owner (`crissp/testsuite/accepted-risks.json`). guard: `sc.vuln-sla`
- **[SC-DEP-005] MUST** Automated update PRs (Renovate) with grouped minor/patch updates;
  each goes through the normal gates.
- **[SC-DEP-006] SHOULD** Minimum release age for new versions (e.g. 3 days) to avoid
  freshly compromised packages; pin GitHub Actions by commit SHA.
- **[SC-DEP-007] MUST** Dependency confusion protection: scoped/internal package names
  and registry configuration that never falls back to the public registry for internal
  names.

## Build

- **[SC-BLD-001] MUST** Builds run only in CI, on ephemeral runners, from a clean
  checkout. No release artifacts built on a laptop.
- **[SC-BLD-002] MUST** CI jobs have least-privilege tokens (read-only by default;
  write and signing only in the release job), and use OIDC to the cloud instead of
  stored keys.
- **[SC-BLD-003] SHOULD** Reproducible builds (pinned toolchains, `SOURCE_DATE_EPOCH`,
  Nix or locked container base images), verified by rebuilding a sample of releases.
- **[SC-BLD-004] MUST** Container images: minimal or distroless base pinned by digest,
  non-root user, read-only root filesystem, no shell where possible.

## Release evidence

- **[SC-REL-001] MUST** Every release produces:
  - a CycloneDX SBOM per artifact
  - a cosign signature on every artifact and image
  - SLSA provenance (build level 3 target)
  - the release certificate: version, commit, config hash (SEC-INT-004), full-run id
    and date, list of changes since, guard results, open accepted risks, and the human
    approval (who, when)
  guard: `release.evidence-complete`
- **[SC-REL-002] MUST** The release certificate and approvals are appended to the
  hash-chained audit log (DATA-AUD-003) and signed.
- **[SC-REL-003] MUST** Deployments verify signatures and provenance before running an
  artifact (admission policy: Kyverno / Sigstore policy-controller, or equivalent).
- **[SC-REL-004] MUST** Every production change asks a person for y/N. No agent and no
  pipeline deploys to production without it (GOV-ROLE-001).

## Vulnerability handling (product side)

- **[SC-VUL-001] MUST** `SECURITY.md` with a contact and a coordinated vulnerability
  disclosure policy; a `security.txt` on public web properties.
- **[SC-VUL-002] MUST** A process to assess, fix and communicate vulnerabilities in the
  product, including notifying customers and — where the CRA applies — reporting
  actively exploited vulnerabilities and severe incidents through ENISA's single
  reporting platform (13-compliance-map).
- **[SC-VUL-003] MUST** Security updates are delivered separately from feature releases
  when needed, and supported versions are documented with an end-of-support date.
