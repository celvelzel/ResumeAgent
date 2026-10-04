# Evidence contract

Every candidate-owned claim cites stable evidence IDs and provenance. Catalog factual support and JD requirement relevance are separate. Requirement relevance uses the classifications below:

For new job runs, first write evidence-catalog.json using its schema. RAW_SOURCE records have fact, source_file, source_location (null when genuinely unavailable) and exact quote; USER_CONFIRMATION retains question/answer; USER_REQUEST supports display intent only, never candidate skills/history. VERIFY facts separately from requirement relevance. Candidate claims require VERIFIED records; unresolved/unavailable records cannot support them.

evidence-map.json expresses requirement relevance. Repeated IDs must retain the same fact/location/quote. Catalog status is authoritative for fact availability; a GAP row cannot overwrite a verified fact reused elsewhere. Identity, education, contacts and relevant method/verification facts need no artificial JD requirement.

New v2 review receipts bind exact draft ID/hash plus evidence_catalog_sha256 and evidence_map_sha256 whenever a map was supplied. Recompute snapshots with canonical_hash at every finalization/export gate. Replacing or dropping a reviewed catalog/map makes its receipt stale. Legacy v1 drafts remain readable without migration and cannot use the v2 renderer without a new structured draft/review.

- `DIRECT`: source explicitly supports the claim.
- `TRANSFERABLE`: source supports a related capability only; state the actual scope and never name an unsupported target technology.
- `NEEDS_USER_CONFIRMATION`: a material claim needs a recorded answer. Silence is not confirmation.
- `GAP`: no support; omit it from candidate-owned content.

Metrics must include a source value, unit, and context. Derived metrics cite all inputs and state the arithmetic. Do not estimate. A confirmation preserves its question, answer (including explicitly unanswered), and provenance; silence or a suggestion never counts as an answer. Keep confirmed facts distinct from raw-source facts, and include them in a reusable refined asset only after the normal content-hash review and persistence gates pass. Neither GAP nor NEEDS_USER_CONFIRMATION may enter a candidate claim. A role/JD does not prove candidate experience.
