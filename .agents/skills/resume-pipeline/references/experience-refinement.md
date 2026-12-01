# Improve Experience workflow

This is the internal workflow for natural-language requests to improve existing candidate experience. The user does not need a JD or an internal mode name. Do not turn a career direction such as backend engineering into employer requirements, ATS terms, or a job-fit score.

## Resolve and inspect evidence

Identify the requested experience from context. Read a valid existing refined asset and its matching PASS review receipt first when one exists. Then inspect the raw experience-library entry and only relevant supporting material under the canonical candidate paths: `resumes/`, `projects/`, and `other/`. Raw-source provenance remains authoritative. If an existing refined fact conflicts with raw material, mark the claim `NEEDS_USER_CONFIRMATION`; do not silently select either version.

Build a focused evidence inventory containing experience identity, verified facts, technologies and their usage context, responsibilities, ownership, outcomes, metrics, uncertainties, useful discovery opportunities, and source provenance. Each source fact has a stable evidence ID, source file, source location where available, and exact supporting quote. Each confirmed fact has a stable confirmation ID and records the question, answer, and confirmation status. Keep raw source facts distinct from interpreted or polished writing.

Use refinement-only statuses: `VERIFIED` for raw-source facts or direct recorded user confirmations, `NEEDS_USER_CONFIRMATION` for potentially material unknown or conflicting information, and `NOT_SUPPORTED` when there is no evidence. Never use unresolved or unsupported evidence in a claim. These statuses and their relation to job relevance are defined in [the evidence contract](evidence-contract.md).

If the intended experience is ambiguous, ask which one. Otherwise ask only questions likely to materially improve the result, normally one batch of 2–5 questions prioritized by actual contribution/ownership, implementation, system context, engineering difficulty, outcome, reliable metrics, scale, and collaboration. [Discovery guidance](discovery.md) owns how a possible match is classified and when a question is worth asking. Do not ask questions already answered by raw evidence or a valid refined asset. Ask again only for a conflict, ambiguity, additional detail required for the current request, or a changed user answer. Keep all discovery on the main thread. “I don't know” or “not measured” means omit the claim or metric, not estimate it.

## Analyze and write

Do not run `jd_researcher`, create employer requirements, perform JD evidence matching, calculate job-fit scores, or invent ATS keyword coverage. `resume-ats-optimizer` is not used unless a generic parser-formatting check is useful without target terms.

Use `resume-quantifier` for discovery before writing, then `resume-bullet-writer` and `tech-resume-optimizer`. Organize purpose, personal role, action/object, method and supported validation first. Short complete bullets stay concise; rich evidence must not collapse into tool labels. Combine technical/content findings in one revision. Use `resume-tailoring` only for generic organization without JD matching. Metrics stay optional, participation never becomes leadership, and technologies need source usage context.

With explicit Multi-Agent authorization for this task, `evidence_mapper` may extract the evidence inventory and `resume_reviewer` may independently review the exact final artifact. Never call `jd_researcher`. Without authorization, work serially and label independent review as pending; do not claim an independent approval.

## Working artifacts and canonical reuse

Keep the source library and all raw candidate material read-only. Write the following working/audit artifacts under `workspace/outputs/refinements/<experience-slug>/` or the user's explicit output path:

Use a fresh runs/<run-id>/ subdirectory and [runtime operations](runtime-operations.md); preserve revisions and refresh input snapshots before reuse/resume. Validate assets with the shared loader and working drafts with validate_artifacts refinement. Main-thread [completeness checks](content-completeness.md) inspect important source omissions and narrative detail before review, without inventing JD requirements.

- `source-evidence.json`: identity and relevant source paths; atomic facts with stable IDs, evidence status, category, source file, source location where available, exact quote or user-confirmation provenance; grouped facts, technologies, responsibilities, ownership, outcomes, metrics, uncertainties, discovery opportunities, and confirmation status. Every grouped claim points to fact IDs.
- `discovery.md`: only material user-confirmed additions, with question, answer, confirmed scope, and what remains unknown. State plainly when none were needed.
- `refined-experience.json`: the canonical content with experience identity, `source_evidence_ids`, source evidence records, confirmed facts, optional evidence-linked summary, 1–5 evidence-linked bullets, evidence-linked technologies and metrics (value, unit, context, and calculation when derived), unresolved items, confirmation status, and `content_sha256`.
- `review-report.json`: the report bound to the exact canonical artifact. Set `mode: EXPERIENCE_REFINEMENT`, `experience_id`, `experience_content_sha256`, `jd_coverage: N/A`, a verdict, and findings. Record `reviewed_at` only when a review actually occurred. If independent review was not authorized, use `verdict: PENDING` with no `reviewed_at`; never claim a review or PASS.
- `refined-experience.md`: a faithful readable rendering of the canonical JSON. Every identity, summary, technology, and bullet claim must be present in the JSON and traceable to evidence. If review is not PASS, visibly label this as a draft awaiting independent review.

Every material candidate claim must cite one or more stable source evidence IDs or explicit confirmation IDs. Source evidence records must keep the file and location/quote so an asset can be audited without copying unrelated candidate data. Confirmation records must say `CONFIRMED` and retain the discovery question and answer. Never store unsupported claims as verified facts.

Use the canonical hash procedure in [runtime operations](runtime-operations.md). The review report must bind the exact `refined-experience.json` using that hash. Any content edit makes the old review stale and requires revalidation and review.

When the exact artifact has a PASS review, its hash is valid, all required, blocking user confirmations are resolved, and the user has not asked to keep it as a draft, automatically persist that unchanged reviewed JSON to `workspace/candidate/refined-experiences/<experience-slug>.json`. Persist the matching report as `workspace/candidate/refined-experiences/<experience-slug>.review.json`; its experience ID and content hash must exactly match the JSON. The asset and report together preserve review status, timestamp, and hash binding. A PASS is invalid if any finding is CRITICAL. Nonblocking open items may remain only when omitted from every claim. If any gate fails, keep all work in the refinement output directory and do not create or replace either canonical file. No user promotion request is needed.

When updating an existing asset, retain previously verified facts and their evidence links unless contradicted or explicitly removed. Conflicts require user confirmation. Re-review the complete updated artifact before replacing the canonical JSON and review receipt.

Use scripts.persist_refinement with explicit current-task authorization only after all gates pass. The tool preserves exact input bytes, locks readers, backs up replaced bytes under working outputs and rolls back normal write errors. A crash lock blocks reuse pending recovery. Never write backup source material or working drafts into candidate folders.
