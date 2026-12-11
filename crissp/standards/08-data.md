# 08 — Data protection and audit

## Classification

- **[DATA-CLS-001] MUST** Every data field that leaves the "public" level is classified
  in `docs/data/catalog.yaml`: `public | internal | confidential | secret`, plus a
  `personal: true/false` flag and a GDPR category if personal.
  guard: `data.catalog-covers-schema` (every column of every migration is listed)
- **[DATA-CLS-002] MUST** The classification drives controls: encryption, logging
  (never log `secret` or `confidential` values), retention and access.

## Encryption

- **[DATA-ENC-001] MUST** Encryption in transit everywhere (BE-CRY-003) and at rest for
  all stores and backups.
- **[DATA-ENC-002] MUST** Field-level encryption for `secret` data and for special
  categories of personal data (health, BSN/national id, financial account numbers).
- **[DATA-ENC-003] MUST** Keys live in a KMS/HSM, are rotated at least yearly, and access
  to them is logged.

## Minimisation and retention

- **[DATA-MIN-001] MUST** Collect only what a documented purpose needs. A new personal
  data field needs a purpose in the catalog.
- **[DATA-RET-001] MUST** Every personal and confidential data set has a retention
  period in the catalog, enforced by an automated deletion job with evidence.
  guard: `data.retention-defined`
- **[DATA-RET-002] MUST** Test and development environments use synthetic or properly
  anonymised data, never production personal data.

## GDPR (AVG)

- **[DATA-GDPR-001] MUST** Data subject rights are supported by the product: access
  (export), rectification, erasure, restriction. Erasure covers derived stores
  (search, vector, caches, analytics).
- **[DATA-GDPR-002] MUST** A DPIA is done before processing that is likely high risk
  (large scale, special categories, profiling, AI on personal data).
- **[DATA-GDPR-003] MUST** Personal data stays in the EU/EEA unless a documented transfer
  mechanism exists. Every sub-processor (including LLM providers) is listed with a DPA.
- **[DATA-GDPR-004] MUST** A personal-data breach runbook exists, aligned with the
  incident process (12-operations).

## Audit log

The audit log is a product feature, not a debug log. It answers: who did what, to
which resource, in which tenant, when, from where, and was it allowed.

- **[DATA-AUD-001] MUST** Audit events are written for: authentication events, every
  authorization denial, every privileged or admin action, every change to
  confidential data, every export, configuration and permission changes, releases and
  deployments, and every human approval or exception in the SDLC.
- **[DATA-AUD-002] MUST** Event shape (minimum):

```json
{
  "event_id": "01J…",            "occurred_at": "2026-12-11T19:22:03.120Z",
  "tenant_id": "t_…",            "actor": {"type": "user|service|agent", "id": "…"},
  "action": "invoice.approve",   "resource": {"type": "invoice", "id": "…"},
  "outcome": "allowed|denied|failed",
  "reason": "policy:invoice-approver",
  "source": {"ip": "…", "user_agent": "…", "trace_id": "…"},
  "prev_hash": "sha256:…",       "hash": "sha256:…"
}
```

- **[DATA-AUD-003] MUST** Append-only and tamper-evident: each event includes the hash
  of the previous event (hash chain). Periodically anchor the latest hash to an
  external, write-once location (WORM object storage or a signed timestamp).
  guard: `audit.chain-verify` (daily job + in release run)
- **[DATA-AUD-004] MUST** The application role can insert into the audit store but not
  update or delete. Retention per regulation and contract (default: 7 years for
  financial clients, otherwise per catalog).
- **[DATA-AUD-005] MUST** Audit events never contain secret values or full personal
  data; reference ids instead.
- **[DATA-AUD-006] SHOULD** Tenants can export their own audit trail.

## Backups

- **[DATA-BAK-001] MUST** Automated backups with point-in-time recovery, encrypted,
  stored in a separate account/region within the EU, and immutable for the retention
  period.
- **[DATA-BAK-002] MUST** Restore is tested at least quarterly; the result (time to
  restore, data loss) is evidence for RTO/RPO (12-operations).
