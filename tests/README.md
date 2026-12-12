# Validation

Use Python 3.11+ with requirements.txt in one runtime. Run python tests/validate.py for static contracts and python -m unittest discover -s tests -p "test_*.py" for executable synthetic regression tests.

The static validator checks role/Skill registration, references, schemas, truthfulness fixtures, hash invalidation, workspace privacy and rule ownership. It does not require private directories in a fresh checkout and does not read private files. Git checks confirm workspace is ignored, synthetic examples are trackable and no private file is tracked.

## Rule ownership

Each rule family has one authoritative document, declared in `validate.py` as `RULE_OWNERS`: authorization and private workspace policy in `AGENTS.md`; orchestration, candidate search order and the persistence gates in the pipeline skill; the truth hierarchy, status vocabularies and review invalidation in the evidence contract; commands, run continuation and the canonical hash in runtime operations; the no-JD workflow in the experience-refinement reference; visual acceptance in the layout skill.

The validator enforces three properties. The owner still states its rule. Every other document that touches the rule names its owner, so a reader can navigate to the single source instead of finding a second copy. A rule with one exact wording, such as the truth hierarchy or the hash algorithm, is stated in exactly one document. Example companies, job titles and sample wording in the README are not load-bearing: the checks look for the example's structure, so an example can change without touching a product-rule assertion.

## Workspace behavior cases

F. Default candidate retrieval: use valid reviewed refined assets first, then `experience-library.md`, relevant `resumes/`, `projects/`, and `other/` evidence. Owner: the pipeline skill.
G. Explicit candidate override: when the user provides an external path such as `D:\Private\candidate.md`, use it instead of the workspace default.
H. Default output: after the company and role are confirmed and no output path was given, use `workspace/outputs/<normalized-job-slug>/`. Owner: the pipeline skill.
I. Input immutability: raw candidate sources and `workspace/jobs/input/**` stay unchanged; only a safely reviewed refined asset and its matching receipt may be automatically written under `workspace/candidate/refined-experiences/`. Owner: `AGENTS.md` and the pipeline skill.
J. Workspace privacy: no file under `workspace/` appears in tracked Git files. Owner: `AGENTS.md`.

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

## Executable tools added 2026-10-02

- test_artifacts.py: strict JSON, recursive evidence/metric references, duplicate IDs, v1 compatibility, catalog/map snapshots, PENDING/FAIL/BLOCKED/CRITICAL, stale/mixed receipts and finding attachment.
- test_rendering.py: real PDF/DOCX exports in temporary directories, complete ordered claims, add/remove/reorder and >22 claims, readable sizes, glyph selection, escaped/multiline/unbroken text, multipage and heading/title pagination, style-only changes and overwrite/finalization rejection.
- test_workflow.py: annotated completeness without forced word counts or metrics, omitted important facts, duplicate bullets, unique runs and stage order, input/artifact/cache/receipt invalidation, protected paths and Windows junctions, reviewed-pair exact bytes/backups/locks/error rollback/fsync cleanup.

All inputs are synthetic. PDF text/geometry assertions are executable checks, not visual proof. DOCX checks verify text/OOXML formatting; they do not substitute for independent DOCX page rendering. Additional forward trials of Skill instructions test model behavior in bounded context, not fresh-session Skill discovery or installed role dispatch.

## Visual contract

`visual_check.py` checks one rendered output directory against the claims its report makes: the PDF page images must exist and match the page count, a converted DOCX must ship the converted PDF and one page image per rendered page, a DOCX that was not converted must stay unverified and list no converted file, and `delivery_ready` must stay false. The remote pipeline runs it after rendering the shipped synthetic example, so a green run means the pages really exist rather than that a report says so. `test_visual_check.py` covers one accepted case and one rejected case for each rule.

## Web workspace

The page and the loopback bridge are TypeScript, so their checks live with them rather than under `tests/`. They run in the `Windows, web workspace` CI job and take no Python dependencies.

- `npm test --prefix apps/bridge` builds the bridge and runs nine suites against the real HTTP and WebSocket surface and temporary workspaces: event cursors and resync, approvals, export delivery gating, canonical hashes, path containment, refinement persistence, resume projection, runtime sessions and the task store.
- `npm run build` typechecks the contracts, the bridge and the page, then bundles the page into one `apps/web/dist/index.html`.
- `apps/web/smoke.py` is an optional browser check of that built page in `?demo` mode. It walks home, editor, review, preview, library, job and draft at five viewports, asserts no horizontal overflow and that the version switch and search dialog respond, and writes screenshots for a person to look at. It needs `requirements-dev.txt` plus `.\.venv\Scripts\playwright.exe install chromium`; the product itself never needs Playwright.

None of these can prove what the real Codex runtime decides. They check the contract around it: that a page action becomes the expected request, that a refused action carries a stable code, and that a download is gated on a recorded acceptance.
