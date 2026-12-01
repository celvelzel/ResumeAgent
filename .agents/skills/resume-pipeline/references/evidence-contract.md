# Evidence contract

This document is the single authority for what counts as true, for the status vocabularies, and for what invalidates a review. Orchestration, file locations and command syntax live elsewhere: see [runtime operations](runtime-operations.md) for commands and [the pipeline](../SKILL.md) for path order and persistence gates.

## Truth hierarchy

`TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS`

- A job requirement never proves candidate experience.
- A metric that is missing stays missing; it is omitted or confirmed, never invented.
- `GAP` remains a gap and `NEEDS_USER_CONFIRMATION` is not evidence.
- Parser readability never creates candidate experience.

## Status vocabularies

Two independent vocabularies exist. They describe different questions and must never be mixed.

Fact status — is this claim supported?

- `VERIFIED`: a raw source record or an explicitly recorded user confirmation supports the fact.
- `NOT_SUPPORTED`: no evidence supports the fact; it cannot enter a candidate claim.
- `NEEDS_USER_CONFIRMATION`: a material fact still needs a recorded answer. Silence is not confirmation.

Requirement relevance — does this fact match a job requirement?

- `DIRECT`: source explicitly supports the claim.
- `TRANSFERABLE`: source supports a related capability only; state the actual scope and never name an unsupported target technology.
- `NEEDS_USER_CONFIRMATION`: a material claim needs a recorded answer. Silence is not confirmation.
- `GAP`: no support; omit it from candidate-owned content.

Job Tailoring reports requirement relevance. Experience refinement reports fact status. A related fact can remain `VERIFIED` while the matching requirement is `GAP`, and a `GAP` row never overwrites a verified fact reused elsewhere. Neither `GAP` nor `NEEDS_USER_CONFIRMATION` may enter a candidate claim. A role or a JD does not prove candidate experience.

## Provenance and binding

Every candidate-owned claim cites stable evidence IDs and provenance. Catalog factual support and JD requirement relevance are separate.

For new job runs, first write evidence-catalog.json using its schema. RAW_SOURCE records have fact, source_file, source_location (null when genuinely unavailable) and exact quote; USER_CONFIRMATION retains question/answer; USER_REQUEST supports display intent only, never candidate skills/history. VERIFY facts separately from requirement relevance. Candidate claims require VERIFIED records; unresolved/unavailable records cannot support them.

evidence-map.json expresses requirement relevance. Repeated IDs must retain the same fact/location/quote. Catalog status is authoritative for fact availability; a GAP row cannot overwrite a verified fact reused elsewhere. Identity, education, contacts and relevant method/verification facts need no artificial JD requirement.

New v2 review receipts bind exact draft ID/hash plus evidence_catalog_sha256 and evidence_map_sha256 whenever a map was supplied. Recompute snapshots with canonical_hash at every finalization/export gate. Replacing or dropping a reviewed catalog/map makes its receipt stale. Legacy v1 drafts remain readable without migration and cannot use the v2 renderer without a new structured draft/review.

Metrics must include a source value, unit, and context. Derived metrics cite all inputs and state the arithmetic. Do not estimate. A confirmation preserves its question, answer (including explicitly unanswered), and provenance; silence or a suggestion never counts as an answer. Keep confirmed facts distinct from raw-source facts, and include them in a reusable refined asset only after the normal content-hash review and persistence gates pass.

Any change to reviewed content invalidates that review, including a rehash of edited text. The content hash itself is computed by [runtime operations](runtime-operations.md).
