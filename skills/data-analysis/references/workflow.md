# Workflow

Use this lifecycle for most data analysis work. It combines broad analyst SOPs, MAGIC-style phase gates, and verification-loop discipline.

## Decisions, Floor, and Disclosure

Two independent task decisions plus one display setting govern execution:

1. **Effort Tier (stakes — what decision feeds on this?)**:
   - **Quick**: single file or quick figure ("profile this CSV", "average X"). Collapse to Profile -> direct chat answer with the floor applied (no ledger, no HTML report, no separate plan).
   - **Standard**: metric explanation, comparison, or bounded investigation. Profile, light plan + Definition Contract, compute, one independent verification per key number, concise findings summary.
   - **Rigorous**: finance/revenue reconciliation, experiment ship calls, causal claims, or external decision records. Full 6-phase lifecycle with Definition Contract, findings ledger, computation + specification cross-checks, rendered HTML report, and review checklist.
2. **Deliverable (consumption — who reads it and will it outlive chat?)**:
   - **Answer in chat**: single fact or iterative exploration.
   - **Chat + one chart/table**: quick visual via `render_chart.py` / `render_table.py` without wrapping in a report.
   - **Self-contained HTML report (`build_report.py`)**: shared/revisited decision records or multi-finding analyses. Shareable reports are **HTML only** (do not produce an unrequested Markdown report unless the user explicitly asks for a `.md` file; `findings_ledger.tsv` and internal working notes like `profile.md` are working/audit files, not shareable reports). Default to the lightest form that serves the reader and offer the upgrade.
3. **Floor (holds at every tier, including Quick)**:
   - State the load-bearing metric/filter definition inline.
   - Carry data-quality caveats surfaced during profiling (duplicates, NULL keys, zero-as-missing, partial windows).
   - Sanity-check magnitude/parts before showing any ratio or figure.
4. **Disclosure (`audience` display flag at output time)**:
   - Lead with a plain-language answer and top caveat; gloss jargon (SRM, fan-out, Simpson's paradox) on first mention.
   - Keep full methodology, verification detail, and ledger in progressive/collapsible `<details>` layers (`audience: "consumer"` collapses machinery by default; `audience: "analyst"` expands for audit) without ever skipping the underlying verification work.

## Phase 1: Discover

- Identify data sources, file formats, database connections, prior reports, and business context.
- Determine the decision the analysis should support.
- Clarify only genuinely ambiguous fields: metric definition, date range, grain, population, treatment/control, or output format.
- Check for an optional `analysis_context/` directory — durable, cross-run notes a
  prior analysis may have left (distinct from per-run `analysis_runs/<run_id>/`
  artifacts). If present, read it before planning; never assume it exists:
  - `LEARNINGS.md` — findings worth carrying forward.
  - `METRICS.md` — confirmed metric definitions (see `assets/templates/metric_definition.yaml`).
  - `SCHEMA_NOTES.md` — table/column meanings discovered earlier.
  - `GOTCHAS.md` — data-quality traps to avoid repeating.

## Phase 2: Profile

Always profile before cleaning or modeling.

Minimum profile:

- Row count and column count.
- Data types.
- Sample rows.
- Missingness.
- Numeric ranges and outliers.
- Categorical cardinality.
- Date range and timezone clues.
- Duplicate rows and likely key duplicates.
- PII-like columns.

Use `scripts/profile_dataset.py` for files when possible.

## Phase 3: Plan

Write or mentally fill `assets/templates/analysis_plan.md`.

The plan must define:

- Question.
- Unit of analysis / grain.
- Metrics and definitions.
- Filters and date windows.
- Method.
- Validation checks.
- Privacy constraints.
- Output artifacts.

Keep simple tasks light, but do not skip planning for multi-step work.

For Standard/Rigorous work, settle the metric, grain, filters, window, and population in a **Definition Contract** (`assets/templates/definition_contract.yaml`) before executing: enumerate the readings you rejected, and confirm only the ambiguities that would move the answer. See `references/specification-checks.md`.

## Phase 4: Execute

- Prefer SQL for filtering, joining, and aggregation.
- Prefer Python for profiling, statistical analysis, charts, and custom checks.
- Save queries and scripts under `analysis_runs/<run_id>/queries/` and `analysis_runs/<run_id>/scripts/`.
- Save expensive or irreversible intermediate states as checkpoints.
- Test custom code on a sample before applying to a large dataset.

## Phase 5: Validate

Validation has two independent jobs. Do both for an important finding:

**Computation** — did I compute the number correctly? (catches implementation bugs)

- Independent recomputation (e.g. DuckDB and pandas agree).
- Alternate aggregation path.
- Row-count/key-count sanity check.

**Specification** — is it the right number for the question? (catches "right answer to the wrong question"; recomputation can't, because it agrees with itself on a wrong definition/grain/filter). Run `scripts/triangulate.py` against an independent reference:

- `reconcile` to a known/trusted total; `coverage` vs the expected universe.
- `grain` (one row = one unit), `window` (date range), `magnitude` (Fermi order-of-magnitude), `parts` (a breakdown sums to the whole).
- Sensitivity check against filters, outliers, or missingness.

Record validation in the findings ledger.

## Phase 6: Deliver

Deliver a concise answer plus artifact paths.

A report should include:

- Question.
- Data scope.
- Method.
- Findings.
- Verification.
- Caveats.
- Reproducibility paths.

## Finding Ledger Contract

Each durable finding should have:

| Field | Meaning |
| --- | --- |
| `id` | Stable finding id, e.g. `F001` |
| `claim` | One-sentence finding |
| `computation` | SQL/script path or command |
| `evidence` | Key numbers, row counts, filters, dates |
| `verification` | Independent check or sanity check |
| `caveat` | Limitation or what the finding cannot prove |
| `status` | `verified`, `refuted`, or `needs_followup` |

