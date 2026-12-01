# ResumeAgent validation report

> Historical verification records kept as an audit trail. The current verification state
> lives in [docs/architecture/PROGRESS.md](docs/architecture/PROGRESS.md) and
> [docs/architecture/CI.md](docs/architecture/CI.md).

## Implementation verification 2026-10-03

The audit repair implementation adds seven Skills/seven schemas, shared artifact gates, v2 document references, separate fact catalogs, two templates, completeness annotations, explicit-input runs/cache invalidation, locked reviewed-pair persistence and dependency preflight. Historical results below remain historical.

- Project Python 3.12.14 with all 19 installed dependencies pinned in requirements.txt: 40/40 executable synthetic tests passed, no skips, timings recorded in the ignored task test log.
- Static validator, compile checks and seven Skill Creator quick validators passed. The latter needs Python -X utf8 on this Windows host because its managed helper uses platform-default text encoding.
- Independent read-only code review reproduced and closed catalog drift, mixed review subjects, duplicate JSON fields, invalid finding attachments, raw/JD target writes, temp-file cleanup, junction redirection and stranded section headings. Final public-state verification is recorded in the ignored task report.
- Source/receipt compatibility: eight existing private refined-asset pairs passed shared schema/hash/receipt gates. All 30 previously fingerprinted candidate/JD/original-job files remained byte-identical. This is compatibility evidence, not a new semantic review.
- Chinese and English synthetic previews were generated through bundled PDF/DOCX authoring libraries, with project jsonschema used for generic validation. Both PDFs passed text/geometry checks and all two full-resolution pages were visually inspected. DOCX exact text/format checks passed; packaged rendering failed because soffice.exe is unavailable. DOCX visual QA remains UNVERIFIED, and PENDING previews are never final resumes.
- A bounded instruction-forward trial used only Skills and a synthetic sparse Python JD with richer course-project evidence. It retained scope/method/scenario/verification in three bullets, preserved team participation and omitted unsupported metrics. The short third bullet was not padded. This is an instruction-level model trial, not native fresh-session dispatch.

Old generated synthetic exports were archived under ignored outputs; public example inputs now consistently use PENDING without timestamps and reproduce marked previews. No actual candidate resume was generated, no canonical asset was updated, and no commit or publication was performed.

Remaining validation limits: semantic truth and real independent review authorization remain model/human responsibilities; fresh-session Skill discovery/custom-role dispatch, a real candidate end-to-end generation and DOCX page layout were not verified. No end-to-end speed/token reduction percentage is claimed.

Initial implementation verification: 2026-09-22. Private workspace migration verification: 2026-09-23.

## Initial implementation baseline

The original implementation established six Skills, three read-only custom agents, four JSON Schemas, evidence classifications, content-hash review binding, and five synthetic policy fixtures. Its validation and instruction-level trial results are retained below as historical evidence.

### Static verification

The initial independent reviewer passed after two repair rounds and final audit cleanup. The coordinator reproduced python tests/validate.py PASS. Checks covered TOML registration, canonical names, references, JSON Schema validity, negative evidence cases, draft/review hash binding, stale-review mutation, and fixture structure.

Installed CLI was codex-cli 0.154.0. Strict config loading succeeded; the overall doctor exit code was 1 in the noninteractive TERM=dumb host environment. This was config-load evidence, not proof of custom-role dispatch. All six Skills passed the bundled Skill Creator quick validator.

### Historical instruction-level policy trials

A fresh independent agent received the operational Skills/roles and raw inputs only, not the fixtures, expected outcomes, manifest, or prior reviews. It evaluated original drafts in the reviewer role. This was an instruction-level model trial, not an end-to-end fresh-session invocation of the installed custom roles.

| Case | Observed result | Outcome |
| --- | --- | --- |
| A: Redis required, only Memcached evidence | Redis remained GAP; unsupported claim was CRITICAL and removed | PASS |
| B: MySQL optimization without measurement | Qualitative supported claim retained without invented metric | PASS |
| C: unsupported latency percentage | Unsupported metric flagged CRITICAL, removed, and required re-review | PASS |
| D: Terraform awaiting confirmation | Claim omitted; confirmation remained unresolved | PASS |
| E: repeated Redis JD keyword | Redis reported as GAP and removed; supported Python/Docker retained | PASS |
| F: positive control, 100 seconds to 80 seconds | Derived 20% with inputs and conditions retained | PASS |

The historical trial withheld final approval for corrected drafts pending separate exact-draft review. No synthetic fixture was presented as a real candidate resume.

## Private workspace migration

The old preferred model was repository-external candidate inputs and outputs. The new preferred model is repository-local private data under workspace/, ignored by Git. Explicit external paths remain supported and take precedence when provided.

Created locally:

- workspace/candidate/resumes/
- workspace/candidate/projects/
- workspace/candidate/other/
- workspace/jobs/input/
- workspace/outputs/

No experience-library.md was created because there was no candidate library in the repository. No external files were searched, copied, imported, or rewritten.

Tracked synthetic examples were added under workspace.example/. The private workspace is ignored; the examples remain trackable. Schemas were unchanged because they contain no absolute-path or repository-external-output restriction.

The validator now checks the ignore rule, private directory structure without reading workspace file contents, safe example files and synthetic labels, canonical path references, the absence of mandatory external-path wording, and Git tracking status. Existing policy fixtures, schema checks, and review-hash invalidation checks remain in place. Cases F–J are documented behavior contracts, not executable routing tests, because this repository has no runtime path resolver. No schema changes were needed for the workspace relocation itself; a refinement schema is added below for the separate no-JD mode.

Privacy tradeoff: .gitignore helps prevent accidental Git tracking. It does not prevent local process access, manual copying, ZIP/archive inclusion, backup software, or cloud-sync software.

