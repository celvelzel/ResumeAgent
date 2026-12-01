# Implementation ledger

> Historical record of the 2026-09-22 and 2026-09-23 implementation rounds, kept as an
> audit trail. Current architecture, rule ownership, task state and verification results
> live in [docs/architecture/](docs/architecture/):
> [IMPLEMENTATION_PLAN.md](docs/architecture/IMPLEMENTATION_PLAN.md),
> [DECISIONS.md](docs/architecture/DECISIONS.md), [BACKLOG.md](docs/architecture/BACKLOG.md),
> [PROGRESS.md](docs/architecture/PROGRESS.md) and [CI.md](docs/architecture/CI.md).

## Scope and baseline

Implement the supplied Multi-Agent Implementation Protocol in `C:\Develop\canvas\ResumeAgent`.
Both supplied attachments contain the same protocol. Initial inspection: empty directory, no Git metadata, no candidate data.
No global configuration, authentication, provider settings, or real resumes will be changed.

## Dependency graph and status

1. Initialization: complete; coordinator owns this ledger and final acceptance.
2. Environment scout + upstream scout: complete; coordinator checked installed CLI 0.154.0, official agent/skill documentation and both pinned MIT notices.
3. Architecture manifest: approved in `IMPLEMENTATION_MANIFEST.md` after reconciling both reports.
4. Implementation: initial version complete; one implementation worker remains sole broad writer.
5. Independent static verification: PASS after two repair rounds; coordinator reproduced static validator PASS and installed CLI config-load success.
6. Repair loop: two substantive rounds and final audit cleanup completed, including attribution, fixture fidelity, canonical routing, schema constraints, exact-content review binding and practical documentation.
7. Fixture behavioral smoke tests A–E plus supported positive control: PASS in blind instruction-level model trial; separate reviewer independently confirmed corrected outcomes.
8. Final independent audit: PASS, including explicit absent JD title and validation prerequisites/labels.
9. Final acceptance and report: complete; results and limitations recorded in `VALIDATION_REPORT.md`. Coordinator reran static validator and all six skill validators successfully.

## Acceptance

Three canonical custom agents and six canonical skills; compatible project configuration;
resolvable references and schemas; documented invocation; retained upstream attribution;
no unsupported candidate technologies or metrics; explicit confirmation boundary;
independent review gates finalization. Priority: TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS.

## 2026-09-23 — Private workspace migration

Migrated normal local candidate/JD/output storage from the prior repository-external recommendation to a repository-local, Git-ignored private workspace. Explicit external paths remain supported and take precedence when supplied.

- Added the ignored local structure under workspace/ without creating or importing a candidate experience library.
- Added tracked, explicitly synthetic examples under workspace.example/.
- Updated AGENTS.md, README.md, the resume-pipeline Skill, profile guidance, and job-description guidance with path precedence, default output, source immutability, and privacy boundaries.
- Extended tests/validate.py and tests/README.md with static workspace checks and documented behavior cases F–J.
- Preserved all six Skills, all three custom agents, schemas, evidence classes, content-hash review invalidation, truthfulness rules, explicit Multi-Agent authorization, and the existing validation architecture.
- No candidate files were copied, rewritten, or staged. No commit was created.

Old preferred model: repository-external candidate inputs and outputs.
New preferred model: repository-local, Git-ignored workspace/, with explicit external paths still available.

Privacy limitation: .gitignore helps prevent accidental Git tracking. It does not prevent local process access, manual copying, ZIP/archive inclusion, backup software, or cloud-sync software.

## 2026-09-23 — Experience Refinement Mode

- Added `EXPERIENCE_REFINEMENT` alongside the existing `JOB_TAILORING` route in the sole workflow Skill.
- Added a focused refinement reference, retaining main-thread discovery and the explicit Multi-Agent authorization gate.
- Extended the existing evidence mapper and reviewer for the separate refinement status model; retained three agents and six Skills.
- Added the refined-experience schema and a compatible review-report extension binding `experience_id` and `experience_content_sha256` while preserving legacy Job Tailoring fields.
- Added synthetic behavior contracts K–S and extended static validation for schema, evidence references/statuses, hash invalidation, mode separation, and output routing.
- Added README and permanent AGENTS rules for no-JD refinement and the dedicated output root.
- No candidate source files were read or modified; no real refinement was performed. Validation results are recorded in `VALIDATION_REPORT.md` after execution.

## 2026-09-23 — Unified Natural-Language Pipeline

- Previous model: users selected explicit workflow modes and separately requested persistence. New model: one `$resume-pipeline` entry point → natural-language intent inference → internal workflow routing → automatic persistence after review and safety gates.
- Replaced user-facing workflow selection with natural-language intent routing from the single `$resume-pipeline` entry point. Internal intent labels remain implementation details.
- Kept Job Tailoring behavior and the no-JD experience-improvement workflow; advanced natural-language constraints and the explicit Multi-Agent authorization gate remain available.
- Defined automatic persistence of reviewed experience assets, with a sibling review receipt, exact content-hash binding, source provenance, no blocking confirmation, and no CRITICAL finding gates.
- Updated default candidate retrieval to check valid refined assets before raw library, resumes, projects, and other relevant candidate evidence; raw-source conflicts require confirmation and prior confirmed facts are reused.
- Extended the existing refined-experience and review-report schemas; no new schemas, Skills, agents, databases, or runtime framework were added.
- Added synthetic behavior contracts T–AA and strengthened static validation for provenance, review receipts, persistence gates, intent routing, and non-repeated confirmations.
- Rewrote README user guidance around two natural-language examples and updated AGENTS.md rules. No real refinement or tailored resume was produced; private source files were not read.
- Single-agent implementation followed the repository's explicit authorization gate. Validation status is recorded in `VALIDATION_REPORT.md` after execution.
