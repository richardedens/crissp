# 06 — Identity, authentication (OIDC) and authorization

## Authentication

- **[IAM-AUTHN-001] MUST NOT** build your own login, password storage or MFA. Use an
  OpenID Connect provider (Entra ID, Keycloak, Zitadel, Auth0, or the client's IdP).
- **[IAM-AUTHN-002] MUST** Use the Authorization Code flow with PKCE, for every client
  type. No implicit flow, no resource-owner password flow.
- **[IAM-AUTHN-003] MUST** Validate every ID and access token fully: signature against
  the provider's JWKS (cached, with key rotation), `iss`, `aud`, `exp`, `nbf`, `iat`
  with small clock skew, `nonce` for ID tokens, and an explicit algorithm allow-list
  (reject `none` and unexpected `alg`). Use a maintained library; never parse JWTs by hand.
- **[IAM-AUTHN-004] MUST** Use `state` to protect the callback, exact redirect-URI
  matching, and only HTTPS redirect URIs.
- **[IAM-AUTHN-005] MUST** Require MFA for all users of production systems, and
  phishing-resistant MFA (passkeys / FIDO2) for administrators. Check the `amr`/`acr`
  claim where the IdP provides it.
- **[IAM-AUTHN-006] SHOULD** Support multiple IdPs per tenant (enterprise SSO) via
  per-tenant OIDC configuration. Map the tenant from a verified claim or a
  pre-registered issuer, never from user input alone (07-multi-tenancy).

## Sessions

- **[IAM-SES-001] MUST** Browser sessions use the BFF pattern (FE-SEC-001). Tokens stay
  server-side; the session cookie is opaque.
- **[IAM-SES-002] MUST** Idle timeout and absolute timeout, configurable per tenant
  (defaults: 30 minutes idle, 12 hours absolute). Rotate the session id on login and
  privilege change.
- **[IAM-SES-003] MUST** Logout ends the local session and the IdP session
  (RP-initiated logout); support back-channel logout where the IdP offers it.
- **[IAM-SES-004] MUST** Refresh tokens are rotated and bound to the session; reuse of a
  refresh token revokes the session.

## Service-to-service

- **[IAM-S2S-001] MUST** Services authenticate with workload identity (OIDC federation,
  SPIFFE, cloud IAM) or mTLS. No shared static API keys between internal services.
- **[IAM-S2S-002] MUST** Machine credentials for external clients are scoped,
  expiring, revocable and listed in the attack-surface inventory.

## Authorization

- **[IAM-AUTHZ-001] MUST** Deny by default. Access is allowed only by an explicit policy.
- **[IAM-AUTHZ-002] MUST** Policies are code, separate from business logic: Cedar or
  OPA/Rego (or an equivalent policy library), versioned in the repo, with their own unit
  tests. guard: `iam.policy-tests`
- **[IAM-AUTHZ-003] MUST** Every decision takes principal, action, resource (including
  its tenant) and context. Tenant is always part of the decision (07-multi-tenancy).
- **[IAM-AUTHZ-004] MUST** Object-level checks: loading a resource by id is followed by
  an authorization check on that resource, in the application layer (API-SEC-002).
- **[IAM-AUTHZ-005] MUST** Roles and permissions are defined in one registry
  (`policy/permissions.yaml`). The API spec's `x-permission` values must exist there.
  guard: `iam.permissions-registry`
- **[IAM-AUTHZ-006] MUST** Least privilege for people too: no standing production admin
  access. Use just-in-time elevation with approval, time limit and audit.
- **[IAM-AUTHZ-007] MUST** Break-glass access exists, is documented, requires two
  people, alerts on use, and is tested twice a year.
- **[IAM-AUTHZ-008] MUST** Authorization decisions that deny, and all privileged
  actions, are written to the audit log (08-data).

## Lifecycle

- **[IAM-LC-001] MUST** Users and roles are provisioned and deprovisioned from the IdP
  (SCIM where available). Leaving the organisation removes access within one working day.
- **[IAM-LC-002] MUST** Access reviews per tenant and for internal staff at least every
  6 months; the result is stored as evidence.
