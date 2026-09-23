# Validation

Requires Python 3.11+ with `jsonschema` and `PyYAML`. Install prerequisites when needed with `python -m pip install jsonschema PyYAML`, then run `python tests/validate.py`.

The static validator checks role and Skill counts, references, schemas, truthfulness fixtures, content-hash invalidation, and the private workspace design. It verifies the private directory structure without reading any private workspace file. Git checks confirm that `/workspace/` is ignored, `workspace.example/` is not ignored, and no private workspace file is tracked.

## Workspace behavior cases

F. Default candidate retrieval: use valid reviewed refined assets first, then `experience-library.md`, relevant `resumes/`, `projects/`, and `other/` evidence.
G. Explicit candidate override: when the user provides an external path such as `D:\Private\candidate.md`, use it instead of the workspace default.
H. Default output: after the company and role are confirmed and no output path was given, use `workspace/outputs/<normalized-job-slug>/`.
I. Input immutability: raw candidate sources and `workspace/jobs/input/**` stay unchanged; only a safely reviewed refined asset and its matching receipt may be automatically written under `workspace/candidate/refined-experiences/`.
J. Workspace privacy: no file under `workspace/` appears in tracked Git files.

F–J are documented behavior contracts for the instruction-driven workflow, not executable end-to-end routing tests; this repository has no runtime path resolver. The validator checks their static workspace and instruction prerequisites. The fixture checks remain deterministic policy examples, not proof of model behavior, live discovery, or independent review.

## Unified natural-language pipeline behavior cases

`fixtures/experience-refinement-cases.json` records the requested K–AA contracts for natural-language routing and refinement reuse:

- K and T: natural-language experience improvement routes without requiring a JD or mode keyword.
- L and U: an identified JD or job application request keeps the existing Job Tailoring workflow.
- M: refinement does not add common backend technologies without evidence.
- N: an unspecified database optimization method stays `NEEDS_USER_CONFIRMATION` and prompts a focused question.
- O: ask about a reliable performance measurement; if unavailable, use a qualitative bullet.
- P: participation in a migration does not become leadership.
- Q: the source library remains unchanged and outputs use `workspace/outputs/refinements/`.
- R: editing a reviewed bullet invalidates the prior content hash and review.
- S: with explicit authorization, only `evidence_mapper` and `resume_reviewer` may be used for experience improvement; `jd_researcher` is excluded without a JD.
- V and W: a successful exact-hash PASS review persists automatically with a sibling review receipt; failed, stale, blocking, or CRITICAL cases do not update either canonical file.
- X and AA: future tailoring reuses prior confirmed facts without repeating questions when the asset is valid and no conflict or new detail is needed.
- Y and Z: tailoring may rephrase approved wording while preserving evidence, and raw-source conflicts prevent inflated ownership claims.

The validator exercises the refined-experience schema, source provenance, confirmation provenance, evidence references and statuses, review binding, persistence gates, and hash invalidation on synthetic data. These remain instruction-level behavior contracts rather than end-to-end routing tests; this repository has no workflow runtime, and static checks cannot prove model behavior or actual independent review.
