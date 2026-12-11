# 03 — Backend

## Errors

- **[BE-ERR-001] MUST** Errors are explicit. Rust: `Result` with typed domain errors
  (`thiserror`), `anyhow` only at the binary edge. Python: a small hierarchy of domain
  exceptions, never bare `except:` or `except Exception: pass`.
  guard: `lint` (clippy, ruff `BLE`, `E722`)
- **[BE-ERR-002] MUST NOT** use `unwrap()`, `expect()` or `panic!` in non-test Rust code,
  except for proven invariants with a comment. guard: `clippy::unwrap_used`,
  `clippy::expect_used`, `clippy::panic`
- **[BE-ERR-003] MUST** Errors that leave the service are mapped to safe API errors
  (04-api). Stack traces, SQL, file paths and internal ids never reach the client.

## Input and output

- **[BE-IO-001] MUST** Every input is parsed into typed values at the adapter edge
  (ARC-009). Python: Pydantic v2 models with `extra="forbid"`. Rust: `serde` with
  `deny_unknown_fields` plus domain constructors that validate.
- **[BE-IO-002] MUST** Every input has a size limit: body size, string length, array
  length, nesting depth, upload size. Defaults in `thresholds.toml`.
- **[BE-IO-003] MUST** Database access uses parameterised queries only. Rust: `sqlx`
  with compile-time checked queries. Python: SQLAlchemy Core/ORM or `psycopg` with
  parameters. No string-built SQL. guard: `security.sast` (semgrep rules)
- **[BE-IO-004] MUST NOT** deserialise untrusted data with unsafe formats
  (`pickle`, `yaml.load` without `SafeLoader`, Java serialization, `eval`).
  guard: `security.sast`
- **[BE-IO-005] MUST** Outbound HTTP calls go through one client wrapper with timeouts,
  retry with backoff and jitter, a circuit breaker, and the egress allow-list
  (SEC-AS-003). No raw ad-hoc clients. Prevents SSRF and hanging requests.
- **[BE-IO-006] MUST** File uploads: check type by content (magic bytes), limit size,
  store outside the web root with a generated name, scan when the risk warrants it,
  and never execute or render them inline from the same origin.

## Configuration and secrets

- **[BE-CFG-001] MUST** Configuration comes from the environment or a config service,
  is parsed into one typed config object at startup, and the service fails fast on
  invalid config.
- **[BE-CFG-002] MUST NOT** commit secrets, put them in images, logs, error messages,
  prompts or chat. guard: `security.secret-scan` (gitleaks, pre-commit and CI)
- **[BE-CFG-003] MUST** Secrets live in a vault or cloud KMS/secret manager, are fetched
  at runtime with workload identity, and are rotatable without a redeploy.
- **[BE-CFG-004] SHOULD** Prefer short-lived credentials (OIDC workload identity,
  dynamic DB credentials) over long-lived keys.
- **[BE-CFG-005] MUST** Feature flags have an owner and an expiry date. Expired flags
  fail the build. guard: `quality.flag-expiry`

## Concurrency and state

- **[BE-CON-001] MUST** Services are stateless; state lives in the database, cache or
  queue.
- **[BE-CON-002] MUST** Handlers for queues and webhooks are idempotent (idempotency
  key stored with the result).
- **[BE-CON-003] MUST** Every external call and every request has a timeout. No
  unbounded waits.
- **[BE-CON-004] SHOULD** Use optimistic concurrency (version column) for updates that
  users can race on.

## Cryptography

- **[BE-CRY-001] MUST NOT** implement your own crypto. Use vetted libraries
  (`ring`/`rustls`/`aws-lc-rs`, Python `cryptography`, libsodium).
- **[BE-CRY-002] MUST** Passwords, if you must store any, use Argon2id. Prefer not
  storing passwords at all (06-identity-oidc).
- **[BE-CRY-003] MUST** TLS 1.2+ everywhere, TLS 1.3 preferred; internal traffic too.
- **[BE-CRY-004] MUST** Random tokens come from a CSPRNG and have ≥ 128 bits of entropy.

## Size limits for code (also in thresholds.toml)

| Unit | Limit |
|------|-------|
| Function cognitive complexity | 10 new, ratchet on existing |
| Function length | 50 lines |
| Parameters | 4 (use a typed struct beyond that) |
| File length | 400 lines |
| Module public surface | Keep small; every public item is a promise |
