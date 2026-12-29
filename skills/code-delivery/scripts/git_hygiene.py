#!/usr/bin/env python3
"""Read-only Git worktree preflight and squash-aware cleanup safety checker."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


IGNORED_DEPENDENCY_NOISE = {
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".turbo",
    ".next",
    ".vite",
}


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def parse_worktree_list(raw: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in raw.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            if current:
                entries.append(current)
            current = {"path": value.strip(), "bare": False, "detached": False}
        elif key == "HEAD":
            current["head"] = value.strip()
        elif key == "branch":
            current["branch"] = value.strip()
        elif key == "bare":
            current["bare"] = True
        elif key == "detached":
            current["detached"] = True
    if current:
        entries.append(current)
    return entries


def parse_status(repo: Path, *, include_ignored: bool = False) -> dict[str, list[str]]:
    args = ["status", "--porcelain=v1", "-uall"]
    if include_ignored:
        args.append("--ignored=matching")
    proc = run_git(repo, *args)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git status failed")

    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []
    ignored: list[str] = []

    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        xy = line[:2]
        rel = line[3:].strip()
        if xy == "??":
            untracked.append(rel)
        elif xy == "!!":
            top = rel.split("/", 1)[0].rstrip("/")
            if top not in IGNORED_DEPENDENCY_NOISE:
                ignored.append(rel)
        else:
            if xy[0] not in (" ", "?"):
                staged.append(rel)
            if xy[1] not in (" ", "?"):
                unstaged.append(rel)

    return {
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "ignored": sorted(set(ignored)),
    }


def check_branch_integrated(repo: Path, base_ref: str) -> tuple[bool, str, str]:
    """Verify whether HEAD's changes are already present in base_ref.

    Handles both direct commit ancestry (merge/fast-forward) and squash/rebase
    merges (even when base_ref has also advanced with unrelated commits) via
    read-only 3-way `git merge-tree --write-tree`.
    """
    base_verify = run_git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    if base_verify.returncode != 0:
        return False, "missing_base", f"Base ref '{base_ref}' could not be resolved."

    ancestor = run_git(repo, "merge-base", "--is-ancestor", "HEAD", base_ref)
    if ancestor.returncode == 0:
        return True, "ancestor", f"HEAD is a direct commit ancestor of {base_ref}."

    base_tree_proc = run_git(repo, "rev-parse", f"{base_ref}^{{tree}}")
    base_tree = base_tree_proc.stdout.strip()
    merge_tree = run_git(repo, "merge-tree", "--write-tree", base_ref, "HEAD")
    if merge_tree.returncode == 0:
        merged_tree_oid = merge_tree.stdout.splitlines()[0].strip() if merge_tree.stdout.strip() else ""
        if merged_tree_oid and merged_tree_oid == base_tree:
            return (
                True,
                "squash_equivalent",
                f"3-way merge of HEAD onto {base_ref} adds zero net tree changes (squash/cherry-pick integrated).",
            )
        return (
            False,
            "unintegrated_changes",
            f"HEAD contains committed changes not yet present in {base_ref}.",
        )

    # Fallback for older Git (< 2.38) without `merge-tree --write-tree`.
    if "unknown option" in merge_tree.stderr.lower() or "usage: git merge-tree" in merge_tree.stderr.lower():
        direct_diff = run_git(repo, "diff", "--quiet", base_ref, "HEAD")
        if direct_diff.returncode == 0:
            return True, "tree_identical", f"HEAD tree is identical to {base_ref}."

    return (
        False,
        "conflicting_or_unmerged",
        f"HEAD diverges from {base_ref} with unintegrated or conflicting commits.",
    )


def inspect_checkout(repo: Path, base_ref: str) -> dict[str, Any]:
    top = run_git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise RuntimeError(top.stderr.strip() or f"{repo} is not a Git working tree")
    toplevel = Path(top.stdout.strip()).resolve()

    git_dir = Path(run_git(toplevel, "rev-parse", "--absolute-git-dir").stdout.strip()).resolve()
    common_dir = Path(run_git(toplevel, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()).resolve()
    is_linked_worktree = git_dir != common_dir

    branch = run_git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None
    head = run_git(toplevel, "rev-parse", "HEAD").stdout.strip()
    push_url_proc = run_git(toplevel, "remote", "get-url", "--push", "origin")
    push_url = push_url_proc.stdout.strip() if push_url_proc.returncode == 0 else None

    status = parse_status(toplevel, include_ignored=True)
    wt_proc = run_git(toplevel, "worktree", "list", "--porcelain")
    worktrees = parse_worktree_list(wt_proc.stdout) if wt_proc.returncode == 0 else []

    ahead: int | None = None
    behind: int | None = None
    counts = run_git(toplevel, "rev-list", "--left-right", "--count", f"{base_ref}...HEAD")
    if counts.returncode == 0:
        parts = counts.stdout.strip().split()
        if len(parts) == 2:
            behind, ahead = int(parts[0]), int(parts[1])

    return {
        "toplevel": str(toplevel),
        "branch": branch,
        "head": head,
        "is_linked_worktree": is_linked_worktree,
        "base_ref": base_ref,
        "ahead_of_base": ahead,
        "behind_base": behind,
        "origin_push_url": push_url,
        "dirty": bool(status["staged"] or status["unstaged"] or status["untracked"]),
        "staged": status["staged"],
        "unstaged": status["unstaged"],
        "untracked": status["untracked"],
        "ignored_entries": status["ignored"],
        "worktrees": worktrees,
    }


def cmd_preflight(args: argparse.Namespace) -> int:
    target = Path(args.path).resolve()
    try:
        report = inspect_checkout(target, args.base)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    report["ok"] = True
    print(json.dumps(report, indent=2))
    return 0


def cmd_check_cleanup(args: argparse.Namespace) -> int:
    target = Path(args.worktree).resolve()
    try:
        info = inspect_checkout(target, args.base)
    except Exception as exc:
        print(json.dumps({"ok": False, "safe_to_remove": False, "blockers": [str(exc)]}, indent=2))
        return 1

    blockers: list[str] = []
    if not info["is_linked_worktree"]:
        blockers.append("Target is the primary repository working tree, not a linked worktree.")
    if info["staged"]:
        blockers.append(f"Staged uncommitted changes present ({len(info['staged'])} file(s)).")
    if info["unstaged"]:
        blockers.append(f"Unstaged modifications present ({len(info['unstaged'])} file(s)).")
    if info["untracked"]:
        blockers.append(f"Untracked files present ({len(info['untracked'])} file(s)).")

    integrated, mode, detail = check_branch_integrated(Path(info["toplevel"]), args.base)
    if not integrated:
        blockers.append(detail)

    safe = len(blockers) == 0
    payload = {
        "ok": safe,
        "safe_to_remove": safe,
        "toplevel": info["toplevel"],
        "branch": info["branch"],
        "head": info["head"],
        "base_ref": args.base,
        "integration_mode": mode,
        "integration_detail": detail,
        "blockers": blockers,
        "ignored_entries": info["ignored_entries"],
    }
    print(json.dumps(payload, indent=2))
    return 0 if safe else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only Git worktree preflight and cleanup safety verifier."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    pre = sub.add_parser("preflight", help="Inspect working tree, worktrees, remote, and base divergence.")
    pre.add_argument("path", nargs="?", default=".", help="Repository or worktree directory (default: .)")
    pre.add_argument("--base", default="origin/main", help="Comparison base ref (default: origin/main)")
    pre.set_defaults(func=cmd_preflight)

    clean = sub.add_parser("check-cleanup", help="Verify a linked worktree is clean and integrated before removal.")
    clean.add_argument("worktree", help="Path to the linked worktree to verify")
    clean.add_argument("--base", default="origin/main", help="Target base ref where work must be integrated")
    clean.set_defaults(func=cmd_check_cleanup)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
