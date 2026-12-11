# 02 — Architecture

## Shape: modular monolith first

- **[ARC-001] MUST** Start as a modular monolith: one deployable, several modules with
  hard boundaries. Split a module into a service only when there is a measured reason
  (independent scaling, separate team, separate compliance boundary), recorded in an ADR.
- **[ARC-002] MUST** Each module is hexagonal:

```
module/
  domain/        pure logic and types, no I/O, no framework imports
  application/   use cases; orchestrates domain + ports
  ports/         interfaces (traits / protocols) the use cases need
  adapters/      database, HTTP, queues, external APIs — implement ports
  api/           the module's public surface for other modules
```

- **[ARC-003] MUST** Dependencies point inward: `adapters → application → domain`.
  `domain` imports nothing from `adapters` or frameworks.
  guard: `arch.layering` (import-linter / dependency-cruiser / cargo-modules)
- **[ARC-004] MUST** Modules talk to each other only through the other module's `api/`.
  No reaching into another module's tables or internals. guard: `arch.module-boundaries`
- **[ARC-005] MUST** No dependency cycles between modules. guard: `arch.no-cycles`

## Shared code is where complexity breeds

- **[ARC-006] MUST** A `shared/` or `common/` module may contain only small, stable,
  generic building blocks (types, error base classes, ids, time). No business logic.
  guard: `arch.shared-is-generic` (size and fan-out limits in thresholds.toml)
- **[ARC-007] SHOULD** Prefer a little duplication over the wrong abstraction. Extract
  only on the third real occurrence, and only when the three callers want the same thing.
- **[ARC-008] MUST** When a shared function needs to behave differently for a new
  caller, create a new function or a strategy. Do not add a mode parameter
  (see QA-SIM-003).

## Types carry the rules

- **[ARC-009] MUST** Parse, don't validate. Untrusted input becomes a typed domain
  value at the edge (`EmailAddress`, `TenantId`, `Money`), and inner code only accepts
  those types.
- **[ARC-010] SHOULD** Make illegal states unrepresentable: use enums / sum types for
  state machines (`Draft | Submitted | Approved`), not a status string plus nullable
  fields.
- **[ARC-011] MUST** IDs are typed per entity (`InvoiceId`, not `Uuid` or `str`), so an
  invoice id cannot be passed where a customer id is expected.

## Language choice per module

| Use | Default | Why |
|-----|---------|-----|
| Auth, authorization policy, money, audit log, crypto, parsers of untrusted input | Rust | Compile-time guarantees, explicit errors, no memory bugs |
| Business modules with fast change | Rust or Python (strict typing) | Team velocity vs guarantees — decide in an ADR |
| AI/ML pipelines, data processing, glue | Python | Ecosystem |
| Frontend | TypeScript strict + React | Ecosystem and typing |

- **[ARC-012] MUST** Types shared between backend and frontend are generated from one
  source (OpenAPI → TS client, or Rust types via `ts-rs`/`specta`). No hand-copied
  types. guard: `api.generated-types-fresh`

## Data ownership

- **[ARC-013] MUST** Each table is owned by exactly one module. Other modules read it
  through that module's API, or through a published read model.
- **[ARC-014] SHOULD** Use the transactional outbox for events that must leave the
  database consistently.

## Decisions

- **[ARC-015] MUST** Architecture decisions are ADRs in `docs/adr/NNNN-title.md`
  (template in `templates/adr.md`), with status, context, decision, consequences.
  Superseded ADRs stay, marked superseded.
