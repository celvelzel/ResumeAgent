# Evidence contract

Every candidate-owned claim cites one or more stable evidence IDs plus source locations or exact quotes. Classify support as:

- `DIRECT`: source explicitly supports the claim.
- `TRANSFERABLE`: source supports a related capability only; state the actual scope and never name an unsupported target technology.
- `NEEDS_USER_CONFIRMATION`: a material claim needs a recorded answer. Silence is not confirmation.
- `GAP`: no support; omit it from candidate-owned content.

Metrics must include a source value, unit, and context. Derived metrics cite all inputs and state the arithmetic. Do not estimate. A confirmation preserves its question, answer (including explicitly unanswered), and provenance; silence or a suggestion never counts as an answer. Keep confirmed facts distinct from raw-source facts, and include them in a reusable refined asset only after the normal content-hash review and persistence gates pass. Neither GAP nor NEEDS_USER_CONFIRMATION may enter a candidate claim. A role/JD does not prove candidate experience.
