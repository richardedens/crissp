# What every step's command can use (lib/run.py runs each command with bash and BASH_ENV pointing here).
#
#   covered <pytest arguments…>
#       pytest under coverage, lines and branches, of the step's sources (COVERAGE_SOURCES, COVERAGE_OMIT): the JUnit XML
#       to $JUNIT and the coverage JSON to $COVERAGE_JSON (the dashboard and the gate read them), the report in the log,
#       red below COVERAGE_FAIL_UNDER when the step names one. It runs with $PY when set (a part's own venv:
#       PY=.venv/bin/python covered …), else with the pinned test tools: uv run --with-requirements $TOOLS.
#       Coverage is measured one way, on one worker or many (results/coverage-<step>.rc: parallel, patch = subprocess,
#       then combine): the gate sees the same numbers on every machine. With WORKERS above 1 (a parallel step, lib/run.py:
#       what this machine gives it) the tests spread over that many pytest-xdist workers, a file on one (--dist loadfile).
#       With CRISSP_PLUGINS (lib/run.py) it loads crissp_timing: every test as it finishes, per worker, for /workers.
#   frontend_lint [<folder>]
#       the frontend linted with crissp's own pinned tools (lib/frontend_lint.py: ESLint and stylelint, installed once
#       into crissp's cache, never into the project), in the step's folder.
#
#   audit run | secrets | sast
#       crissp's security scans for the project (lib/audit.py, next to this file wherever crissp is installed): run is
#       the CVE and misconfiguration audit, secrets the git history, sast the code. Each writes results/<scan>.json
#       and is red on what blocks; suites.json `audit` says what each scans.
#
#   ruff_check <paths…>
#       ruff (the pinned one, through py) on top of the part's own ruff configuration, with ruff's Bandit rules (S)
#       added: a backend's lint is also a security lint. Tests may assert and use made-up secrets and random numbers;
#       nothing else is allowed there that is not allowed in the code. Before a commit (the hook's CRISSP_STAGED) it lints
#       the staged Python files of the folder only, the project's excludes still holding (--force-exclude). E11-F1-02:
#       crissp's limits for readable code come on top (lib/ruff_limits.py: C90, pylint's refactoring rules, RET, PIE,
#       ERA, with thresholds no ruff configuration can loosen), and the findings are
#       held per function (lib/ruff_hold.py: the knots the folder's lint baseline names do not block, a new one does).
#       With CRISSP_LINT_BASELINE set it writes that baseline instead, once (lib/lint_start.py).
CRISSP_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# F-186: the engine's own helpers run on the Python crissp runs on (the crissp command, lib/run.py and lib/hook.py say
# which), never on whatever python3 or uv finds first on PATH: in a git hook that can be an older one, which cannot
# parse the engine. Only when nothing said which (a script started by hand): python3.
export CRISSP_PYTHON="${CRISSP_PYTHON:-python3}"
audit() { "$CRISSP_PYTHON" "$CRISSP_LIB/audit.py" "$@"; }
# F-176: what every backend's lint holds, whatever its own configuration says: syntax errors, undefined names, and
# ruff's Bandit rules (S). A `# noqa` does nothing (--ignore-noqa): a rule is off only in lint-exceptions.json.
CRISSP_RUFF="E9,F63,F7,F82,S"
quality() { "$CRISSP_PYTHON" "$CRISSP_LIB/quality.py" "$@"; }  # complexity and duplication, held by a ratchet (lib/quality.py)
ruff_check() {
  local ignores=() limits=() verdict=(judge "$PWD" --complete) pattern code staged=() name planted status
  for pattern in "**/tests/**" "**/test_*.py" "**/conftest.py"; do
    for code in S101 S105 S106 S107 S311; do ignores+=(--extend-per-file-ignores "$pattern:$code"); done
  done
  if [ -n "${CRISSP_STAGED:-}" ]; then  # F-154: before a commit, the staged Python files of this folder only
    while IFS= read -r name; do staged+=("$name"); done < <("$CRISSP_PYTHON" "$CRISSP_LIB/sources.py" staged .py .pyi)
    if [ ${#staged[@]} -eq 0 ]; then echo "ruff: no staged Python in this folder"; return 0; fi
    set -- --force-exclude "${staged[@]}"
    verdict=(judge "$PWD")  # some files only: the baseline stays as it is
  fi
  if [ -n "${CRISSP_LINT_BASELINE:-}" ]; then verdict=(start "$PWD"); fi
  while IFS= read -r name; do ignores+=("$name"); done < <("$CRISSP_PYTHON" "$CRISSP_LIB/lint_ratchet.py" ruff-args)
  while IFS= read -r name; do limits+=("$name"); done < <("$CRISSP_PYTHON" "$CRISSP_LIB/ruff_limits.py")
  # E11-F3-02: a planted knot (complexity 20) is linted beside the code; ruff must catch it, or the rule is off
  planted="$(mktemp -d)/crissp_canary_knot.py"
  "$CRISSP_PYTHON" "$CRISSP_LIB/ruff_hold.py" knot > "$planted"
  if [ $# -eq 0 ]; then set -- .; fi
  py -m ruff check --no-cache --ignore-noqa --output-format json --extend-select "$CRISSP_RUFF" "${limits[@]}" \
    "${ignores[@]}" "$@" "$planted" | "$CRISSP_PYTHON" "$CRISSP_LIB/ruff_hold.py" "${verdict[@]}" --canary "$planted"
  status=$?
  rm -rf "$(dirname "$planted")"
  return "$status"
}
py() {
  if [ -n "${PY:-}" ]; then "$PY" "$@"; else uv run --quiet --no-project --python "$CRISSP_PYTHON" --with-requirements "$TOOLS" python "$@"; fi
}
covered() {
  local status=0 rc="$RESULTS/coverage-${STEP:-step}.rc" spread=()
  { printf '[run]\nbranch = true\nparallel = true\npatch = subprocess\ndisable_warnings = no-data-collected\n'
    if [ -n "${COVERAGE_SOURCES:-}" ]; then printf 'source = %s\n' "$COVERAGE_SOURCES"; fi
    if [ -n "${COVERAGE_OMIT:-}" ]; then printf 'omit = %s\n' "$COVERAGE_OMIT"; fi
    # F-176: a `# pragma: no cover` does nothing: a line is left out only as lint-exceptions.json says (no cover)
    printf '[report]\nexclude_lines =\n    ^\\s*if __name__ == .__main__.:\n'
    "$CRISSP_PYTHON" "$CRISSP_LIB/lint_ratchet.py" coverage-excludes | sed 's/^/    /'
    printf 'partial_branches =\n    (?!)\n'; } > "$rc"
  if [ "${WORKERS:-1}" -gt 1 ] 2>/dev/null; then spread=(-n "$WORKERS" --dist loadfile); fi
  if [ -n "${CRISSP_PLUGINS:-}" ]; then  # every test as it finishes, per worker (lib/pytest_plugin/crissp_timing.py)
    local PYTHONPATH="$CRISSP_PLUGINS${PYTHONPATH:+:$PYTHONPATH}"
    export PYTHONPATH
    spread=(-p crissp_timing ${spread[@]+"${spread[@]}"})
  fi
  py -m coverage run --rcfile="$rc" -m pytest -q -p no:cacheprovider ${spread[@]+"${spread[@]}"} --junitxml="$JUNIT" "$@" \
    || status=$?
  py -m coverage combine --rcfile="$rc" -q || status=1
  py -m coverage json --rcfile="$rc" -q -o "$COVERAGE_JSON" || status=1  # also on red: the gate says what dropped
  py -m coverage report --rcfile="$rc" --show-missing ${COVERAGE_FAIL_UNDER:+--fail-under="$COVERAGE_FAIL_UNDER"} || status=1
  return $status
}
frontend_lint() {
  py "$(dirname "${BASH_SOURCE[0]}")/frontend_lint.py" "$@"
}
