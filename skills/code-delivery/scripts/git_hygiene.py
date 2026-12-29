#!/usr/bin/env python3
"""Read-only Git worktree preflight and squash-aware cleanup safety checker."""

from __future__ import annotations

import argparse
import json
import os
import re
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


def run_git(
    repo: Path,
    *args: str,
    global_args: tuple[str, ...] = (),
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["git", "--no-optional-locks", *global_args, "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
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


def _is_dependency_noise(rel_path: str) -> bool:
    cleaned = rel_path.rstrip("/")
    if not cleaned:
        return False
    return any(part in IGNORED_DEPENDENCY_NOISE for part in Path(cleaned).parts)


def parse_status(repo: Path, *, include_ignored: bool = False) -> dict[str, list[str]]:
    args = ["status", "--porcelain=v1", "-z", "-uall"]
    if include_ignored:
        args.append("--ignored=matching")
    proc = run_git(repo, *args)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git status failed")

    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []
    ignored: list[str] = []

    tokens = proc.stdout.split("\0")
    idx = 0
    total = len(tokens)
    while idx < total:
        entry = tokens[idx]
        idx += 1
        if len(entry) < 4:
            continue
        xy = entry[:2]
        rel = entry[3:]
        # In `-z` format, renames/copies emit `XY new_path\0orig_path\0`.
        if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
            if idx < total:
                idx += 1
        if xy == "??":
            untracked.append(rel)
        elif xy == "!!":
            if not _is_dependency_noise(rel):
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


def resolve_git_dirs(toplevel: Path) -> tuple[Path, Path]:
    git_dir_proc = run_git(toplevel, "rev-parse", "--git-dir")
    common_dir_proc = run_git(toplevel, "rev-parse", "--git-common-dir")
    raw_git = git_dir_proc.stdout.strip()
    raw_common = common_dir_proc.stdout.strip()
    if (
        git_dir_proc.returncode != 0
        or common_dir_proc.returncode != 0
        or not raw_git
        or not raw_common
        or "\n" in raw_git
        or "\n" in raw_common
    ):
        raise RuntimeError("Failed to resolve Git metadata directories.")
    return (toplevel / raw_git).resolve(), (toplevel / raw_common).resolve()


def _has_local_info_merge_attributes(git_dir: Path, common_dir: Path) -> bool:
    pattern = re.compile(r"(?:^|\s)-?merge(?:=|\s|$)")
    for candidate in {git_dir / "info" / "attributes", common_dir / "info" / "attributes"}:
        if not candidate.is_file():
            continue
        for raw_line in candidate.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if pattern.search(line):
                return True
    return False


def _repo_has_tracked_merge_attributes(repo: Path, *refs: str) -> bool:
    pattern = re.compile(r"(?:^|\s)-?merge(?:=|\s|$)")
    for ref in refs:
        ls_proc = run_git(repo, "ls-tree", "-r", "-z", "--name-only", ref)
        if ls_proc.returncode != 0:
            return True
        for rel in ls_proc.stdout.split("\0"):
            if Path(rel).name != ".gitattributes":
                continue
            blob = run_git(repo, "show", f"{ref}:{rel}")
            if blob.returncode != 0:
                return True
            for raw_line in blob.stdout.splitlines():
                line = raw_line.strip()
                if line and not line.startswith("#") and pattern.search(line):
                    return True
    return False


def check_branch_integrated(
    repo: Path,
    base_ref: str,
    *,
    git_dir: Path,
    common_dir: Path,
) -> tuple[bool, str, str]:
    """Verify whether HEAD's changes are already present in base_ref.

    Handles both direct commit ancestry (merge/fast-forward) and squash/rebase
    merges via attribute-isolated read-only 3-way `git merge-tree --write-tree`.
    """
    head_verify = run_git(repo, "rev-parse", "--verify", "HEAD^{commit}")
    if head_verify.returncode != 0:
        return False, "unborn_head", "HEAD has no commits (unborn branch)."

    base_verify = run_git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    if base_verify.returncode != 0:
        return False, "missing_base", f"Base ref '{base_ref}' could not be resolved."

    ancestor = run_git(repo, "merge-base", "--is-ancestor", "HEAD", base_ref)
    if ancestor.returncode == 0:
        return True, "ancestor", f"HEAD is a direct commit ancestor of {base_ref}."

    # Guard against non-ancestor empty/reverted branches (`HEAD^{tree} == merge_base^{tree}`):
    # do not mislabel `--allow-empty` or self-reverted branches as squash-merged.
    mb_proc = run_git(repo, "merge-base", base_ref, "HEAD")
    head_tree_proc = run_git(repo, "rev-parse", "HEAD^{tree}")
    if mb_proc.returncode == 0 and head_tree_proc.returncode == 0:
        mb_commit = mb_proc.stdout.strip()
        mb_tree_proc = run_git(repo, "rev-parse", f"{mb_commit}^{{tree}}")
        if mb_tree_proc.returncode == 0 and mb_tree_proc.stdout.strip() == head_tree_proc.stdout.strip():
            return (
                False,
                "no_tree_delta_from_base",
                f"HEAD is not an ancestor of {base_ref} and has zero tree delta from merge-base (e.g. empty or self-reverted commits); verify manually before deleting.",
            )

    if _has_local_info_merge_attributes(git_dir, common_dir):
        return (
            False,
            "custom_info_attributes",
            "Repository info/attributes defines merge rules; refusing automatic squash-equivalence check.",
        )

    base_tree_proc = run_git(repo, "rev-parse", f"{base_ref}^{{tree}}")
    base_tree = base_tree_proc.stdout.strip()

    # Isolate 3-way merge from `.gitattributes` (`merge=union`, `merge=ours`, or
    # custom merge drivers) by pointing `--attr-source` at Git's empty tree OID.
    empty_tree_proc = run_git(repo, "hash-object", "-t", "tree", os.devnull)
    empty_tree = empty_tree_proc.stdout.strip() if empty_tree_proc.returncode == 0 else ""

    attr_env = {"GIT_ATTR_NOSYSTEM": "1"}
    global_no_attr = (
        *(("--attr-source=" + empty_tree,) if empty_tree else ()),
        "-c",
        "core.attributesFile=" + os.devnull,
    )
    merge_tree = run_git(
        repo,
        "merge-tree",
        "--write-tree",
        base_ref,
        "HEAD",
        global_args=global_no_attr,
        extra_env=attr_env,
    )

    # Fallback for Git 2.38/2.39 where global `--attr-source` may not exist yet.
    if merge_tree.returncode != 0 and "unknown option: --attr-source" in merge_tree.stderr.lower():
        if _repo_has_tracked_merge_attributes(repo, base_ref, "HEAD"):
            return (
                False,
                "custom_gitattributes",
                "Tracked .gitattributes defines merge rules and Git lacks --attr-source; refusing automatic squash-equivalence check.",
            )
        merge_tree = run_git(
            repo,
            "merge-tree",
            "--write-tree",
            base_ref,
            "HEAD",
            global_args=("-c", "core.attributesFile=" + os.devnull),
            extra_env=attr_env,
        )

    if merge_tree.returncode == 0:
        merged_tree_oid = merge_tree.stdout.splitlines()[0].strip() if merge_tree.stdout.strip() else ""
        if merged_tree_oid and merged_tree_oid == base_tree:
            return (
                True,
                "squash_equivalent",
                f"Attribute-isolated 3-way merge of HEAD onto {base_ref} adds zero net tree changes (squash/cherry-pick integrated).",
            )
        return (
            False,
            "unintegrated_changes",
            f"HEAD contains committed changes not present in {base_ref} (or {base_ref} later reverted overlapping lines).",
        )

    # Fallback for older Git (< 2.38) without `merge-tree --write-tree`.
    stderr_lower = merge_tree.stderr.lower()
    if "--write-tree" in stderr_lower or "unknown option" in stderr_lower or "usage: git merge-tree" in stderr_lower:
        direct_diff = run_git(repo, "diff", "--quiet", base_ref, "HEAD")
        if direct_diff.returncode == 0:
            return True, "tree_identical", f"HEAD tree is identical to {base_ref}."

    return (
        False,
        "conflicting_or_unmerged",
        f"HEAD diverges from {base_ref} with unintegrated or overlapping post-merge changes; verify PR merge state manually.",
    )


def inspect_checkout(repo: Path, base_ref: str) -> dict[str, Any]:
    top = run_git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not top.stdout.strip():
        raise RuntimeError(top.stderr.strip() or f"{repo} is not a Git working tree")
    toplevel = Path(top.stdout.strip()).resolve()
    git_dir, common_dir = resolve_git_dirs(toplevel)
    is_linked_worktree = git_dir != common_dir

    branch_proc = run_git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 and branch_proc.stdout.strip() else None
    head_proc = run_git(toplevel, "rev-parse", "--verify", "HEAD^{commit}")
    head = head_proc.stdout.strip() if head_proc.returncode == 0 and head_proc.stdout.strip() else None
    push_url_proc = run_git(toplevel, "remote", "get-url", "--push", "origin")
    push_url = push_url_proc.stdout.strip() if push_url_proc.returncode == 0 else None

    status = parse_status(toplevel, include_ignored=True)
    wt_proc = run_git(toplevel, "worktree", "list", "--porcelain")
    worktrees = parse_worktree_list(wt_proc.stdout) if wt_proc.returncode == 0 else []

    ahead: int | None = None
    behind: int | None = None
    if head is not None:
        counts = run_git(toplevel, "rev-list", "--left-right", "--count", f"{base_ref}...HEAD")
        if counts.returncode == 0:
            parts = counts.stdout.strip().split()
            if len(parts) == 2:
                behind, ahead = int(parts[0]), int(parts[1])

    return {
        "toplevel": str(toplevel),
        "git_dir": str(git_dir),
        "common_dir": str(common_dir),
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
    report.pop("git_dir", None)
    report.pop("common_dir", None)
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

    toplevel = Path(info["toplevel"]).resolve()
    blockers: list[str] = []
    if target != toplevel:
        blockers.append(f"Target '{target}' is not a worktree root (enclosing toplevel is '{toplevel}').")
    if not info["is_linked_worktree"]:
        blockers.append("Target is the primary repository working tree, not a linked worktree.")
    if info["staged"]:
        blockers.append(f"Staged uncommitted changes present ({len(info['staged'])} file(s)).")
    if info["unstaged"]:
        blockers.append(f"Unstaged modifications present ({len(info['unstaged'])} file(s)).")
    if info["untracked"]:
        blockers.append(f"Untracked files present ({len(info['untracked'])} file(s)).")

    integrated, mode, detail = check_branch_integrated(
        toplevel,
        args.base,
        git_dir=Path(info["git_dir"]),
        common_dir=Path(info["common_dir"]),
    )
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
    clean.add_argument("worktree", help="Path to the linked worktree root to verify")
    clean.add_argument("--base", default="origin/main", help="Target base ref where work must be integrated")
    clean.set_defaults(func=cmd_check_cleanup)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
