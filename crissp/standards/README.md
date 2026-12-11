# crissp engineering standard

This folder is the rulebook every product built with crissp must follow.
Agents read it before they start work. Guards check it before anything is green.
A person decides when a rule may change.

## How to read this

Every rule has an ID, a level and, where possible, the guard that checks it.

```
[API-SEC-001] MUST  Every operation declares auth and its permission.   guard: api.authz-declared
```

| Level    | Meaning                                                                   |
|----------|---------------------------------------------------------------------------|
| MUST     | Not negotiable. A guard blocks the change, or a human must sign an exception. |
| SHOULD   | Default. Deviate only with a recorded reason in an ADR.                   |
| MAY      | Allowed, your choice.                                                     |

A rule without a guard is a rule a person checks during review. The goal is to move
every MUST to a guard over time.

## Precedence

1. Law and contract (DORA, Cbw/NIS2, BIO2, AI Act, CRA, GDPR, client agreements)
2. This standard
3. ADRs in the product repo (`docs/adr/`), which may tighten but never loosen a MUST
4. Agent judgement

## Files

| File | Covers |
|------|--------|
| [00-principles.md](00-principles.md) | Way of working, simplicity, roles, integrity of the rules |
| [01-threat-model.md](01-threat-model.md) | Threat modelling process, attack surface inventory, abuse cases |
| [02-architecture.md](02-architecture.md) | Modular monolith, boundaries, language choice, ADRs |
| [03-backend.md](03-backend.md) | Domain code, errors, configuration, secrets, concurrency |
| [04-api.md](04-api.md) | API contract, versioning, validation, rate limits, errors |
| [05-frontend.md](05-frontend.md) | Components, state, browser security, accessibility |
| [06-identity-oidc.md](06-identity-oidc.md) | Authentication with OIDC, sessions, authorization |
| [07-multi-tenancy.md](07-multi-tenancy.md) | Tenant isolation at every layer |
| [08-data.md](08-data.md) | Data classification, encryption, retention, audit log, GDPR |
| [09-testing.md](09-testing.md) | Who writes tests, what to test, test levels |
| [10-quality-gates.md](10-quality-gates.md) | Lint, types, complexity ratchets, suppressions, tooling per stack |
| [11-supply-chain.md](11-supply-chain.md) | Dependencies, SBOM, signing, provenance, release |
| [12-operations.md](12-operations.md) | Logging, monitoring, incidents, backup, resilience testing |
| [13-compliance-map.md](13-compliance-map.md) | DORA, Cbw/NIS2, BIO2, EU AI Act, CRA, GDPR mapped to rules and evidence |
| [14-ai-agents.md](14-ai-agents.md) | Rules for AI agents working in the repo, and for AI features in the product |
| [thresholds.toml](thresholds.toml) | Machine-readable limits the guards read |
| [templates/](templates/) | Threat model, ADR and exception file (the agents' hooks are `crissp guard`, written by `crissp init`) |

## Supported stacks

The rules are stack-neutral. Tooling is named per stack in
[10-quality-gates.md](10-quality-gates.md).

| Layer | Default | Also supported |
|-------|---------|----------------|
| Core backend | Rust | Python 3.12+, Go |
| Frontend | TypeScript (strict) + React | — |
| Data | PostgreSQL | — |
| Infra | OpenTofu/Terraform, Helm | — |

Pick per module, not per whim: Rust where correctness and security are critical
(auth, money, audit, policy), Python where velocity and the AI ecosystem matter.
Record the choice in an ADR.

## Changing this standard

These files are protected. Agents cannot edit them (see [SEC-INT-001] in
00-principles). A change needs a pull request by a person, approval from the
CODEOWNER, and a line in `CHANGELOG.md` with the reason.
