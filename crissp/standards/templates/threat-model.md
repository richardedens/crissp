# Threat model — <product>

| Field | Value |
|-------|-------|
| Version | 1 |
| Last reviewed | YYYY-MM-DD |
| Owner | <person> |
| Applicable regulations | see docs/compliance/scope.md |

## 1. What are we building?

Two or three sentences. Who uses it, for what, and what would hurt most if it failed
or leaked.

## 2. Assets

| Asset | Classification | Why it matters |
|-------|----------------|----------------|
| Customer invoices | confidential, personal | Financial and personal data of tenants |
| Audit log | confidential | Evidence for regulators |

## 3. Data-flow diagram

```mermaid
flowchart LR
  user[User browser] -->|HTTPS, session cookie| bff[BFF]
  bff -->|OIDC| idp[(IdP)]
  bff -->|mTLS| api[API]
  api -->|RLS| db[(PostgreSQL)]
  api -->|egress allow-list| llm[LLM provider]
```

Trust boundaries: browser ↔ BFF, BFF ↔ API, API ↔ DB, API ↔ external.

## 4. Threats per boundary (STRIDE)

| ID | Boundary | STRIDE | Threat | Likelihood | Impact | Control (rule IDs) | Abuse-case test | Residual |
|----|----------|--------|--------|-----------|--------|--------------------|-----------------|----------|
| T1 | API ↔ DB | I | Tenant B reads tenant A's invoices | M | H | MT-DB-002, API-SEC-002 | tests/security/test_isolation_invoices | L |
| T2 | API ↔ LLM | I | Indirect prompt injection exfiltrates data via a link | M | H | AI-PROD-002, AI-PROD-004 | tests/security/test_ai_injection | M |

## 5. Accepted risks

| ID | Risk | Owner | Accepted on | Expires | Exception file |
|----|------|-------|-------------|---------|----------------|

## 6. Changes since last review

- YYYY-MM-DD: added <feature>, new threats T7–T9.
