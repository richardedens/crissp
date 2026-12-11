# 12 — Operations, monitoring and resilience

## Observability

- **[OPS-OBS-001] MUST** OpenTelemetry for traces, metrics and logs, with a `trace_id`
  propagated through every request, job and outbound call.
- **[OPS-OBS-002] MUST** Structured JSON logs with: timestamp, level, service, version,
  tenant_id, trace_id, event name. No free-text-only logs in production.
- **[OPS-OBS-003] MUST NOT** log secrets, tokens, passwords, full personal data or
  request bodies of confidential endpoints. A redaction layer is mandatory.
  guard: `security.sast` (semgrep: logging of sensitive fields) + log-sampling test
- **[OPS-OBS-004] MUST** Security-relevant logs (auth, authz denials, admin actions,
  config changes) go to a central, access-controlled store with retention per catalog,
  separate from application debug logs.
- **[OPS-OBS-005] MUST** Alerts on: error-rate and latency SLO burn, authentication
  anomalies (spikes in failures, impossible travel), authorization-denial spikes,
  audit-chain verification failure, certificate expiry, backup failure.

## Service levels

- **[OPS-SLO-001] MUST** Each critical service has SLOs (availability, latency) and an
  error budget. Feature work pauses when the budget is spent.
- **[OPS-SLO-002] MUST** RTO and RPO are defined per service in agreement with the
  business and the client contract, and proven by restore tests (DATA-BAK-002).

## Change and configuration

- **[OPS-CHG-001] MUST** Infrastructure is code (OpenTofu/Terraform, Helm), reviewed
  and deployed through the same gates. No manual changes in production; drift
  detection runs daily.
- **[OPS-CHG-002] MUST** Progressive delivery for production: canary or blue/green with
  automatic rollback on SLO breach.
- **[OPS-CHG-003] MUST** No interactive access (SSH, exec) to production by default.
  Access is just-in-time, approved, time-limited and audited (IAM-AUTHZ-006).
- **[OPS-CHG-004] MUST** Network: deny-by-default between workloads, egress allow-list
  (SEC-AS-003), WAF in front of public endpoints, admin interfaces not on the internet.

## Incidents

- **[OPS-INC-001] MUST** An incident runbook in `docs/ops/incident.md` covering:
  detection, severity classification, roles (incident lead, comms, scribe), containment,
  evidence preservation, recovery, customer communication, and regulatory reporting.
- **[OPS-INC-002] MUST** The runbook includes a reporting decision tree with the clocks
  that apply to the product and its clients — see 13-compliance-map. Those clocks are
  short (hours), so the decision who reports, to whom, is made in advance, not during
  the incident.
- **[OPS-INC-003] MUST** Blameless post-incident review within 10 working days, with
  actions as backlog items; the threat model is updated (SEC-TM-003).
- **[OPS-INC-004] MUST** Incident exercises (tabletop) at least yearly.

## Resilience testing

- **[OPS-RES-001] MUST** Yearly penetration test by an independent party for products
  that serve critical or important functions of clients; findings tracked to closure.
- **[OPS-RES-002] MUST** Automated vulnerability scanning of running systems at least
  weekly for assets supporting clients' critical or important functions
  (DAST/infra scanning).
- **[OPS-RES-003] SHOULD** Chaos and failover tests for critical dependencies
  (database failover, IdP outage, LLM provider outage) at least twice a year.
- **[OPS-RES-004] MUST** Exit plan for critical third parties (cloud, IdP, LLM
  provider): documented, and tested where feasible.

## Business continuity

- **[OPS-BCP-001] MUST** Documented continuity and recovery plans for critical services,
  tested at least yearly, results stored as evidence.
