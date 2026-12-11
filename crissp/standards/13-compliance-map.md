# 13 — Compliance map

This file maps regulations to the rules in this standard and to the evidence crissp
produces. It is an engineering aid, not legal advice: confirm scope and obligations
with the client's compliance team or counsel. Status as checked on 11 December 2026.

## Which regulations apply?

| Regulation | Applies when | Status (Dec 2026) |
|-----------|--------------|-------------------|
| **DORA** (EU 2022/2554) + RTS on ICT risk management (EU 2024/1774) | The client is a financial entity; the product is an ICT service to it (contractual obligations flow down to you) | Applies since 17 January 2025 |
| **Cyberbeveiligingswet (Cbw)** — Dutch NIS2 | The client, or your own organisation, is an essential or important entity; supply-chain duties flow down to suppliers | In force since 15 August 2026 |
| **BIO2 v1.3** | The client is a Dutch government organisation; relevant government measures are mandatory under the Cbw | v1.3 published March 2026, mandatory with the Cbw |
| **EU AI Act** (EU 2024/1689) as amended by the Digital Omnibus on AI (EU 2026/1744) | The product contains AI features, or the SDLC uses AI agents (deployer obligations) | AI literacy and prohibitions since February 2025; GPAI since August 2025; Art. 50 transparency since August 2026 (marking of generated content: December 2026); high-risk Annex III: 2 December 2027; Annex I: 2 August 2028 |
| **Cyber Resilience Act** (EU 2024/2847) | You place a product with digital elements on the EU market (software you distribute, incl. CLIs, desktop apps, and the remote processing they depend on). Pure SaaS is largely out of scope; non-monetised open source is out of scope | Reporting (Art. 14) since 11 September 2026; main obligations from 11 December 2027 |
| **GDPR / AVG** | Personal data is processed | Applies |

- **[GOV-COMP-001] MUST** Each product records its applicable regulations and its role
  (provider, deployer, manufacturer, ICT third-party service provider, supplier) in
  `docs/compliance/scope.md`, reviewed yearly. guard: `compliance.scope-present`

## Reporting clocks (put these in the incident runbook)

| Regime | Who reports | Clocks |
|--------|-------------|--------|
| DORA major ICT incident | The financial entity (you support them contractually) | Initial notification within 4 hours of classifying as major and no later than 24 hours after detection; intermediate within 72 hours; final within 1 month |
| Cbw / NIS2 significant incident | The essential/important entity | Early warning within 24 hours; incident notification within 72 hours; final report within 1 month |
| CRA actively exploited vulnerability / severe incident | The manufacturer, via ENISA's single reporting platform | Early warning within 24 hours; notification within 72 hours; final report within 14 days after a fix (vulnerability) or 1 month (incident) |
| GDPR personal-data breach | The controller (you assist as processor, without undue delay) | Authority within 72 hours; data subjects without undue delay if high risk |

Contracts with financial and government clients usually demand that you notify *them*
much faster than these clocks (often within a few hours). Put the contractual clock
in the runbook too (OPS-INC-002).

## DORA → rules → evidence

| DORA area (Regulation / RTS 2024/1774) | Rules | Evidence crissp produces |
|----------------------------------------|-------|--------------------------|
| ICT risk management framework, asset identification | SEC-TM-*, SEC-AS-001, DATA-CLS-001 | Threat model, attack-surface inventory, data catalog |
| Secure acquisition, development and maintenance of ICT systems (RTS art. 16): secure SDLC, testing before use, code review, security testing | 00-principles, 09-testing, 10-quality-gates, API-TEST-* | Guard results per change, full-run reports, release certificate |
| Vulnerability and patch management (RTS art. 10): scanning, SLAs | SC-DEP-004, OPS-RES-002 | SCA/DAST reports, vulnerability backlog with SLA tracking |
| ICT change management (RTS art. 17) | GOV-FLOW-*, SC-REL-*, OPS-CHG-* | PRs with approvals, signed release certificates, deployment audit events |
| Logging (RTS art. 12) and detection | OPS-OBS-*, DATA-AUD-* | Hash-chained audit log, alert definitions |
| Identity and access management, cryptography | 06-identity-oidc, BE-CRY-*, DATA-ENC-* | Policy tests, access reviews, key rotation logs |
| Response, recovery, backup | OPS-INC-*, OPS-BCP-001, DATA-BAK-* | Runbook, restore-test results, exercise reports |
| Digital operational resilience testing | OPS-RES-* | Pentest reports and closure, scan history |
| ICT third-party risk (art. 28–30): audit rights, exit, subcontractors | OPS-RES-004, DATA-GDPR-003 | Sub-processor list, exit plan, SBOM |

## Cbw / NIS2 (art. 21 measures) → rules

