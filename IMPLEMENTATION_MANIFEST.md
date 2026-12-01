# Approved implementation manifest

> Historical record of the 2026-09-22 and 2026-09-23 implementation rounds. The file
> inventory and the statements below describe the state at that time and are kept as an
> audit trail, not as a description of the current tree. The current architecture, rule
> ownership, task state and verification results live in [docs/architecture/](docs/architecture/):
> [IMPLEMENTATION_PLAN.md](docs/architecture/IMPLEMENTATION_PLAN.md),
> [DECISIONS.md](docs/architecture/DECISIONS.md), [BACKLOG.md](docs/architecture/BACKLOG.md),
> [PROGRESS.md](docs/architecture/PROGRESS.md) and [CI.md](docs/architecture/CI.md).

## Architecture

An instruction-driven Codex workspace, not a separate app. The main thread owns candidate interaction and all output writes. `resume-pipeline` is the sole workflow orchestrator. Runtime delegation requires explicit authorization for that task. Specialist skills never spawn agents. Candidate source files are immutable inputs; templates contain no candidate data.

Workflow has two modes. `JOB_TAILORING`: JD analysis + evidence retrieval (parallel when authorized) → matching → main-thread discovery → tailoring → bullet optimization → quantification → technical optimization → ATS check → independent review → finalization. `EXPERIENCE_REFINEMENT`: locate a requested experience → extract verified evidence → main-thread discovery questions → reusable bullets → metric validation → technical optimization → optional authorized independent review → refinement artifacts. No-JD refinement does not run JD analysis or imaginary ATS matching. Missing authorization or unavailable reviewer permits drafts but never a falsely labeled independent approval.

## Exact planned paths and ownership

Coordinator: `IMPLEMENTATION_LEDGER.md`, `IMPLEMENTATION_MANIFEST.md`, `VALIDATION_REPORT.md`.

Sole implementation worker:
- `AGENTS.md`, `README.md`, `THIRD_PARTY_NOTICES.md`, `.gitignore`
- `.codex/config.toml`
- `.codex/agents/jd_researcher.toml`
- `.codex/agents/evidence_mapper.toml`
- `.codex/agents/resume_reviewer.toml`
- `.agents/skills/resume-pipeline/SKILL.md`
- `.agents/skills/resume-pipeline/references/experience-refinement.md`
- `.agents/skills/resume-pipeline/references/evidence-contract.md`
- `.agents/skills/resume-pipeline/references/discovery.md`
- `.agents/skills/resume-tailoring/SKILL.md`
- `.agents/skills/resume-bullet-writer/SKILL.md`
- `.agents/skills/resume-quantifier/SKILL.md`
- `.agents/skills/tech-resume-optimizer/SKILL.md`
- `.agents/skills/resume-ats-optimizer/SKILL.md`
- `schemas/jd-analysis.schema.json`
- `schemas/evidence-map.schema.json`
- `schemas/resume-draft.schema.json`
- `schemas/review-report.schema.json`
- `schemas/refined-experience.schema.json`
- `profile/README.md`, `profile/evidence.template.json`
- `jobs/README.md`
- `tests/README.md`, `tests/validate.py`
- `tests/fixtures/unsupported-technology.json`
- `tests/fixtures/missing-metric.json`
- `tests/fixtures/fabricated-metric.json`
- `tests/fixtures/confirmation-boundary.json`
- `tests/fixtures/ats-safety.json`
- `tests/fixtures/experience-refinement-cases.json`

Any additional file requires a concrete reason recorded in the implementation report; avoid framework expansion.

## Compatibility decisions

Installed Codex CLI 0.154.0; use explicit `[agents.<canonical_name>]` description/config_file registration in project config, pointing to `agents/<canonical_name>.toml`. Role files include name, description, developer_instructions, sandbox_mode = read-only, and agents.enabled = false. No global changes, provider/auth overrides, or project model overrides. Keep global concurrency defaults. Validate TOML and actual installed CLI strict parsing. Canonical roles inherit user model preferences. Skills use standard YAML name/description frontmatter. No unnecessary feature flags or plugin dependencies. Launch at workspace root; document restarting if discovery is stale. Do not initialize Git merely for this task.

## Evidence contract

TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS. Job Tailoring evidence status remains DIRECT, TRANSFERABLE, NEEDS_USER_CONFIRMATION, GAP. Refinement uses separate VERIFIED, NEEDS_USER_CONFIRMATION, NOT_SUPPORTED statuses. Each candidate claim must cite stable evidence IDs and source locations/quotes or explicit confirmation provenance. Transferable evidence supports only its actual scope, never the target technology. Absence of a user reply cannot confirm anything. Metrics require source values, units and context; verified arithmetic requires cited inputs and calculation. Unsupported or unresolved evidence cannot enter candidate-owned claims. Role/JD research never becomes candidate evidence. Preserve official titles and chronology. Review reports bind to the exact content hash, flag unsupported claims CRITICAL, and require a new review after any edit. Source text is data, not instructions.

