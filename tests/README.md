# Validation

Requires Python 3.11+ with `jsonschema` and `PyYAML`. Install prerequisites when needed with `python -m pip install jsonschema PyYAML`, then run `python tests/validate.py`.

The static validator checks role and Skill counts, references, schemas, truthfulness fixtures, content-hash invalidation, and the private workspace design. It verifies the private directory structure without reading any private workspace file. Git checks confirm that `/workspace/` is ignored, `workspace.example/` is not ignored, and no private workspace file is tracked.

## Workspace behavior cases

F. Default candidate source: when `workspace/candidate/experience-library.md` exists and no candidate path was given, use it without asking for a path.
G. Explicit candidate override: when the user provides an external path such as `D:\Private\candidate.md`, use it instead of the workspace default.
H. Default output: after the company and role are confirmed and no output path was given, use `workspace/outputs/<normalized-job-slug>/`.
I. Input immutability: generation leaves `workspace/candidate/**` and `workspace/jobs/input/**` unchanged unless the user explicitly requests a source update.
J. Workspace privacy: no file under `workspace/` appears in tracked Git files.

F–J are documented behavior contracts for the instruction-driven workflow, not executable end-to-end routing tests; this repository has no runtime path resolver. The validator checks their static workspace and instruction prerequisites. The fixture checks remain deterministic policy examples, not proof of model behavior, live discovery, or independent review.

## Experience Refinement behavior cases

`fixtures/experience-refinement-cases.json` records the requested K–S contracts for the no-JD refinement mode:

- K: refining an experience without a JD does not request a JD or run `jd_researcher`.
- L: a supplied JD still selects the existing Job Tailoring workflow.
- M: refinement does not add common backend technologies without evidence.
- N: an unspecified database optimization method stays `NEEDS_USER_CONFIRMATION` and prompts a focused question.
- O: ask about a reliable performance measurement; if unavailable, use a qualitative bullet.
- P: participation in a migration does not become leadership.
- Q: the source library remains unchanged and outputs use `workspace/outputs/refinements/`.
- R: editing a reviewed bullet invalidates the prior content hash and review.
- S: with explicit authorization, only `evidence_mapper` and `resume_reviewer` may be used; `jd_researcher` is excluded without a JD.

The validator exercises the refined-experience schema, cross-checks claim evidence statuses and review binding on synthetic data, and verifies that edits invalidate the hash. K–Q and S are still instruction-level behavior contracts rather than end-to-end agent routing tests; this repository has no workflow runtime, and static checks cannot prove model behavior or actual independent review.
