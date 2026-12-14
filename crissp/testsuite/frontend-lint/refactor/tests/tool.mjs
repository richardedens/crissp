// The refactor tools' real path for the tests, end to end: the crissp tool's registry (lib/refactor_tools.py) answers
// a tool call in a project folder, its TypeScript side run by Node.js with the kit's real TypeScript and ESLint
// (lint/refactor_tests.py installs the kit and runs these tests). Nothing stands in. A project is a fixture copied
// into a temporary git repository, its HEAD committed first.
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { performance } from "node:perf_hooks";
import process from "node:process";
import { fileURLToPath } from "node:url";

const LIB = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "lib");
const CALL = `
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import refactor_tools
try:
    print(refactor_tools.answer(refactor_tools.loaded(), Path(sys.argv[2]), sys.argv[3], json.loads(sys.argv[4])))
except ValueError as e:
    print(f"refused: {e}")
    sys.exit(2)
`;

// this process's environment without git's own (a commit hook sets GIT_DIR and GIT_INDEX_FILE for its repository)
const ENV = Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith("GIT_")));

export function git(root, ...argv) {
  const done = spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...argv], { cwd: root, encoding: "utf8", env: ENV });
  if (done.status !== 0) {
    throw new Error(`git ${argv.join(" ")}: ${done.stderr}`);
  }
  return done.stdout;
}

// a fixture folder copied into a new git repository, with these files ({path: text}) committed as its HEAD
export function project(fixture, head = {}) {
  const root = mkdtempSync(path.join(os.tmpdir(), "crissp-tool-"));
  process.on("exit", () => rmSync(root, { recursive: true, force: true }));
  git(root, "init", "-q");
  for (const [file, text] of Object.entries(head)) {
    writeFileSync(path.join(root, file), text);
  }
  git(root, "add", "-A");
  git(root, "commit", "-q", "--allow-empty", "-m", "HEAD");
  cpSync(fixture, root, { recursive: true });
  return root;
}

// the crissp tool's answer to one call: its text, whether it refused the question, and how long it took
export function call(root, tool, args) {
  const started = performance.now();
  const python = process.env.CRISSP_PYTHON || "python3";
  const done = spawnSync(python, ["-c", CALL, LIB, root, tool, JSON.stringify(args)], { cwd: root, encoding: "utf8", env: ENV });
  const seconds = (performance.now() - started) / 1000;
  if (done.status !== 0 && done.status !== 2) {
    throw new Error(`${tool} broke: ${done.stderr}`);
  }
  return { text: done.stdout.trimEnd(), refused: done.status === 2, seconds, stderr: done.stderr };
}
