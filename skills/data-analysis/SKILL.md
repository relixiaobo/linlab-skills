---
name: data-analysis
description: Analyze an existing dataset or read-only database to answer a data question. Do not use for building pipelines, application code, or a workbook whose formulas/layout are the deliverable.
metadata:
  author: sider.ai
  version: "0.1.0"
---

# Data Analysis

Make data answers **trustworthy and auditable**: profile before trusting inputs, verify key numbers both by an independent computation path and against an external specification (`triangulate.py`), and leave reproducible queries, scripts, checks, and ledgers under `analysis_runs/<run_id>/` (logging judgment calls explicitly rather than overclaiming bit-identical judgment).

## Runtime Dependencies

Treat the environment as unknown and skip full preflights. Run the task-specific path first; handle missing packages/drivers on demand by installing the minimal dependency, switching to an equivalent tool that preserves the contract, or reporting the exact install command.

`requirements.txt` is tiered: core verification scripts (`profile_dataset.py`, `query_duckdb.py`, `check_join_fanout.py`, `triangulate.py`, `validate_findings.py`) need only `pandas` + `duckdb`. Presentation/connector extras are opt-in (`jinja2` for `build_report.py`, `vl-convert-python` for `render_chart.py`, `great-tables` + `polars` for `render_table.py`, `pyarrow`/`openpyxl` for Parquet/XLSX, `sqlalchemy` + driver for `query_database.py`). Prefer `uv run --no-project --with <pkg> python ...` or an isolated `python3 -m venv` (never `pip install --user` on PEP 668 systems).

## Start Here: Two Decisions, One Floor, One Display Flag

Keep the two decisions independent (a Quick check can still warrant a shareable report; a one-line high-stakes number still requires full verification—see `references/workflow.md` for expanded tier/disclosure guidance):

1. **Decision 1 — Effort Tier (scales with stakes)**:
   - **Quick** (open exploration / one quick stat): Profile -> answer directly in chat with the floor applied (no ledger, separate plan, or full recompute).
   - **Standard** (metric explanation, comparison, bounded investigation): Profile, light plan + Definition Contract, compute, one independent check per key number, concise summary.
   - **Rigorous** (revenue/finance reconciliation, A/B ship call, causal claim, external record): Full 7-step workflow, Definition Contract, findings ledger, computation + specification cross-checks, HTML report, and `references/review-checklist.md`.
2. **Decision 2 — Deliverable (scales with consumption, not stakes)**:
   - **Answer in chat**: single fact or iterative exploration.
   - **Chat + one chart/table**: render via `render_chart.py` / `render_table.py` when one visual lands the point.
   - **Self-contained HTML report (`build_report.py`)**: shared/revisited decision records or multi-finding analyses. **Shareable reports are HTML only** (do not produce an unrequested Markdown report unless the user explicitly asks for a `.md` file; `findings_ledger.tsv` and internal `profile.md` notes are working/audit artifacts). Default to the lightest form and offer the upgrade.
3. **The Floor (mandatory at every tier, including Quick)**:
   - State the load-bearing metric/filter definition inline (never a bare percentage).
   - Carry data-quality caveats surfaced by profiling (duplicates, zero-as-missing, NULL keys, partial periods).
   - Sanity-check magnitude and part-to-whole conservation before presenting any figure.
