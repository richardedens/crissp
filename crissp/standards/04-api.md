# 04 — API layer

## Contract first

- **[API-001] MUST** Every HTTP API has an OpenAPI 3.1 spec in `api/openapi.yaml`.
  The spec is the source of truth: server stubs or validation and the TS client are
  generated from it, or the spec is generated from typed code — but never maintained
  by hand next to the code. guard: `api.spec-matches-code`
- **[API-002] MUST** The spec is linted (Spectral with the ruleset in
  `crissp/rules/spectral.yaml`). guard: `api.lint`
- **[API-003] MUST** Breaking changes are detected against `main` (oasdiff).
  A breaking change needs a new version. guard: `api.breaking-change`

## Security per endpoint

- **[API-SEC-001] MUST** Every operation declares authentication and the required
  permission in the spec (`security` + `x-permission: invoice:read`). An operation
  without them fails the build. guard: `api.authz-declared`
- **[API-SEC-002] MUST** Authorization is enforced in the application layer by the
  policy engine (06-identity-oidc), not only by a route decorator. Object-level checks
  on every resource access (prevents BOLA/IDOR, OWASP API1).
- **[API-SEC-003] MUST** Responses are explicit DTOs. Never serialise a database entity
  directly (prevents mass assignment and excessive data exposure, OWASP API3).
- **[API-SEC-004] MUST** Rate limits and quotas per user, per tenant and per IP on every
  public endpoint; stricter on auth, search, export and AI endpoints.
- **[API-SEC-005] MUST** Request size, page size (max 100) and query complexity are
  bounded. Pagination is cursor-based for large collections.
- **[API-SEC-006] MUST** CORS is an explicit allow-list per environment. Never `*` with
  credentials.
- **[API-SEC-007] MUST** Webhooks in are verified (HMAC signature + timestamp, reject
  older than 5 minutes). Webhooks out are signed.
- **[API-SEC-008] MUST** State-changing operations accept an `Idempotency-Key` header
  where clients may retry.

## Errors

- **[API-ERR-001] MUST** Errors use RFC 9457 Problem Details
  (`application/problem+json`) with a stable `type`, a `title`, and a `traceId`.
- **[API-ERR-002] MUST** Do not reveal whether a resource exists in another tenant:
  return 404, not 403, for resources outside the caller's tenant.
- **[API-ERR-003] MUST** Validation errors list the field paths, never echo the raw
  input back.

## Versioning and lifecycle

- **[API-VER-001] MUST** Version in the path (`/v1/`) for public APIs.
- **[API-VER-002] MUST** Deprecations use the `Deprecation` and `Sunset` headers and an
  entry in the changelog, with at least 6 months' notice for external consumers.

## Testing the API

- **[API-TEST-001] MUST** Contract tests run the spec against the running service
  (Schemathesis), including fuzzing of every operation. guard: `api.contract-fuzz`
- **[API-TEST-002] MUST** For each operation, an authorization test proves that a
  caller without the permission and a caller from another tenant are refused.
  guard: `api.authz-tests` (one per `x-permission`)

## Internal and agent-facing interfaces

- **[API-INT-001] MUST** Internal APIs (between services, MCP servers, admin tools)
  follow the same rules: authenticated, authorised, specified, rate limited. "Internal"
  is not a security control.
