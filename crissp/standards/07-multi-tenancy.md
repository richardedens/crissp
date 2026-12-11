# 07 — Multi-tenancy

A tenant leak is the worst bug a SaaS product can have. Isolation is enforced in
several independent layers, so one mistake is not enough to leak data.

## Choose the isolation model per product (ADR required)

| Model | Isolation | Cost | Use when |
|-------|-----------|------|----------|
| Shared schema + `tenant_id` + Row-Level Security | Logical, enforced by the database | Low | Default for most SaaS |
| Schema per tenant | Stronger logical | Medium | Some tenants need custom retention or export |
| Database per tenant | Strong | Higher | Regulated tenants (banks, government) or data residency demands |
| Deployment per tenant (silo) | Strongest | Highest | Contract or regulator requires it |

- **[MT-001] MUST** The model is chosen in an ADR, per product. A product may support
  more than one (pooled by default, silo for regulated tenants) behind the same code.

## Tenant context

- **[MT-CTX-001] MUST** The tenant is resolved once, at the edge, from a trusted source:
  a verified token claim or the issuer of the tenant's IdP. Never from a request body,
  query string or header the client controls without verification.
- **[MT-CTX-002] MUST** The tenant travels as a typed value (`TenantId`) in the request
  context. Repository functions require it as a parameter; there is no query path
  without it. guard: `mt.repo-requires-tenant` (semgrep/AST rule)
- **[MT-CTX-003] MUST** Background jobs, queue messages and scheduled tasks carry the
  tenant id explicitly and re-establish the tenant context before touching data.

## Database enforcement (pooled model)

- **[MT-DB-001] MUST** Every tenant-owned table has `tenant_id NOT NULL` and is part of
  every unique constraint and foreign key (`(tenant_id, id)`).
  guard: `mt.schema-check` (migration lint)
- **[MT-DB-002] MUST** Row-Level Security is enabled and forced on every tenant-owned
  table, with a policy on `current_setting('app.tenant_id')`. The application sets it
  per transaction (`SET LOCAL`). guard: `mt.rls-enabled`
- **[MT-DB-003] MUST** The application connects with a role that is not the table owner
  and has no `BYPASSRLS`. Migrations run with a separate role.
- **[MT-DB-004] MUST** Cross-tenant operations (platform admin, billing) use a separate,
  audited code path and a separate database role. Never a flag on the normal path.

## Other layers

- **[MT-CACHE-001] MUST** Cache keys, object-storage paths, search indexes, vector
  stores and queue topics are namespaced by tenant.
- **[MT-AI-001] MUST** Retrieval for AI features filters by tenant in the query to the
  vector store or search index, not after retrieval. Prompts never mix data from two
  tenants.
- **[MT-LOG-001] MUST** Logs and traces carry the tenant id; tenant-facing exports of
  logs or audit trails are filtered by tenant.
- **[MT-CRY-001] SHOULD** Envelope encryption with a key per tenant for confidential
  data; regulated tenants MAY bring their own key (BYOK). Deleting the key is part of
  tenant offboarding (crypto-shredding).
- **[MT-QUOTA-001] MUST** Rate limits and resource quotas per tenant, so one tenant
  cannot exhaust capacity for others (noisy neighbour).

## Proving isolation

- **[MT-TEST-001] MUST** An isolation test suite runs in every full run: two tenants,
  seeded data, and for every API operation and every repository function, an attempt
  from tenant B to read, list, update or delete tenant A's data must fail.
  guard: `mt.isolation-suite` (coverage: every operation in the spec)
- **[MT-TEST-002] MUST** A test proves that a query without tenant context returns
  nothing (RLS fail-closed), rather than everything.
- **[MT-TEST-003] SHOULD** Include tenant isolation in every penetration test scope.

## Lifecycle

- **[MT-LC-001] MUST** Tenant onboarding and offboarding are automated and audited.
- **[MT-LC-002] MUST** Offboarding: export on request, then deletion within the
  contractual period, including backups by expiry or crypto-shredding. The deletion is
  evidenced in the audit log.
