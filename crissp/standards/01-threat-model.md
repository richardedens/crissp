# 01 — Threat model and attack surface

Most security is decided before the first line of code. A threat model is short,
lives next to the code, and changes with it.

## When

- **[SEC-TM-001] MUST** Each product has `docs/security/threat-model.md`
  (template: `templates/threat-model.md`). guard: `security.threat-model-present`
- **[SEC-TM-002] MUST** A backlog item that touches a trust boundary gets a threat-model
  delta before implementation. Trust-boundary changes include: a new endpoint, a new
  external integration, a new data category, a new role or permission, a change to
  authentication, tenancy, file upload, or an AI feature.
  guard: `security.tm-delta-required` (triggered by changed paths and labels)
- **[SEC-TM-003] MUST** The threat model is reviewed at least every 6 months and after
  every security incident. The review date is in the file header.
  guard: `security.tm-freshness`

## How: STRIDE per boundary, in one page

For every trust boundary in the data-flow diagram, ask:

| Threat | Question | Typical control |
|--------|----------|-----------------|
| **S**poofing | Can someone pretend to be another user, tenant or service? | OIDC, mTLS, signed tokens |
| **T**ampering | Can data or code be changed in transit or at rest? | TLS, signatures, integrity checks, immutable audit |
| **R**epudiation | Can someone deny they did something? | Append-only, hash-chained audit log |
| **I**nformation disclosure | Can data leak across users or tenants? | Authorization, RLS, encryption, error hygiene |
| **D**enial of service | Can someone exhaust resources? | Rate limits, quotas, timeouts, size limits |
| **E**levation of privilege | Can someone gain rights they should not have? | Deny-by-default policy, least privilege |

Add for AI features: **prompt injection, data exfiltration through tool calls,
over-permissioned agents, and output used as instructions** (see 14-ai-agents).

## Abuse cases

- **[SEC-TM-004] MUST** Each threat-model entry with risk ≥ medium has at least one
  abuse case written as a test: "As an attacker in tenant B, I request invoice 42 of
  tenant A, and get 404." guard: `security.abuse-case-tests`
- **[SEC-TM-005] SHOULD** Abuse cases live in `tests/security/` and run in every
  full run.

## Attack surface inventory

- **[SEC-AS-001] MUST** Keep a machine-readable inventory at
  `docs/security/attack-surface.yaml`. guard: `security.attack-surface-inventory`

```yaml
# docs/security/attack-surface.yaml
entrypoints:
  - id: api-public
    kind: http
    exposure: internet        # internet | partner | internal | local
    auth: oidc-user
    spec: api/openapi.yaml
  - id: webhook-payments
    kind: http
    exposure: internet
    auth: hmac-signature
  - id: worker-queue
    kind: queue
    exposure: internal
    auth: workload-identity
outbound:
  - id: idp
    target: https://login.example.eu
    data: [identity]
  - id: llm-provider
    target: https://api.mistral.ai
    data: [prompt, retrieved-docs]
    dpa: true
data_stores:
  - id: main-db
    kind: postgres
    classification: confidential
    tenant_isolation: rls
admin_paths:
  - id: break-glass
    requires: [mfa, two-person, audit]
```

- **[SEC-AS-002] MUST** Every route in the API spec maps to an entrypoint in the
  inventory. A route that is not in the inventory fails the build.
  guard: `security.routes-in-inventory`
- **[SEC-AS-003] MUST** Every outbound host the code calls is listed. Egress in
  production is deny-by-default and allow-listed from this file.
  guard: `security.egress-allowlist`
- **[SEC-AS-004] SHOULD** Reduce the surface before defending it: remove unused
  endpoints, debug routes, admin UIs on the public network, unused ports and
  unused dependencies.

## Risk rating

Use a simple 3×3: likelihood (low/medium/high) × impact (low/medium/high).
High residual risk needs a named owner and the product owner's acceptance in
`crissp/testsuite/accepted-risks.json`. Accepted risks expire after 6 months.
