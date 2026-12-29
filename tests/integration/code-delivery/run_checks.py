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
        empty_repo = tmp / "empty"
        remote = tmp / "origin.git"
        primary = tmp / "repo"
        wt = tmp / "wt-feature"
        wt_union = tmp / "wt-union"
        upstream_clone = tmp / "upstream"

        # 0. Unborn HEAD in empty repository returns head=None cleanly.
        empty_repo.mkdir()
        git(empty_repo, "init", "-b", "main")
        code, unborn_pre = run_tool("preflight", str(empty_repo))
        if code != 0 or unborn_pre.get("head") is not None:
            errors.append(f"unborn HEAD preflight should report head=None: {unborn_pre}")

        git(tmp, "init", "--bare", "-b", "main", str(remote))
        git(tmp, "clone", str(remote), str(primary))
        git(primary, "config", "user.email", "dev@example.com")
        git(primary, "config", "user.name", "Dev")

        (primary / ".gitignore").write_text("node_modules/\n__pycache__/\npreview/\n", encoding="utf-8")
        (primary / ".gitattributes").write_text("allowlist.txt merge=union\n", encoding="utf-8")
        (primary / "allowlist.txt").write_text("revoked_user\n", encoding="utf-8")
        (primary / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        (primary / "other.py").write_text("OTHER = 'a'\n", encoding="utf-8")
        git(primary, "add", ".")
        git(primary, "commit", "-m", "initial")
        git(primary, "push", "-u", "origin", "main")

        # 1. Dirty primary checkout with Unicode/spaced filenames & renames is parsed via -z without C-escaping.
        (primary / "other.py").write_text("OTHER = 'dirty'\n", encoding="utf-8")
        (primary / "中文 说明.md").write_text("note\n", encoding="utf-8")
        code, pre = run_tool("preflight", str(primary), "--base", "origin/main")
        if code != 0 or not pre.get("dirty") or pre.get("is_linked_worktree") is not False:
            errors.append(f"preflight failed to detect dirty primary checkout: {pre}")
        if "中文 说明.md" not in pre.get("untracked", []):
            errors.append(f"expected raw UTF-8 spaced filename in untracked, got: {pre.get('untracked')}")

        code, primary_clean = run_tool("check-cleanup", str(primary), "--base", "origin/main")
        if code == 0 or primary_clean.get("safe_to_remove") is not False:
            errors.append("check-cleanup must refuse removing the primary working tree")

        # 2. Linked worktree created from origin/main while primary checkout stays dirty.
        git(primary, "worktree", "add", "--no-track", "-b", "feat/value-2", str(wt), "origin/main")
        git(wt, "config", "user.email", "dev@example.com")
        git(wt, "config", "user.name", "Dev")

        (wt / "sub").mkdir()
        (wt / "sub" / "mod.py").write_text("MOD = 1\n", encoding="utf-8")
        (wt / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        git(wt, "add", ".")
        git(wt, "commit", "-m", "feat: step 1")
        git(wt, "mv", "sub/mod.py", "sub/renamed mod.py")
        (wt / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        git(wt, "add", ".")
        git(wt, "commit", "-m", "feat: step 2")

        # Unintegrated commits must block cleanup.
        code, unmerged = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code == 0 or unmerged.get("safe_to_remove") is not False:
            errors.append(f"check-cleanup must block unintegrated worktree commits: {unmerged}")

        # 3. Simulate GitHub squash-merge onto origin/main PLUS an unrelated commit AND allowlist update.
        git(tmp, "clone", str(remote), str(upstream_clone))
        git(upstream_clone, "config", "user.email", "ci@example.com")
        git(upstream_clone, "config", "user.name", "CI")
        (upstream_clone / "unrelated.txt").write_text("concurrent main commit\n", encoding="utf-8")
        (upstream_clone / "allowlist.txt").write_text("revoked_user # comment\n", encoding="utf-8")
        git(upstream_clone, "add", "unrelated.txt", "allowlist.txt")
        git(upstream_clone, "commit", "-m", "chore: unrelated upstream advance")

        (upstream_clone / "sub").mkdir()
        (upstream_clone / "sub" / "renamed mod.py").write_text("MOD = 1\n", encoding="utf-8")
        (upstream_clone / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        git(upstream_clone, "add", ".")
        git(upstream_clone, "commit", "-m", "feat: value 3 (#42)")
        git(upstream_clone, "push", "origin", "main")

        git(wt, "fetch", "origin", "main")

        # Passing a subdirectory inside a merged worktree MUST fail root verification!
        code, sub_target = run_tool("check-cleanup", str(wt / "sub"), "--base", "origin/main")
        if code == 0 or not any("not a worktree root" in b for b in sub_target.get("blockers", [])):
            errors.append(f"check-cleanup must reject non-root subdirectory target: {sub_target}")

        # Staged rename on top of merged worktree must block cleanup via -z parsing.
        git(wt, "mv", "sub/renamed mod.py", "sub/uncommitted_rename.py")
        code, renamed_dirty = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code == 0 or not any("Staged" in b for b in renamed_dirty.get("blockers", [])):
            errors.append(f"check-cleanup must block staged rename: {renamed_dirty}")
        git(wt, "reset", "--hard", "HEAD")

        # Nested ignored dependency/cache folders filtered; nested preview artifact surfaced; squash passes!
        (wt / "packages" / "ui" / "node_modules" / "pkg").mkdir(parents=True)
        (wt / "packages" / "ui" / "node_modules" / "pkg" / "index.js").write_text("", encoding="utf-8")
        (wt / "sub" / "__pycache__").mkdir(parents=True)
        (wt / "sub" / "__pycache__" / "mod.cpython-312.pyc").write_text("", encoding="utf-8")
        (wt / "preview").mkdir(parents=True)
        (wt / "preview" / "ui-dark.png").write_text("png", encoding="utf-8")

        code, squashed = run_tool("check-cleanup", str(wt), "--base", "origin/main")
        if code != 0 or squashed.get("safe_to_remove") is not True:
            errors.append(f"check-cleanup should pass squash-merged clean worktree: {squashed}")
        if squashed.get("integration_mode") != "squash_equivalent":
            errors.append(f"expected squash_equivalent mode, got {squashed.get('integration_mode')}")
        ignored = squashed.get("ignored_entries", [])
        if not any("preview" in item for item in ignored):
            errors.append(f"expected preview artifact surfaced, got: {ignored}")
        if any("node_modules" in item or "__pycache__" in item for item in ignored):
            errors.append(f"expected nested dependency/cache noise filtered, got: {ignored}")

        # 4. Regression: `.gitattributes` `merge=union` MUST NOT allow an unmerged deletion to pass as squash_equivalent!
        initial_commit = subprocess.run(
            ["git", "-C", str(primary), "rev-list", "--max-parents=0", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        git(primary, "worktree", "add", "--no-track", "-b", "feat/unmerged-revoke", str(wt_union), initial_commit)
        git(wt_union, "config", "user.email", "dev@example.com")
        git(wt_union, "config", "user.name", "Dev")
        (wt_union / "allowlist.txt").write_text("", encoding="utf-8")
        git(wt_union, "add", "allowlist.txt")
        git(wt_union, "commit", "-m", "security: delete revoked_user (UNMERGED)")

        code, union_trap = run_tool("check-cleanup", str(wt_union), "--base", "origin/main")
        if code == 0 or union_trap.get("safe_to_remove") is not False:
            errors.append(f".gitattributes merge=union trap falsely marked unmerged branch safe: {union_trap}")

        git(primary, "worktree", "remove", "--force", str(wt))
        git(primary, "worktree", "remove", "--force", str(wt_union))

    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"ok": True, "script": str(SCRIPT.relative_to(ROOT))}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