| Measure | Rules |
|---------|-------|
| Risk analysis and information-system security policies | 01-threat-model, this standard |
| Incident handling | OPS-INC-* |
| Business continuity, backup, crisis management | OPS-BCP-001, DATA-BAK-*, OPS-SLO-002 |
| Supply-chain security | 11-supply-chain |
| Security in acquisition, development and maintenance, incl. vulnerability handling and disclosure | 00, 09, 10, SC-VUL-* |
| Assessing effectiveness of measures | Ratchets, guard history, pentests |
| Cyber hygiene and training | 14-ai-agents (AI literacy), onboarding |
| Cryptography and encryption | BE-CRY-*, DATA-ENC-* |
| HR security, access control, asset management | IAM-*, SEC-AS-001 |
| MFA, secured communications | IAM-AUTHN-005, BE-CRY-003 |

## BIO2 → ISO/IEC 27002:2022 controls → rules

BIO2 follows the ISO 27002 structure, so map by control number.

| ISO 27002 control | Rules |
|-------------------|-------|
| 5.15–5.18 Access control, identity, authentication information, access rights | 06-identity-oidc |
| 5.23 Information security for use of cloud services | OPS-CHG-*, DATA-GDPR-003, OPS-RES-004 |
| 5.24–5.28 Incident management, evidence collection | OPS-INC-*, DATA-AUD-* |
| 5.30 ICT readiness for business continuity | OPS-BCP-001, DATA-BAK-* |
| 5.34 Privacy and protection of personal data | 08-data |
| 8.5 Secure authentication | IAM-AUTHN-* |
| 8.8 Management of technical vulnerabilities | SC-DEP-004, OPS-RES-002 |
| 8.9 Configuration management | BE-CFG-*, OPS-CHG-001 |
| 8.12 Data leakage prevention | 07-multi-tenancy, OPS-OBS-003 |
| 8.13 Information backup | DATA-BAK-* |
| 8.15–8.16 Logging, monitoring activities | OPS-OBS-*, DATA-AUD-* |
| 8.24 Use of cryptography | BE-CRY-*, DATA-ENC-* |
| 8.25 Secure development life cycle | 00-principles, 09, 10 |
| 8.26 Application security requirements | 01-threat-model, 04-api |
| 8.27 Secure system architecture and engineering principles | 02-architecture |
| 8.28 Secure coding | 03-backend, 05-frontend, 10-quality-gates |
| 8.29 Security testing in development and acceptance | 09-testing, API-TEST-*, MT-TEST-* |
| 8.30 Outsourced development | 14-ai-agents (agents as outsourced developers), 11-supply-chain |
| 8.31 Separation of development, test and production | DATA-RET-002, OPS-CHG-003 |
| 8.32 Change management | GOV-FLOW-*, SC-REL-* |

Verify the government-specific measures (overheidsmaatregelen) in BIO2 v1.3 that apply
to the client's systems; they add requirements on top of the ISO controls.

## EU AI Act → rules

Two separate questions:

1. **AI agents in the SDLC** (crissp itself). The organisation using agents is a
   *deployer*. Development tooling is normally not a high-risk use case. Obligations:
   AI literacy (art. 4) for people who work with the agents, and sensible oversight —
   which 14-ai-agents gives you.
2. **AI features in the product.** Classify each feature in `docs/compliance/ai-register.md`:
   prohibited / high-risk (Annex III, e.g. credit scoring, recruitment, access to
   essential public services) / transparency (art. 50: chatbots, generated content) /
   minimal.

| Obligation | Rules |
|-----------|-------|
| AI literacy (art. 4) | AI-GOV-003 |
| Transparency: tell users they interact with AI; mark generated content (art. 50) | AI-PROD-003 |
| High-risk (from 2 Dec 2027): risk management, data governance, technical documentation, logging, human oversight, accuracy/robustness/cybersecurity, QMS | 01, 08, 09, DATA-AUD-*, AI-PROD-*, release certificate as technical-documentation input |
| GPAI model use: rely on provider documentation; keep it | AI-PROD-005 |

## CRA → rules (for distributed software, e.g. crissp CLI / desktop builds)

| Obligation | Rules |
|-----------|-------|
| Secure by design and by default, minimal attack surface | 01-threat-model, 02, 03, 05 |
| SBOM (machine-readable) | SC-REL-001 |
| Vulnerability handling, coordinated disclosure, security updates, support period | SC-VUL-* |
| Reporting of actively exploited vulnerabilities and severe incidents (since 11 Sep 2026) | SC-VUL-002, OPS-INC-002 |
| Technical documentation and conformity (from 11 Dec 2027) | Release certificates, threat model, test evidence |

## Evidence pack

- **[GOV-COMP-002] MUST** `crissp evidence` (or the equivalent job) can produce, per
  release, a folder with: release certificate, SBOMs, signatures and provenance, guard
  results, threat model and attack-surface version, data catalog, open exceptions and
  accepted risks, audit-chain verification result. This is what an auditor or the
  client's risk function receives. guard: `release.evidence-complete`