4. **Display Flag (`audience` at output time)**:
   - Lead with a plain-language answer and decision-relevant caveat; gloss technical terms (SRM, Simpson's paradox, fan-out) on first use.
   - Set `audience: "consumer"` (default: `<details>` machinery collapsed + trust summary) or `"analyst"` (expanded for audit). Never let friendly presentation skip underlying verification.

## Operating Rules

- Never present uncomputed numbers or guess table/column names, grain, filters, or windows. Settle Standard/Rigorous definitions in `assets/templates/definition_contract.yaml` (enumerating rejected readings; ask only when ambiguity moves the answer).
- Always profile on first touch; treat raw files and databases as strictly read-only; write outputs under `analysis_runs/<run_id>/`.
- Check row-count and join key fan-out (`check_join_fanout.py`) before trusting joined aggregates.
- Verify **specification**, not just math: independent recomputation still agrees on a wrong grain/filter, so triangulate against external totals/bounds (`triangulate.py`).
- Never claim causality from observational data without a valid design; suppress raw PII and tiny-`n` cells in user-facing output.

## Core Workflow (Standard / Rigorous)

1. **Discover** sources, database config, prior `analysis_context/` notes, and the decision at stake.
2. **Profile** every new dataset (`{baseDir}/scripts/profile_dataset.py`).
3. **Plan & lock definitions** with `assets/templates/analysis_plan.md` and `assets/templates/definition_contract.yaml`.
4. **Execute** via read-only DuckDB/SQL or Python, validating custom logic on samples first.
5. **Validate** both ways: independent second-path recomputation + specification checks via `{baseDir}/scripts/triangulate.py` (`references/specification-checks.md`).
6. **Record** durable findings (`claim`, `computation`, `evidence`, `verification`, `caveat`, `status`) in `assets/templates/findings_ledger.tsv` and check with `validate_findings.py`.
7. **Deliver** chat answer, visual, or self-contained HTML report (`build_report.py`), running `references/review-checklist.md` before finalizing.

## References (Load Only What Applies)

- **Core**: `references/workflow.md`, `references/data-access.md`, `references/sql-guardrails.md`, `references/specification-checks.md`, `references/review-checklist.md`.
- **Methods & safety**: `references/statistical-methods.md`, `references/root-cause.md`, `references/ab-testing.md`, `references/visualization.md`, `references/privacy.md`.
- **Domains** (read one before planning domain work, or write a local `domain_notes.md`): `references/domains/{business-analytics,product-growth,finance,healthcare,research-statistics}.md`.

## Bundled Scripts

Resolve `{baseDir}` to the directory containing the loaded `SKILL.md`:

- **Profile**: `python3 {baseDir}/scripts/profile_dataset.py data.csv --out analysis_runs/<run_id>/profile`
- **Local SQL (read-only DuckDB)**: `python3 {baseDir}/scripts/query_duckdb.py --file orders=orders.csv --sql "SELECT count(*) FROM orders"`
- **Database SQL (read-only `DATABASE_URL`)**: `python3 {baseDir}/scripts/query_database.py --sql "SELECT count(*) FROM orders"`
- **Join fan-out check**: `python3 {baseDir}/scripts/check_join_fanout.py --left orders=orders.csv --right lines=order_lines.csv --left-key order_id --right-key order_id`
- **Triangulate specification** (`reconcile|coverage|grain|window|magnitude|parts`; exits 1 on `[FLAG]`): `python3 {baseDir}/scripts/triangulate.py reconcile --data orders.csv --column amount --agg sum --expected 104700 --tol 0.01`
- **Chart (house-styled SVG/PNG/HTML; see `references/visualization-assets/charts.md`, never hand-write chart code)**: `python3 {baseDir}/scripts/render_chart.py --template time-trend --data series.csv --map x=date,y=revenue,series=channel --title "..." --subtitle "units · range · n" --out analysis_runs/<run_id>/charts/trend.svg`
- **Table (styled HTML slot; see `references/visualization-assets/tables.md`)**: `python3 {baseDir}/scripts/render_table.py --data metrics.csv --spec spec.json --title "..." --out analysis_runs/<run_id>/tables/guardrails.html`
- **Validate ledger**: `python3 {baseDir}/scripts/validate_findings.py analysis_runs/<run_id>/findings.tsv`
- **HTML report**: `python3 {baseDir}/scripts/build_report.py --context analysis_runs/<run_id>/report_context.json --out analysis_runs/<run_id>/report.html`

## Final Response Contract

State: (1) direct answer, (2) data scope & method, (3) key verified findings, (4) primary caveats, and (5) artifact paths (report, queries, scripts, charts, ledger). Summarize decision-relevant rows rather than dumping raw tables into chat.
