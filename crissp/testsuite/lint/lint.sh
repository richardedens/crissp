#!/usr/bin/env bash
# crissp/testsuite/lint/lint.sh: this repository's lint step (F-38). Dev-only: these tools never reach the package.
#   1. shellcheck on every tracked bash script (a bash/sh shebang, or a .sh file), pinned in requirements.txt here
#      (shellcheck-py), run with uv
#   2. ESLint on every tracked JavaScript file (the shared look, the Tests dashboard, the UX suite's page), pinned in
#      package.json and package-lock.json here; npm ci when node_modules is missing or older than the lock
#   3. stylelint on every tracked CSS file (F-96), pinned beside ESLint, with stylelint.config.mjs here
#   Both run through own_lint.py (E11-F1-03): crissp's limits for readable code, and the lint ratchet
#   (crissp/testsuite/lint-baseline.json) holds what the code had when they came; a new or changed file is clean
#   4. the limits hold: planted.py plants code one over each limit and lints it with crissp's own configuration and
#      with the frontend-lint kit a project's frontend gets (installed into crissp's cache)
#   5. the refactor tools' TypeScript side (E11-F10): refactor_tests.py runs frontend-lint/refactor/tests with node --test
#      and the kit's pinned TypeScript
# Without uv or Node.js a step is FAILED with how to get it, never a silent pass.
#
#   lint.sh                     lint everything; exit 0 only when all are clean
#   lint.sh --list shell|js|css the files it lints, one per line
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="${CRISSP_ROOT:-$(cd "$HERE/../../.." && pwd)}"
cd "$ROOT" || exit 1

shell_files() {
  local f first
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    if [[ "$f" == *.sh ]]; then echo "$f"; continue; fi
    IFS= read -r first < "$f" || true
    if [[ "$first" == '#!'*bash* || "$first" =~ ^#!.*/sh[[:space:]]*$ ]]; then echo "$f"; fi
  done < <(git ls-files)
}
js_files() { git ls-files '*.js' '*.mjs' | grep -v '^crissp/testsuite/lint/'; }
css_files() { git ls-files '*.css'; }

if [ "${1:-}" = "--list" ]; then
  case "${2:-}" in
    shell) shell_files ;;
    js) js_files ;;
    css) css_files ;;
    *) echo "usage: lint.sh [--list shell|js|css]" >&2; exit 2 ;;
  esac
  exit 0
fi

failed=0
bad() { echo "FAILED: $*"; failed=1; }

echo "== shellcheck (every bash script)"
scripts=()  # bash 3.2 (a Mac's /bin/bash) has no mapfile (F-107)
while IFS= read -r f; do scripts+=("$f"); done < <(shell_files)
if command -v uv >/dev/null 2>&1; then
  # -s bash: a sourced file without a shebang (lib/steps.sh) is bash too; -x follows what a script sources
  if uv run --quiet --no-project --python "${CRISSP_PYTHON:-python3}" --with-requirements "$HERE/requirements.txt" shellcheck -s bash -x "${scripts[@]}"; then
    echo "ok: shellcheck, ${#scripts[@]} scripts"
  else
    bad "shellcheck"
  fi
else
  bad "uv is not installed: shellcheck cannot run (https://docs.astral.sh/uv/)"
fi

echo "== ESLint and stylelint (every JavaScript and CSS file, held by the lint ratchet)"
if command -v npm >/dev/null 2>&1; then
  record="$HERE/node_modules/.package-lock.json"
  if [ ! -f "$record" ] || [ "$HERE/package-lock.json" -nt "$record" ]; then
    (cd "$HERE" && npm ci --silent --no-audit --no-fund) || bad "npm ci in crissp/testsuite/lint"
  fi
  if [ -x "$HERE/node_modules/.bin/eslint" ] && [ -x "$HERE/node_modules/.bin/stylelint" ]; then
    if CRISSP_ROOT="$ROOT" "${CRISSP_PYTHON:-python3}" "$HERE/own_lint.py"; then
      echo "ok: ESLint and stylelint, $(js_files | wc -l | tr -d ' ') JavaScript and $(css_files | wc -l | tr -d ' ') CSS files"
    else
      bad "ESLint or stylelint"
    fi
    echo "== the limits hold (code planted one over each, crissp's own lint and the frontend-lint kit)"
    "${CRISSP_PYTHON:-python3}" "$HERE/planted.py" own || bad "crissp's own lint does not hold the limits"
    "${CRISSP_PYTHON:-python3}" "$HERE/planted.py" frontend || bad "the frontend-lint kit does not hold the limits"
    echo "== the refactor tools' TypeScript side (node --test with the kit's TypeScript)"
    "${CRISSP_PYTHON:-python3}" "$HERE/refactor_tests.py" || bad "the refactor tools' TypeScript tests"
  else
    bad "ESLint and stylelint are not installed: npm ci in crissp/testsuite/lint (needs Node.js 20 or newer)"
  fi
else
  bad "Node.js (npm) is not installed: ESLint and stylelint cannot run (https://nodejs.org, 20 or newer)"
fi

exit "$failed"
