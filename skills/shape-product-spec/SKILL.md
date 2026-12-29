---
name: shape-product-spec
description: Resolve material product ambiguity or create/review a requested product spec. Do not add a specification phase to an already clear implementation request.
metadata:
  author: lin
  version: "0.1.0"
---

# Shape Product Spec

Turn underdefined product ideas, feature requests, screenshots, research notes, or business rules into a compact, decision-ready and execution-ready product spec—or audit an existing spec for contradictions and gaps—so stakeholders, designers, engineers, and agents can act without guessing.

Choose the smallest artifact shape (discovery brief, one-page feature definition, story map, prototype behavior spec, decision memo, review report, or execution pack) that makes the work executable without faking certainty or adding PRD ceremony. When constraints matter, explicitly distinguish the **clean-slate ideal**, the **best target under current constraints**, and the **minimum acceptable outcome** (including `defer` / `no-build`).

## Runtime Dependencies

Treat the environment as unknown and skip full preflights. Start with the task-specific artifact or script; handle missing runtimes/packages on demand by installing the minimal local dependency, using an equivalent check that preserves the review contract, or reporting the exact install command. Resolve `{baseDir}` to the directory containing the loaded `SKILL.md`.

## Route

Scale rigor to the unresolved risk—a bounded change may need only goal, scope, and observable acceptance, while preserving settled decisions unless new evidence conflicts:

1. **Identify job & risk surface**: classify whether the job is fuzzy discovery, PRD/feature definition, brownfield delta, prototype/UI behavior, high-stakes compliance/privacy/reversibility, narrow build slice, or contradiction audit.
2. **Frame objectives, constraints & options first**:
   - State actual objective, explicit non-goals, and minimum acceptable outcome.
   - Classify constraints separately: **hard**, **soft**, **legacy**, **resolvable**, and **unknown**.
   - Compare clean-slate, constrained/brownfield, minimum-acceptable, deferred, or no-build options whenever constraints materially shape the answer, then state the chosen target and accepted tradeoffs.
3. **Extract & separate evidence**: inventory actors, triggers, current alternatives, prior decisions, rejected options, metrics, contradictions, and evidence strength—keeping **evidence**, **assumptions**, and **open questions** strictly distinct.
4. **Separate definition from implementation**:
   - *Definition*: observable behavior, actors, rules, states, permissions, copy, acceptance criteria, and verification.
   - *Implementation*: frameworks, schemas, APIs, tables, or internal state machines—omit unless authoritative constraints require them, or label clearly as non-binding implementation suggestions.
5. **Ask bounded clarifications only when blocking**: ask at most **3** questions (`5` only for high-stakes or deeply ambiguous scope) when an uninferable choice materially alters scope, UX, compliance, acceptance criteria, or cost.
6. **Assign stable IDs when cross-referenced**: `OBJ-1`, `CON-1`, `OPT-1`, `TRD-1`, `EVD-1`, `DEC-1`, `ASM-1`, `FLOW-1`, `STORY-1`, `FR-1`, `NFR-1`, `BR-1`, `AC-1`, `SCREEN-1`, `OQ-1` (preserve existing IDs on edits).
7. **Verify mainline flow & run deterministic check**:
   - Confirm mainline flow covers trigger, entry state, visible states, user/system decisions, validations, settlement result, and empty/loading/error recovery, with testable acceptance criteria on every requirement/story.
   - For substantial Markdown specs, run `python3 {baseDir}/scripts/spec_check.py inspect product-spec.md --out report.json` (or state why inapplicable) to catch missing sections, duplicate IDs, placeholders, vague adjectives, and implementation leakage.

## References (Load Only What Applies)

- `references/workflow.md` — end-to-end intake, artifact shape selection, and mainline reconstruction.
- `references/constraints-and-options.md` — objective framing, 5-way constraint classification, clean-slate vs brownfield options, and tradeoff records.
- `references/definition-system.md` — artifact archetypes, rigor scaling, stable ID contracts, and source-of-truth rules.
- `references/discovery-and-evidence.md` — ambiguity scanning, research synthesis, hypotheses, and validation plans.
- `references/story-mapping.md` — backbone user journeys, vertical release slices, and edge-case expansion.
- `references/flows-and-states.md` — state-heavy journeys, EARS-style acceptance criteria, business rules, and failure recovery.
- `references/prototype-spec.md` — screenshot/mockup intake, screen inventories, UI copy, and interaction state coverage.
- `references/execution-context.md` — agent/engineer handoff slices without smuggling in unapproved design.
- `references/review-rubric.md` — contradiction audits, gap reviews, and rewrite discipline.

## Assets & Scripts

- `assets/templates/product-spec-template.md` — source-first Markdown spec template.
- `assets/schemas/product-spec-plan.schema.json` — compact pre-draft planning schema.
- `python3 {baseDir}/scripts/spec_check.py inspect <spec.md> --out <report.json>` — deterministic baseline lint for sections, stable IDs, acceptance criteria, placeholders, duplicate IDs, vague wording, and implementation-detail leakage.

## Quality Bar

- **No product theater**: omit filler personas, invented timelines, or vanity metrics that drive no decision.
- **No fake certainty or buried decisions**: surface decisions, tradeoffs, assumptions, non-goals, and open questions explicitly; never silently resolve conflicting sources or let old mockups override current written decisions.
- **No untestable adjectives**: replace "fast", "simple", "intuitive", or "robust" with observable acceptance criteria.
- **Complete UI/prototype logic**: specify states (empty/loading/error/disabled/result), validations, and exact user-facing copy in the requested product language, kept separate from internal assumptions.
