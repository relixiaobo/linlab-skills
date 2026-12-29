---
name: code-delivery
description: >-
  Implement, debug, verify, and ship repository changes safely: isolate dirty-tree or concurrent work in linked Git worktrees, run root-cause tests and isolated live UI checks, inspect clean diffs, and perform explicitly authorized commits, pushes, PRs, and worktree cleanup. Do not use for read-only code reviews without authorized fixes or pre-build product specifications.
metadata:
  author: lin
  version: "0.1.0"
---

# Code Delivery

Deliver working repository changes from isolation through verification, clean commits, authorized publication, and safe worktree teardown.

Always read and follow the target repository's own instructions (`AGENTS.md`, `CONTRIBUTING.md`, `package.json`, `Makefile`, CI workflows) first for worktree paths, branch naming, and check suites; apply the rules below as the operational floor whenever the repository does not specify otherwise.

## 1. Worktree and Branch Isolation

- **Inspect before mutating**: check live checkout state (`python3 {baseDir}/scripts/git_hygiene.py preflight <repo> --base origin/main`, or `git status --short`, current branch, and `git worktree list`) before editing files or switching branches.
- **Linked worktree over in-place mutation**: whenever the primary checkout has uncommitted changes, multiple tasks/agents share the repository, or project rules require isolation, create a dedicated branch and linked worktree from the target baseline (`git fetch origin && git worktree add --no-track -b <branch> <worktree-path> origin/main`).
- **Strict isolation boundaries**:
  - Never run `git stash`, `git checkout`/`git switch` in a dirty shared checkout, or `git reset --hard` to clear someone else's state.
  - Never pass `--force` to bypass Git's one-worktree-per-branch lock, and never touch foreign worktrees, stashes, or branches.
  - Keep dependencies and build outputs (`node_modules`, `.venv`, `out`, `dist`) self-contained per worktree—never symlink dependencies across worktrees.
  - Pass explicit working directories (`cwd` / `git -C <path>`) rather than relying on stateful shell `cd` assumptions, and place disposable scratch logs/scripts in `$TMPDIR` or gitignored scratch folders.

## 2. Implementation and Verification Integrity

- **Fix root causes**: diagnose failures at their source. Never weaken assertions, widen tolerances without domain justification, skip/delete failing tests, or mask deterministic bugs with retries.
- **Run native gates**: execute the targeted typecheck, unit, integration, lint, and guard commands covering the changed behavior and affected callers. Disclose any unexecuted checks or pre-existing baseline failures honestly.
- **Isolated live UI & service verification**:
  - For visible web, desktop, or HTML UI changes, render and inspect the live surface (ephemeral dev/preview server + browser DOM/screenshot inspection) in applicable themes/states before declaring completion.
  - Bind ephemeral free ports and isolated temporary data directories—never point dev servers, migrations, or automated tests at live production `userData` or user databases.

## 3. Clean Diffs, Commits, and Explicit Publication Authority

- **Diff hygiene**: inspect both unstaged and staged diffs using `git diff --no-ext-diff --no-textconv` (and `--cached`) so external diff drivers cannot obscure patches. Quote literal pathspecs (`-- ':(literal)path/with[chars].ts'`) whenever user file paths contain glob metacharacters.
- **Focused commits**: stage only files belonging to the authorized task, allow repository hooks and commit signing to run (never pass `--no-verify` unless explicitly instructed), write clear commit messages matching repository conventions, and verify with `git show --stat`.
- **Explicit publication gate**:
  - Requests to implement, fix, review, or commit code **do not** authorize `git push`, `gh pr create`, `gh pr merge`, tag/release publication, or history rewrites (`--force` / `--force-with-lease`). Execute remote mutations only when explicitly requested.
  - Before pushing or creating a PR: confirm the remote push URL (`git remote get-url --push origin`) and commit range (`<base>..HEAD`), push an explicit refspec (`git push origin HEAD:refs/heads/<branch>`), check `gh pr list --repo <owner/repo> --state all --head <branch>` to prevent duplicate PRs, and pass explicit `--repo`, `--head`, `--base`, `--title`, and `--body-file` flags to `gh pr create`.
  - If a network or `gh` mutation is interrupted, reconcile live Git/GitHub state (`git ls-remote`, `gh pr list`) before retrying.

## 4. Safe Worktree and Branch Teardown

- Keep a task worktree alive while its PR is open or under review.
- Before running `git worktree remove <path>` or `git branch -D <branch>` after a squash/merge (never use `rm -rf` or `git worktree remove --force` to bypass Git's safety refusal):
  1. Run `python3 {baseDir}/scripts/git_hygiene.py check-cleanup <worktree-path> --base origin/main` (after `git fetch origin`).
  2. Confirm `safe_to_remove` is `true` (zero staged, unstaged, or untracked files, and all commits proven integrated either by ancestry or attribute-isolated 3-way squash-merge tree equivalence against `<base>`; note that if `<base>` subsequently modified or reverted overlapping lines, 3-way verification conservatively blocks so you can verify against PR merge records first).
  3. Check reported `ignored_entries` and copy out any required verification evidence (screenshots, benchmark reports, logs) before removing the worktree.

## Bundled Script

Resolve `{baseDir}` to the directory containing the loaded `SKILL.md`:

- **Preflight repository / worktree state** (read-only JSON report of checkout root, linked worktree status, dirty/untracked counts, active worktrees, push remote, and ahead/behind vs base):
  `python3 {baseDir}/scripts/git_hygiene.py preflight [<path>] --base origin/main`
- **Verify worktree cleanup safety** (exits `0` only when target is a linked worktree root, working tree is clean, and branch changes are integrated into `--base`, including squash merges; exits `1` with concrete blockers otherwise, and lists non-dependency ignored artifacts):
  `python3 {baseDir}/scripts/git_hygiene.py check-cleanup <worktree-path> --base origin/main`
