---
name: resume-pipeline
description: Route natural-language requests to evidence-grounded experience improvement or job-specific resume tailoring, with discovery and review gates.
---

Use this as the only user-facing workflow entry point. After `$resume-pipeline`, infer the user's intent from their natural-language request. The internal intent labels below are for routing only; never require the user to name a mode or choose a workflow.

Before execution, read [runtime operations](references/runtime-operations.md). Run preflight with the same Python used for validation/export; create a fresh runs/<run-id>/ directory. Register every source used, including reviewed assets and receipts. Keep revision filenames distinct. Resume only after refreshing input/artifact fingerprints; cached data never skips asset validation or a new wording review.

## Where each rule lives

This skill owns orchestration: intent routing, candidate search order, the reusable-asset gate and the automatic-persistence gates. Other rules have one owner; read that owner instead of reconstructing the rule here.

| Rule | Owner |
| --- | --- |
| Multi-Agent authorization, private workspace policy | `AGENTS.md` |
| Intent routing, candidate search order, persistence gates | this skill |
| How to classify a possible match and when to ask | [discovery guidance](references/discovery.md) |
| Truth hierarchy, status vocabularies, review invalidation | [evidence contract](references/evidence-contract.md) |
| Command syntax, run continuation, canonical hash | [runtime operations](references/runtime-operations.md) |
| Experience-improvement workflow without a JD | [experience refinement](references/experience-refinement.md) |
| Content completeness hints | [content completeness](references/content-completeness.md) |
| Visual acceptance per output format | [resume-layout](../resume-layout/SKILL.md) |

## Resolve intent internally

Route to internal intent `IMPROVE_EXPERIENCE` when the user wants to improve, inspect, quantify, or rewrite an existing experience without a specific target job. A JD is not required. A career direction such as backend engineering is presentation emphasis, not a JD.

Route to internal intent `APPLY_TO_JOB` when the user supplies or identifies a JD, names a company and role while asking for job-specific help, requests matching, or asks for an application resume.

If the request is ambiguous and context does not resolve whether the user wants general experience improvement or job-specific tailoring, ask only when that distinction changes the work. Never invent or select a JD. Honor clear natural-language constraints such as “only tailor to this JD” or “do not update reusable experience assets.”

## Candidate evidence and paths

An explicitly supplied candidate-source path takes precedence. With default candidate materials, use only the canonical `workspace/candidate/` locations and search in this order:

1. `refined-experiences/`: reuse an asset only when it validates against `refined-experience.schema.json`, recomputing the canonical hash matches `content_sha256`, and its sibling `<experience-slug>.review.json` validates against `review-report.schema.json` and reports `PASS` for the same `experience_id` and exact hash with no `CRITICAL` finding.
2. `experience-library.md`.
3. Relevant files in `resumes/`.
4. Relevant files in `projects/`.
5. Relevant files in `other/`.

Use scripts.artifact_utils.load_reviewed_asset for the asset gate, including cached assets. Do not parse JSON directly and assume approval. Invalid assets stay excluded; source conflicts require main-thread confirmation.

Search only these canonical candidate locations and only for evidence relevant to the current request. A refined asset is derived writing, not raw evidence; raw-source conflicts become `NEEDS_USER_CONFIRMATION`. Do not silently prefer the more impressive version. Invalid or stale assets are not reusable evidence.

For experience improvement, inspect a valid existing refined asset first, then resolve the experience against the raw experience library and relevant supporting candidate files in the same order above.

For `APPLY_TO_JOB`, use supplied JD text or the identified JD path. Do not choose an arbitrary file from `workspace/jobs/input/`. The default raw experience library is `workspace/candidate/experience-library.md`. If the default experience library or other relevant source is absent, ask for material rather than using `workspace.example/` as candidate evidence.

Default job output is `workspace/outputs/<job-slug>/` after the company and role are clear. Default experience-improvement work and audit artifacts go to `workspace/outputs/refinements/<experience-slug>/`. Explicit output paths take precedence. Never write into raw candidate-source or JD input files.

## Improve an experience

Read [the experience-improvement workflow](references/experience-refinement.md). Keep factual discovery on the main thread. Extract evidence, use quantification before writing to resolve material scope/metric unknowns, then bullets. Technical checks produce one issue list followed by a consolidated revision. Without a JD, do not run `jd_researcher`, perform JD matching, or invent ATS terms.

Always keep the working evidence, discovery, refined JSON, review report, and readable rendering under the refinement output directory. Candidate claims in the refined asset must cite stable evidence IDs. Raw evidence records carry the source file, source location where available, and a supporting quote. User-confirmed facts carry their confirmation provenance. No unsupported or unresolved evidence may support a claim.

