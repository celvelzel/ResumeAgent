---
name: resume-pipeline
description: Route natural-language requests to evidence-grounded experience improvement or job-specific resume tailoring, with discovery and review gates.
---

Use this as the only user-facing workflow entry point. After `$resume-pipeline`, infer the user's intent from their natural-language request. The internal intent labels below are for routing only; never require the user to name a mode or choose a workflow.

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

Search only these canonical candidate locations and only for evidence relevant to the current request. A refined asset is derived writing, not raw evidence; raw-source conflicts become `NEEDS_USER_CONFIRMATION`. Do not silently prefer the more impressive version. Invalid or stale assets are not reusable evidence.

For experience improvement, inspect a valid existing refined asset first, then resolve the experience against the raw experience library and relevant supporting candidate files in the same order above. Reuse previously confirmed facts. Ask again only for a conflict, ambiguity, new level of detail required by the user, or a fact the user has changed.

For `APPLY_TO_JOB`, use supplied JD text or the identified JD path. Do not choose an arbitrary file from `workspace/jobs/input/`. The default raw experience library is `workspace/candidate/experience-library.md`. If the default experience library or other relevant source is absent, ask for material rather than using `workspace.example/` as candidate evidence.

Default job output is `workspace/outputs/<job-slug>/` after the company and role are clear. Default experience-improvement work and audit artifacts go to `workspace/outputs/refinements/<experience-slug>/`. Explicit output paths take precedence. Never write into raw candidate-source or JD input files.

## Improve an experience

Read [the experience-improvement workflow](references/experience-refinement.md). Keep factual discovery on the main thread. Extract evidence, resolve only material uncertainties, and use `resume-bullet-writer`, `resume-quantifier`, and `tech-resume-optimizer` in sequence. Without a JD, do not run `jd_researcher`, perform JD matching, or invent ATS terms.

Always keep the working evidence, discovery, refined JSON, review report, and readable rendering under the refinement output directory. Candidate claims in the refined asset must cite stable evidence IDs. Raw evidence records carry the source file, source location where available, and a supporting quote. User-confirmed facts carry their confirmation provenance. No unsupported or unresolved evidence may support a claim.

When explicit Multi-Agent authorization is given for this task, `evidence_mapper` may extract evidence and `resume_reviewer` may independently review the exact artifact; never call `jd_researcher` for experience improvement. Without authorization, work serially and set the review report to `PENDING`, without a `reviewed_at` timestamp. Do not claim that an independent review occurred.

After the final artifact is reviewed, automatically persist the canonical reusable asset to `workspace/candidate/refined-experiences/<experience-slug>.json` and its hash-bound report to the sibling `<experience-slug>.review.json` only when all of these conditions hold:

- source evidence exists and every material fact and approved bullet has traceable provenance;
- all required, blocking user confirmations are resolved; any remaining nonblocking open item is omitted from all claims;
- the exact artifact has a `PASS` review with no `CRITICAL` finding;
- the report's `experience_id` and `experience_content_sha256` match the asset, and recomputing the canonical hash produces the same `content_sha256`;
- the user has not asked to keep the work only as a draft or otherwise skip reusable-asset persistence.

If a gate fails, keep the working artifacts under `workspace/outputs/refinements/<experience-slug>/` and do not create or replace the canonical asset or review receipt. Never ask the user to promote an asset. When updating an existing asset, carry forward previously verified facts and evidence links unless the user explicitly removes them or a conflict is resolved; review the complete updated artifact again before replacing the canonical pair.

## Apply to a job

Preserve the current Job Tailoring workflow:

1. Analyze the supplied JD and retrieve/map candidate evidence. Run `jd_researcher` and `evidence_mapper` in parallel only when the user explicitly authorizes Multi-Agent work; otherwise proceed serially.
2. Match JD requirements to evidence using [the evidence contract](references/evidence-contract.md). JD research is never candidate evidence. Ask focused questions on the main thread only for material gaps not already answered in a valid refined asset.
3. Use [tailoring](../resume-tailoring/SKILL.md), [bullets](../resume-bullet-writer/SKILL.md), [quantification](../resume-quantifier/SKILL.md), [technical optimization](../tech-resume-optimizer/SKILL.md), and [ATS optimization](../resume-ats-optimizer/SKILL.md), in that order.
4. Validate artifacts against [the workspace schemas](../../../schemas/). Compute `content_sha256` as SHA-256 of UTF-8 JSON serialized with `ensure_ascii=True`, sorted keys, separators `,` and `:`, and `allow_nan=False`, after omitting only that top-level field. A review binds both `draft_id` and this hash.
5. Send the exact draft and evidence map to `resume_reviewer` only under the same explicit authorization. Runtime review checks evidence-ID existence, evidence status, and semantic support; schema validation alone does not prove truth. Without authorized independent review, label the output as a draft awaiting review.
6. Finalize only after a `PASS` review bound to the exact draft and no unresolved claim, confirmation, or critical finding. The readable resume is a formatting-only rendering of reviewed claim text, including supported header facts. Any wording edit changes the hash and requires validation and review again.

Refined assets supply previously verified facts and recommended reusable wording. They do not override conflicting raw evidence, and their bullets are not mandatory final wording. Job-specific wording may change while every material claim remains supported by the same valid refined or raw evidence. Do not re-ask a previously confirmed fact unless there is a conflict, ambiguity, changed answer, or specific additional detail the JD requires.

## Shared evidence and authorization rules

The hierarchy is `TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS`. Job Tailoring statuses remain `DIRECT`, `TRANSFERABLE`, `GAP`, and `NEEDS_USER_CONFIRMATION`. Refinement evidence uses `VERIFIED`, `NOT_SUPPORTED`, and `NEEDS_USER_CONFIRMATION`. Do not turn JD keywords into candidate facts, use numerical match scores, inflate titles or ownership, estimate metrics, promise ATS performance, or stuff keywords. Multi-Agent authorization applies only to the current task and never delegates user-facing discovery questions away from the main thread.
