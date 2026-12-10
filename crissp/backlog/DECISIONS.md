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