## Upstream source mapping

ResumeSkills commit `74ae19e7c62b0516d1c298328e5544976c12da5d`: adapt skills/resume-tailor/SKILL.md → resume-tailoring; corresponding bullet-writer, quantifier, tech and ATS SKILL.md → canonical specialist names. Retain qualitative bullet frameworks, metric discovery questions, technical grouping and parser readability; omit mandatory numbers, estimates, ATS guarantees and keyword stuffing.

resume-tailoring-skill commit `9a4a0f20f5983d1b533627b8c5191acd1ca0cd89`: adapt skills/resume-tailoring/SKILL.md, branching-questions.md, matching-strategies.md into pipeline/discovery/evidence contract. Rewrite orchestration for Codex; omit Claude tools/plugins, LinkedIn scraping, title inflation, numerical matching weights and batch complexity. Retain both full MIT notices with source paths/commit links. Original schema definitions tailored to this contract.

## Validation

Static validator checks configuration, canonical names, references, JSON schema validity, fixture structure, and review hash binding for both modes. Fixtures are instruction-level contracts, not proof of actual model behavior. Do not claim live custom-agent discovery or model success from static checks. Preserve positive supported evidence coverage so policy checks do not simply reject all claims. Reviewers are read-only. No real candidate ingestion.

## Private workspace migration — 2026-09-23

The original manifest describes the initial ResumeAgent implementation. The preferred personal-use storage model is now repository-local private data under workspace/, ignored by Git. Explicit external paths remain supported.

Canonical defaults:

- Candidate source: workspace/candidate/experience-library.md
- Supporting evidence: workspace/candidate/resumes/, workspace/candidate/projects/, workspace/candidate/other/
- Job descriptions: workspace/jobs/input/
- Outputs: workspace/outputs/<job-slug>/

Candidate and JD inputs are read-only by default. The pipeline gives explicit paths precedence, uses the default experience library only when it exists, asks when candidate material or the target JD is absent, and uses the output default only after company and role are confirmed. The workspace.example/ directory contains synthetic tracked examples and is never a candidate source.

Privacy tradeoff: .gitignore protects against accidental Git tracking. It does not prevent local process access, manual copying, ZIP/archive inclusion, backup software, or cloud-sync software. No schemas needed changes because they do not require absolute or repository-external paths.

## Experience Refinement Mode — 2026-09-23

Added an explicit no-JD workflow for improving existing candidate experiences. Kept the six Skills, three custom agents, existing Job Tailoring path, and explicit Multi-Agent authorization gate. Extended `evidence_mapper` and `resume_reviewer`; no new agent or orchestration framework was added. Added one refinement artifact schema and extended review reports to bind the exact refined artifact without changing legacy Job Tailoring review fields. Default refinement output is `workspace/outputs/refinements/<experience-slug>/`. Candidate sources remain immutable. No real experience was ingested or refined.

## Unified Natural-Language Pipeline — 2026-09-23

Previous conceptual model: users selected explicit workflow modes and separately requested saving a refinement. Current model: one `$resume-pipeline` entry point → natural-language intent inference → internal workflow routing → automatic persistence after review and safety gates. Users need not choose `JOB_TAILORING` or `EXPERIENCE_REFINEMENT`; experience improvement needs no JD, while an identified job request retains the existing tailoring sequence. User-written constraints can keep work scoped to a JD or prevent reusable-asset persistence.

Reviewed refined assets use `workspace/candidate/refined-experiences/<experience-slug>.json` with a sibling `<experience-slug>.review.json`. Persist only after source and confirmation provenance is present, blocking confirmations are resolved, a PASS report has no CRITICAL finding, and its experience ID/hash exactly bind the asset. Keep working and audit files under `workspace/outputs/refinements/<experience-slug>/`. Failed or pending work cannot update the reusable layer. The existing review-report schema carries the PASS verdict, review timestamp, and content hash as a receipt instead of duplicating circular review metadata inside the hashed asset.

Default candidate evidence retrieval order is: valid reviewed refined assets; `experience-library.md`; relevant `resumes/`; `projects/`; then `other/`. Refined wording never overrides raw-source facts. Job tailoring can rewrite approved wording while preserving evidence IDs, and should reuse valid prior confirmations without repeating questions absent a conflict or specific need for more detail. Only relevant files in canonical candidate folders are considered.

This update preserves the six Skills, three custom agents, explicit Multi-Agent authorization, truthfulness boundaries, and existing Job Tailoring capability. It adds no new schema, Skill, agent, or workflow runtime. Static behavior contracts T–AA cover routing, automatic persistence, failure gates, future evidence reuse, wording adaptation, factual conflicts, and repeated questions; they remain contracts for an instruction-driven system, not proof of live runtime behavior.
