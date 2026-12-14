---
name: crissp
description: How to work in a C.R.I.S.S.P. repository with the crissp tools. Use it when you start work, check work, write a finding, decision or backlog item, or want the dashboard.
---

# Working with the crissp tools

The crissp MCP server (`crissp mcp`; in Mistral Vibe the `mcp_crissp.*` tools) answers questions about the
repository so you do not have to read files for them. Each answer is a few lines. Use it instead of exploring.

## Which tool, when

| You want to know or do | Call | Never instead |
|---|---|---|
| Where the work stands (version, certificate, doing, review, next, open decisions) | `brief` | read the backlog files |
| Which of the six stages the work is in, and how to help with one (Discover … Release) | `stage`, with `stage` for one | guess from the backlog |
| One finding, decision or item; the items with a status; the open findings | `backlog` with `id`, `status` or `open` | grep `crissp/backlog/` |
| What a check would run and how long | `run` with `what: check-plan` | guess |
| Check your work (only what changed since the last green state) | `run` with `what: check`, then `status` | run the test scripts by hand |
| How a started check is doing | `status`; `wait: true` waits until it ends | wait on the pid |
| Note something you saw | `finding` (`seen`, `observation`, `goes_to`) | edit FINDINGS.md |
| A choice for the product owner | `decision` (`question`, `options`, `recommendation`) | decide it yourself |
| New work | `epic`, `feature`, `item` (with the `standards` that apply: rule IDs, families, chapters) | edit an epic file |
| The rules of the engineering standard for an item | `standards` with `item` (or `refs`) | read `crissp/standards/` whole |
| Move an item to doing or review | `item` with `id` and `status` | mark it done: that is the product owner's |
| Change an approved item (its design, criteria, tests, standards, title or size) | `amend` with `id`, `why` and the fields; the product owner applies it with `crissp approve amendment <id>` | edit the item, or move it to review while the amendment waits |
| See the results | `dashboard` (it answers the address) | start a second server |
| A base image for a Dockerfile or compose file | `images` (with `image` for one) | pick a floating tag yourself |
| A plan to rewrite the functions over the limits (one epic, a feature per area, a PBI per function, what users feel first) | `complexity`; `write: true` only after the product owner's yes | write the PBIs by hand |

## The order of a session

1. `brief`, and `stage` for where the work is in the six stages. If something is in `doing`, that is the work; otherwise ask which item, or take the first `todo`.
2. `backlog` with that item's id: what it needs and when it is done.
3. Name the item's shape first (each unit, what it owns, its layer, its tests), write a failing test, then the change. Commit what you changed: the checks test what is committed.
4. `run` `check`, then `status` with `wait: true`. Red: read only the failing lines, fix, commit, check again.
5. Move the item to `review` with `item`, and tell the product owner what is done and how it is proven.

## Readable code (`brief` names the limits; the commit hook refuses a function over them)

- Design before code: the components and what each owns, the functions with their inputs and outputs, the layer each
  sits in (route → service → domain → repository; component → hook → store → API client), the tests for each:
  written into the item first (AI-SDLC-016).
- A red limit or lint is a design question: change the design, never the code's shape to get past it (AI-SDLC-017).
  No hurry shortens the design, the tests or the checks; say what will not be done instead (AI-SDLC-018).
- A function at most complexity 10, cognitive complexity 10, 50 lines, nesting 3, 4 parameters (more: one typed
  object); a file at most 400 lines; a React component one job, at most 150 lines.
- Guard clauses, a table instead of an if/else chain, one component or handler per kind, names from the domain.
- A function you touch that is over a limit leaves simpler: pin it with a test, split it by responsibility, say the
  score in the commit message. Never a disable comment, noqa or raised limit.
- The whole section: `crissp/CRISSP.md`, *Readable code*.

## Refactoring a knot (the refactor tools; TypeScript and React now, Python next)

Help the developer understand before you change anything, then take one small step at a time:

1. `explain` with the file (and the function or component): tell the developer in plain English what the code does,
   why it is hard to work on, what is risky about changing it, and two or three ways to make it better with what each
   costs; recommend one first step and let them choose. Without `explain`: tell them the same from the tools below.
2. `covered`: which tests hold it. None: `pin` proposes a characterization test; write it and see it green first.
3. `score`: its numbers against the limits, now and at HEAD; ask again after every edit.
4. `uses`: every caller and what it passes, before you change its props or move it.
5. `split`: where it divides by responsibility (a hook, a sub-component, a helper, an API call), never part1/part2.
6. `move` or `extract` (a dry run first, `write: true` after): code moved with every import rewritten.
7. `check_refactor` after each step: the covering tests, the lint and the score, in seconds. Then commit, with the
   score in the message.

## The project's rules (`brief` names them; checks refuse what breaks them)

- One Python version (`python` in `crissp/testsuite/suites.json`; `brief` says which): every Dockerfile, `requires-python`,
  ruff's `target-version` and `.python-version`. Never another, never a newer one "because it is out".
- Base images from `images`: `dhi.io` first, else the official image, a version tag pinned by digest.
- crissp's own files, the backlog and the results are never edited by hand or with sed: the crissp tools write the
  backlog, `crissp repair --yes` puts crissp's files back, the product's settings live in its own files. Never run
  crissp's engine from uv's cache (`~/.cache/uv/…/crissp/engine`): the tools and the `crissp` command run the pin.
- These are held by checks, not only by this text: your tools refuse them (crissp's guard), the git hook refuses the
  commit, the full run fails. Do not work around a refusal; say it to the product owner.

## What waits for the product owner's yes

- `run` with `what: check-all` and `asked: true` (the full run, several minutes): only when the product owner asked
  for the full run in so many words. "Use crissp fully" is no such ask.
- A push, a tag, a publish, a deploy: never through these tools; the product owner does them.
- Writing the rewrite proposal of `complexity` (`write: true`): show it first.
- An amendment of an item (`amend` only proposes): the product owner applies it with `crissp approve amendment`.
- Marking anything done.
- `docker compose down -v`, `docker rmi`, a volume or system prune, and accepting a CVE (one entry per CVE, with
  its own why and its `image`).

## When a tool is slow or missing

- A call that does not answer within your tool time limit: call `status` (for a run) or `dashboard` again; a run or
  the dashboard keeps going in the background, it is not lost.
- No crissp tools at all: the project's `.vibe/config.toml` (Vibe) or `.mcp.json` (Claude Code) is missing or old.
  Ask the product owner to run `uvx crissp@latest repair --yes` in a terminal and restart the agent.
- A crissp tool answers that crissp was upgraded: the session still runs the older crissp. Ask the product owner to
  restart the crissp tools (Claude Code: `/mcp`, crissp, Reconnect; Vibe: restart it), then ask again.

## Keep the session small

Every step resends the whole conversation. Ask the tools narrow questions, read the part of a file you need, and
start a fresh session per item (`/clear`). Heavy output (a browser check, screenshots, a wide code search) belongs in
a subagent that reports text.
