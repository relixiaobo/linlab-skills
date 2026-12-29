#!/usr/bin/env python3
"""Deterministic integration checks for the code-delivery git_hygiene tool."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "code-delivery" / "scripts" / "git_hygiene.py"
PY = sys.executable


def git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {proc.stderr or proc.stdout}")


def run_tool(*args: str) -> tuple[int, dict[str, Any]]:
    proc = subprocess.run(
        [PY, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    payload = json.loads(proc.stdout)
    return proc.returncode, payload


def main() -> int:
    errors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="code_delivery_test_") as temp:
        tmp = Path(temp)
        remote = tmp / "origin.git"
        primary = tmp / "repo"
        wt = tmp / "wt-feature"
        upstream_clone = tmp / "upstream"

        git(tmp, "init", "--bare", "-b", "main", str(remote))
        git(tmp, "clone", str(remote), str(primary))
        for repo in (primary,):
            git(repo, "config", "user.email", "dev@example.com")
            git(repo, "config", "user.name", "Dev")

        (primary / ".gitignore").write_text("node_modules/\npreview/\n", encoding="utf-8")
        (primary / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        (primary / "other.py").write_text("OTHER = 'a'\n", encoding="utf-8")
        git(primary, "add", ".")
        git(primary, "commit", "-m", "initial")
        git(primary, "push", "-u", "origin", "main")

        # 1. Dirty primary checkout is surfaced by preflight and rejected for cleanup.
        (primary / "other.py").write_text("OTHER = 'dirty'\n", encoding="utf-8")
        code, pre = run_tool("preflight", str(primary), "--base", "origin/main")
        if code != 0 or not pre.get("dirty") or pre.get("is_linked_worktree") is not False:
            errors.append(f"preflight failed to detect dirty primary checkout: {pre}")

        code, primary_clean = run_tool("check-cleanup", str(primary), "--base", "origin/main")
        if code == 0 or primary_clean.get("safe_to_remove") is not False:
            errors.append("check-cleanup must refuse removing the primary working tree")

        # 2. Linked worktree created from origin/main while primary checkout stays dirty.
        git(primary, "worktree", "add", "--no-track", "-b", "feat/value-2", str(wt), "origin/main")
        git(wt, "config", "user.email", "dev@example.com")
        git(wt, "config", "user.name", "Dev")

        (wt / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        git(wt, "add", "app.py")
        git(wt, "commit", "-m", "feat: step 1")
        (wt / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        git(wt, "add", "app.py")
        git(wt, "commit", "-m", "feat: step 2")

        # Unintegrated commits must block cleanup.
        code, unmerged = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code == 0 or unmerged.get("safe_to_remove") is not False:
            errors.append(f"check-cleanup must block unintegrated worktree commits: {unmerged}")

        # 3. Simulate GitHub squash-merge onto origin/main PLUS an unrelated commit on origin/main.
        git(tmp, "clone", str(remote), str(upstream_clone))
        git(upstream_clone, "config", "user.email", "ci@example.com")
        git(upstream_clone, "config", "user.name", "CI")
        (upstream_clone / "unrelated.txt").write_text("concurrent main commit\n", encoding="utf-8")
        git(upstream_clone, "add", "unrelated.txt")
        git(upstream_clone, "commit", "-m", "chore: unrelated upstream advance")
        (upstream_clone / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        git(upstream_clone, "add", "app.py")
        git(upstream_clone, "commit", "-m", "feat: value 3 (#42)")
        git(upstream_clone, "push", "origin", "main")

        git(wt, "fetch", "origin", "main")

        # Untracked file in worktree must still block cleanup even after squash merge!
        (wt / "notes.tmp").write_text("untracked\n", encoding="utf-8")
        code, dirty_wt = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code == 0 or not any("Untracked" in b for b in dirty_wt.get("blockers", [])):
            errors.append(f"check-cleanup must block untracked files after squash merge: {dirty_wt}")
        (wt / "notes.tmp").unlink()

        # Ignored preview screenshot + ignored node_modules: node_modules filtered, preview surfaced, cleanup passes!
        (wt / "node_modules" / "pkg").mkdir(parents=True)
        (wt / "node_modules" / "pkg" / "index.js").write_text("", encoding="utf-8")
        (wt / "preview").mkdir(parents=True)
        (wt / "preview" / "ui-dark.png").write_text("png", encoding="utf-8")

        code, squashed = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code != 0 or squashed.get("safe_to_remove") is not True:
            errors.append(f"check-cleanup should pass squash-merged clean worktree: {squashed}")
        if squashed.get("integration_mode") != "squash_equivalent":
            errors.append(f"expected squash_equivalent mode, got {squashed.get('integration_mode')}")
        ignored = squashed.get("ignored_entries", [])
        if not any("preview" in item for item in ignored) or any("node_modules" in item for item in ignored):
            errors.append(f"expected preview artifact surfaced and node_modules filtered, got: {ignored}")

        git(primary, "worktree", "remove", "--force", str(wt))

    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"ok": True, "script": str(SCRIPT.relative_to(ROOT))}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
