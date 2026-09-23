# Experience Refinement Mode

Use this workflow when the user asks to improve existing candidate experience without a target JD. It prepares reusable resume material from candidate evidence; it does not select an imaginary employer or create role requirements.

## Scope and discovery

Required inputs are an immutable candidate source and a target experience. Prefer the default experience library when present. Treat career direction such as `backend engineering`, `SDET`, or `AI engineering` only as a way to order verified facts and choose vocabulary; it creates no requirements, technologies, duties, or ATS terms.

Before writing bullets, locate the experience and inventory its actual content. Separate source facts from existing wording, interpretation, and unknowns. Record the experience identity, official title if supported, organization, dates, responsibilities, technologies and usage context, systems/components, engineering actions, outcomes, metrics, scale, ownership/collaboration, source provenance, and useful missing details. Existing resume wording is not automatically precise evidence.

Use these refinement-only statuses; do not redefine Job Tailoring classifications:

- `VERIFIED`: supported by source material or a direct, recorded user confirmation.
- `NEEDS_USER_CONFIRMATION`: potentially material but not supported enough to state as fact yet.
- `NOT_SUPPORTED`: no candidate evidence supports the claim; do not write it.

If the intended experience is ambiguous, ask which one. Otherwise ask only questions whose answers could materially improve the writing. Keep discovery on the main thread, normally in one small batch of 2–5 questions, prioritized by actual contribution/ownership, implementation, system context, engineering difficulty, outcome, metrics, scale, and collaboration. Do not ask for facts already in the source. For technical work, ask about actual implementation, components and interactions, database/query/index/synchronization details, testing, deployment, measured outcomes, and scale only where relevant. If no reliable metric exists, omit it and continue with a truthful qualitative bullet.

Record only relevant user-confirmed additions in `discovery.md`, including the question, answer, confirmed scope, and what remains unconfirmed. Treat a user's “I don't know” or “not measured” as a reason to omit the claim or metric, not as permission to estimate. Silence never confirms a fact.

## Analysis and writing

Do not run `jd_researcher`, create employer requirements, perform JD evidence matching, calculate job-fit scores, or invent ATS keyword coverage in this mode. `resume-ats-optimizer` is normally not used; use it only if a generic parser-formatting check is useful without introducing target terms.

Normally use `resume-bullet-writer`, `resume-quantifier` as metric discovery/validation (not metric generation), and `tech-resume-optimizer`. Use `resume-tailoring` only if selecting or organizing multiple existing experiences generically, without its JD-matching rules. A bullet may remain unquantified when no supported number exists. Preserve the difference between independent ownership, leading, contributing, and participating. Name technologies only when evidence supports actual use and context.

With explicit Multi-Agent authorization for this task, `evidence_mapper` may extract the evidence inventory and `resume_reviewer` may independently review the exact final artifact. Do not invoke `jd_researcher`. Without that authorization, work serially and label the result as awaiting independent review; do not claim an independent approval. The main thread owns all questions to the user.

## Refinement artifacts

After necessary discovery is complete, write to `workspace/outputs/refinements/<experience-slug>/` unless the user supplied another output path. Normalize the experience name into a stable lowercase hyphenated slug; use a clear known English name when available (for example, `登录易` → `login-easy`). Keep source files read-only. Produce:

- `source-evidence.json`: experience identity and source files; atomic facts with stable IDs, status, category, exact source location/quote or confirmation provenance; and grouped technologies, responsibilities, ownership, outcomes, metrics, uncertainties, potential discovery topics, and confirmation status. Every grouped item points back to fact IDs.
- `discovery.md`: only relevant user-confirmed additions, with the question, answer, confirmed scope, and remaining uncertainty. If there were no additions, state that plainly.
- `refined-experience.json`: canonical artifact with `mode: EXPERIENCE_REFINEMENT`, experience identity, source evidence IDs, confirmed facts, optional evidence-linked summary, 1–5 evidence-linked bullets, evidence-linked technologies, unresolved items, confirmation status, and `content_sha256`.
- `review-report.json`: result bound to the exact canonical artifact. For refinement, set `mode`, `experience_id`, `experience_content_sha256`, and `jd_coverage: N/A`. If independent review was not authorized, use a non-PASS status indicating review is pending.
- `refined-experience.md`: faithful readable rendering of the canonical JSON. Header facts, summary, technologies, and bullets must all be represented in that artifact and traceable to source or confirmation IDs. Do not add claims while formatting. When review is not PASS, visibly label the document as a draft awaiting independent review; do not present it as final.

Every candidate claim in the JSON, including identity, summary, technology, and bullets, must cite one or more stable source evidence IDs or explicit user-confirmation IDs. No claim may rely on `NEEDS_USER_CONFIRMATION` or `NOT_SUPPORTED` evidence. Store only evidence IDs and provenance needed for this experience; do not copy unrelated candidate data.

Use the existing canonical hash procedure: SHA-256 of UTF-8 JSON serialized with `ensure_ascii=True`, sorted keys, separators `,` and `:`, and `allow_nan=False`, omitting only top-level `content_sha256`. The reviewer must bind the exact `refined-experience.json` using that hash. Any content edit makes the prior review stale and requires revalidation and review. A final artifact needs a PASS review with no critical unsupported claims. Unresolved topics may remain listed when they are omitted from all claims.

Do not automatically promote a refinement into the candidate library. If the user later explicitly requests promotion, preserve source history and distinguish factual enrichment from polished resume wording.