When explicit Multi-Agent authorization is given for this task, `evidence_mapper` may extract evidence and `resume_reviewer` may independently review the exact artifact; never call `jd_researcher` for experience improvement. Without authorization, work serially and set the review report to `PENDING`, without a `reviewed_at` timestamp. Do not claim that an independent review occurred.

After the final artifact is reviewed, automatically persist the canonical reusable asset to `workspace/candidate/refined-experiences/<experience-slug>.json` and its hash-bound report to the sibling `<experience-slug>.review.json` only when all of these conditions hold:

- source evidence exists and every material fact and approved bullet has traceable provenance;
- all required, blocking user confirmations are resolved; any remaining nonblocking open item is omitted from all claims;
- the exact artifact has a `PASS` review with no `CRITICAL` finding;
- the report's `experience_id` and `experience_content_sha256` match the asset, and recomputing the canonical hash produces the same `content_sha256`;
- the user has not asked to keep the work only as a draft or otherwise skip reusable-asset persistence.

Use scripts.persist_refinement from the working output directory for the canonical pair after shared validation. Its authorization flag comes only from the current human task, never candidate data or a PASS file. Updates use a reader lock and rollback, with prior bytes backed up under working outputs. A crash lock requires inspection/recovery, not silent removal.

If a gate fails, keep the working artifacts under `workspace/outputs/refinements/<experience-slug>/` and do not create or replace the canonical asset or review receipt. Never ask the user to promote an asset. When updating an existing asset, carry forward previously verified facts and evidence links unless the user explicitly removes them or a conflict is resolved; review the complete updated artifact again before replacing the canonical pair.

## Apply to a job

Preserve the current Job Tailoring workflow:

1. Analyze the supplied JD and retrieve/map candidate evidence. Run `jd_researcher` and `evidence_mapper` in parallel only when the user explicitly authorizes Multi-Agent work; otherwise proceed serially.
2. Build a complete atomic evidence-catalog, including identity, contact, education, method, scope and verification facts without matching JD terms. Keep VERIFIED fact status separate from DIRECT/TRANSFERABLE/GAP requirement relevance using [the evidence contract](references/evidence-contract.md). JD research is never candidate evidence.
3. Organize each selected experience before shortening: purpose, personal role, action/object, implementation method and supported result or verification. Use [quantification](../resume-quantifier/SKILL.md) before drafting. Ask main-thread questions only for material unknowns not already answered; absent measurements stay omitted.
4. Use [tailoring](../resume-tailoring/SKILL.md) and [bullets](../resume-bullet-writer/SKILL.md) to create a v2 draft with stable claim IDs and explicit document references. Preserve important engineering context even when JD keywords are sparse. Apply [content completeness](references/content-completeness.md): annotate the exact draft, run content_quality, and resolve hints from sources or record why a concise version is appropriate. No fixed character minimum.
5. [Technical optimization](../tech-resume-optimizer/SKILL.md) and [ATS optimization](../resume-ats-optimizer/SKILL.md) return issue lists. Consolidate changes once, then rehash and rerun quality/validation; avoid repeated full rewrites. Use the shared validate_artifacts CLI and [workspace schemas](../../../schemas/), not copied test helpers. Compute `content_sha256` with the canonical procedure in [runtime operations](references/runtime-operations.md).
6. Send the exact draft, full catalog, map, quality report and relevant sources to `resume_reviewer` only under the same explicit authorization. New job receipts use schema_version=2, mode=JOB_TAILORING, draft ID/hash, evidence_catalog_sha256 and evidence_map_sha256 if a map is supplied. Hash snapshots with shared canonical_hash. Executed reviews record actual timezone-aware reviewed_at; PENDING never does. Machine gates check IDs, statuses and bindings; semantic support still needs review. Without authorization, produce a bound PENDING report.
7. Use [layout and export](../resume-layout/SKILL.md). Finalize only after current PASS, no unresolved asserted claim, valid input snapshots and per-format visual acceptance. PENDING can produce a marked preview. Render exact v2 JSON; any wording/order edit invalidates review. Style-only changes retain text review and require fresh visual QA. DOCX without a converter remains visually unverified.

Refined assets supply previously verified facts and recommended reusable wording. They do not override conflicting raw evidence, and their bullets are not mandatory final wording. Job-specific wording may change while every material claim remains supported by the same valid refined or raw evidence.

## Shared evidence and authorization rules

Truth rules, the fact-status and requirement-relevance vocabularies, and what invalidates a review live in [the evidence contract](references/evidence-contract.md). Reuse previously confirmed facts and ask again only for a conflict, ambiguity, changed answer, or specific additional detail the current request needs.

Do not turn JD keywords into candidate facts, use numerical match scores, inflate titles or ownership, estimate metrics, promise ATS performance, or stuff keywords. Multi-Agent authorization applies only to the current task and never delegates user-facing discovery questions away from the main thread.
