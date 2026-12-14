# Decisions

## Open — need the product owner

| # | Question | Options | Recommendation |
|---|---|---|---|
<!-- CRISSP: the real open choices found while reading the repository (each with options and a recommendation). -->

## Taken

| # | Decision | Date |
|---|---|---|
| ~~D-01~~ | C.R.I.S.S.P. itself works the **C.R.I.S.S.P.** way ([CRISSP.md](../CRISSP.md)): findings, decisions, epics, a failing test first, one commit per item, release notes, the certificate before a deploy. | 2026-11-05 |
| ~~D-02~~ | a) "make that the default way of working": app/backend + app/frontend + docker-compose.yml; the UX suite walks the running stack. Plus a `crissp repair` that puts back in place what a project already has out of place. | 2026-11-10 |
| ~~D-03~~ | c) "in VSCode / Mistral Vibe / Claude Code i want a simple yes no option like asking a question": the agent's own question tool, read from the app's session log; the terminal stays as fallback | 2026-11-29 |
| ~~D-04~~ | b) as recommended: the step passes the limits as ruff --config overrides, the stricter of crissp's and the project's | 2026-12-10 |
| ~~D-05~~ | a) as recommended: crissp's own cognitive-complexity measure on the standard library's ast | 2026-12-10 |
| ~~D-06~~ | a) as recommended: the per-function hook now, the full rules per path as each part reaches zero | 2026-12-10 |
| ~~D-07~~ | b) as recommended: preview = true with explicit-preview-rules = true | 2026-12-10 |
| ~~D-08~~ | a) crissp ships the standard to every project. The conflicts: (1) limits: the stricter of the standard's and crissp's, one source; (2) no noqa: a suppression is never allowed, not even with a rule and a reason; (3) split the work for better quality: tests are written apart from the code and shown properly to the customer, who approves them, based on the UX/UI design or on the API/backend; (4) baselines merged into the existing JSON files (no crissp/baseline/); (5) the git flow we had (no signed commits, PRs or CODEOWNERS required); (6) build the guards and commands the standard names; (7) keep crissp's guard and add what the template's hook covered that ours misses; (8) the standard is guarded. Every planned item says which standards apply, and crissp loads exactly those for it. | 2026-12-11 |
| ~~D-09~~ | The recommendation, all four: (1) lock on approval: an approved test is locked by its content hash whoever touches it; roles only order the work (a test agent's worktree first, the implementer's after, opened by the main session). (2) Screens: the journey's steps in plain words beside the approved mockup, screenshots added after the build; API: per acceptance criterion the request and expected answer as data crissp runs, approvable before code exists. (3) Approved through crissp approve's route (the agent's own question tool, a terminal, a trusted platform's signature); the pages show, never approve. (4) The content hash in crissp/testsuite/approvals.json (kind test, item, criterion). | 2026-12-11 |
| ~~D-10~~ | Option c, the passkey: crissp secure registers a passkey for the project in the dashboard on localhost (Touch ID, Windows Hello or a security key), and its public key goes in approvers.json. Every approval is a dashboard page that shows what is approved and the hash, confirmed with the touch. The signature, bound to exactly those hashes, goes in approvals.json and is verified by the hook, crissp check and CI. deploy.sh asks for the same touch before it trusts the certificate. The question tool and the terminal only point to the page. The platform's signed answer (F-203) stays for headless agents. This revises D-09 (3): a page may approve when the approval needs the touch. | 2026-12-11 |
| ~~D-11~~ | Option b; this revises D-10. The passkey is opt-in, per project. With no owner in approvers.json, approvals and the release work as today: Approve in the agent's own question tool, or `approve` at the terminal, and the platform's signed answer (F-203). Registering an owner (crissp secure, approved once at the terminal) switches on the release touch: deploy.sh asks for the passkey over the certificate and the commit. Approvals by touch switch on only when approvers.json asks for them ("approvals": "passkey"), and then one page shows everything that waits (gates, tests, tripwire hits) and one touch signs it all. Product owner: "this is ridiculous for single team members, like me", and yes to opt-in, batched, with the release touch too. | 2026-12-14 |
