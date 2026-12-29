# Linlab Skills

Portable, domain-verified Agent Skills maintained by Linlab.

Each skill is a self-contained package (`SKILL.md` plus deterministic `scripts/`,
`references/`, and `assets/`) built for the open `.agents/skills/<name>`
directory convention across agents (Codex CLI, Claude Code, Moss, Antigravity,
Cursor, and other `SKILL.md`-compatible runtimes). Skills rely only on local
file access and standard Python/Node scripts—never on host-specific tools or UI
locks.

## Skills

- `code-delivery` - safe repository worktree isolation, root-cause implementation and verification, clean Git diffs/commits, explicit PR publication gates, and squash-aware worktree teardown.
- `code-review` - evidence-based PR, diff, and implementation review across the affected behavior and relevant existing code.
- `data-analysis` - trustworthy analysis of files, tables, metrics, experiments, and trends.
- `document` - source-first professional documents, DOCX/Word workflows, comments, redlines, and reader tests.
- `pdf` - PDF-native inspection, extraction, page operations, rendering, OCR/form/redaction guidance, and QA.
- `presentation` - one HTML-canonical Studio with narrative archetypes, executable themes, content-fit layouts, and verified exports, plus surgical OOXML editing for precise PPTX changes.
- `feed-processing` - portable RSS/Atom/JSON Feed/OPML subscription processing into validated feed-content packs.
- `shape-product-spec` - shapes product ideas, features, and business rules into decision-ready and execution-ready specs with goals, constraints, options, flows, acceptance criteria, and review audits.
- `spreadsheet` - source-first spreadsheet workbooks, XLSX/CSV inspection, formulas, validation, and workbook QA.
- `video-studio` - manifest-driven local video editing, rendering, packaging, and QA.

See `PORTFOLIO.md` for each skill's status, boundary, source of truth, and next
action.

Archived skills are kept under `archive/` for reference and are not installed.

## Install (Selective by Need)

Install only the specific skill(s) matching your active workflows so your
agent's per-turn Skill catalog stays focused and lean:

```sh
mkdir -p ~/.agents/skills
# Symlink (or cp -R) only the skills you actually use:
ln -s "$PWD/skills/code-review" ~/.agents/skills/code-review
ln -s "$PWD/skills/pdf" ~/.agents/skills/pdf
```

For repository-scoped workflows, link or copy a single skill into
`<repo>/.agents/skills/<skill-name>` instead. Avoid symlinking the entire
`skills/*` catalog unless you are running full-portfolio evaluations.

## Validate

Create the repository environment and install its declared dependencies:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tests/requirements.txt
```

The full gate also requires Node.js, FFmpeg/FFprobe, and Poppler tools on
`PATH`.

Run the deterministic repository gate, or validate one Agent evaluation suite
in isolation:

```sh
.venv/bin/python tests/run_all.py
.venv/bin/python evals/runners/evalctl.py validate \
  --suite evals/suites/representative-ab.json
```

See `evals/README.md` for isolated baseline, Skill-enabled, and ablation runs.
Agent evaluation cases are grouped by user job under `evals/cases/`, never by
the Skill under test. Deterministic checks and their fixtures live under
`tests/`.
See `evals/VALIDATION_MATRIX.md` for the current validation level and limits for
each skill.

## Repository Structure

Each skill folder is intentionally self-contained and should contain only runtime
skill resources: `SKILL.md`, optional `agents/`, `references/`, `scripts/`, and
`assets/`.

Repository-level Agent experiments live under `evals/`; deterministic tests
live under `tests/`; portfolio decisions live in `PORTFOLIO.md`. Generated raw
runs live under the ignored `results/` directory, while reviewed summaries may
be committed under `reports/`.