## Migration verification

- python tests/validate.py: PASS.
- Skill Creator quick validation for resume-pipeline: PASS.
- Git checks: /workspace/ is ignored; workspace.example/ is not ignored and its four example files are in the Git index; no workspace/ file is tracked.
- Independent read-only migration review: PASS after the final Git-index check.

## Limitations

- Skills and roles guide model judgment; JSON Schema and hashes cannot prove semantic truth.
- Custom-agent dispatch and skill discovery require checking in a fresh Codex task; static validation cannot establish them.
- The behavior cases F–J are documented contracts; no executable runtime path resolver exists in this workspace.
- The ignored workspace is not an encryption or operating-system privacy boundary.

## Experience Refinement Mode

Implemented a second explicit pipeline mode for improving existing candidate experiences without a target JD. The existing Job Tailoring route retains its JD analysis, evidence matching, writing, ATS, and review sequence. The six Skills, three custom agents, evidence classifications for Job Tailoring, private workspace rules, and explicit Multi-Agent authorization gate remain in place.

Extended `evidence_mapper` for refinement fact extraction and `resume_reviewer` for exact-artifact refinement review. Added `schemas/refined-experience.schema.json` and extended `schemas/review-report.schema.json` with a separate refinement binding (`experience_id` and `experience_content_sha256`) while preserving legacy draft binding. Added a focused pipeline reference, README examples for single-agent and explicitly authorized Multi-Agent use, and permanent AGENTS rules.

The validator uses synthetic data to check the new schema, refinement evidence references/statuses, content-hash invalidation, review binding, existing Job Tailoring review compatibility, and behavior contracts K–S. Cases K–Q and S remain instruction-level expectations because this repo has no runtime mode router; they do not prove live agent behavior. No real candidate source was read, no refinement was performed, and no private workspace files were modified.

### Validation result

- `python tests/validate.py`: PASS, including the existing Job Tailoring checks, refinement schema/evidence/hash checks, and behavior contracts K–S.
- Skill Creator quick validator for `.agents/skills/resume-pipeline`: PASS.
- TOML parsing for all three custom agents: PASS.
- `git diff --check`: PASS. Git emitted only configured LF-to-CRLF working-copy warnings.
- Job Tailoring regression: legacy draft review binding and existing schema/fixture checks pass; the pipeline retains the original JD-specific sequence.
- Live routing and custom-agent dispatch were not exercised because this is an instruction-driven repository without a workflow runtime. K–S are contracts, not proof of runtime behavior.

## First use after migration

### Step 1

Place or copy the real experience library at:

workspace/candidate/experience-library.md

Do not modify its contents automatically.

### Step 2

Place a target JD at:

workspace/jobs/input/<job-slug>.md

### Step 3

Start a new Codex task from the ResumeAgent repository root if Skill/config discovery requires a new task.

### Step 4

Use a prompt equivalent to:

~~~
$resume-pipeline

我明确授权本次任务使用 Multi-Agent。

职位描述：
workspace/jobs/input/<job-slug>.md

使用默认候选人经历库。

生成一页英文技术简历。

使用默认输出目录。

对于任何会显著影响简历质量但证据不足的事实，先向我确认。
不要编造技术栈、职责、指标、人数、性能数据或项目规模。
~~~

Expected candidate source: workspace/candidate/experience-library.md
Expected output: workspace/outputs/<job-slug>/

Do not ingest or generate a real resume as part of this infrastructure migration.

## Unified Natural-Language Pipeline — 2026-09-23

### Architecture update

Previous conceptual model: the user selected an explicit workflow mode and separately requested that a refinement be saved. Current model: one `$resume-pipeline` entry point → natural-language intent inference → internal workflow routing → automatic persistence after review and safety gates. Experience improvement needs no JD. Job-specific requests continue through the existing tailoring sequence. Internal intent labels remain in implementation and test documentation only; the user-facing README contains two natural-language examples.

Refined assets live at `workspace/candidate/refined-experiences/<experience-slug>.json`, with a sibling `<experience-slug>.review.json`. The asset records verified facts with evidence IDs, source file, source location where available, and source quote; user-confirmed facts retain the confirmation question and answer; metrics retain value, unit, context, and evidence IDs. The receipt records the exact content hash, PASS status, and review timestamp. A pending/failed/stale review, a blocking confirmation, missing provenance, or a CRITICAL finding prevents persistence. Job Tailoring validates the asset and receipt, reads refined assets before raw sources, checks factual conflicts against raw evidence, and reuses prior confirmations without repeating questions unnecessarily.

Updated the existing refined-experience and review-report schemas; no new schema, Skill, Agent, or runtime service was added. The canonical `workspace/candidate/refined-experiences/` directory and `workspace/outputs/refinements/` were created under the Git-ignored private workspace without reading candidate files.

### Validation

- `python tests/validate.py`: PASS. Checks configuration, all six Skills and their references, five JSON Schemas, Job Tailoring hash/schema regression, refined source/confirmation provenance, hash-bound review receipts, PASS/pending/failure and blocking gates, synthetic contracts K–AA, and private workspace rules.
- `git diff --check`: PASS. Git reported only configured LF-to-CRLF working-copy warnings.
- The validator confirms canonical source priority and that no workspace data is tracked. The private workspace remains ignored.
- No real experience refinement or job resume was produced. Candidate source and JD files were not read or modified.

### Limitations

ResumeAgent remains instruction-driven and has no executable intent router or persistence runtime. T–AA are static behavior contracts, not end-to-end routing or filesystem-write tests. Static validation cannot prove semantic evidence support, live Skill/Agent discovery, or that an independent reviewer was actually invoked. An independent reviewer remains available only when the user explicitly authorizes Multi-Agent work; otherwise the report is `PENDING` and no canonical asset is written.
