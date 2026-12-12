# Runtime operations

Python tools validate, render and record runs. They do not choose candidate facts, route user intent or grant independent review. Use one Python 3.11+ runtime with requirements.txt. Run preflight early using representative Chinese text for a Chinese task. Missing packages/fonts block exports. Poppler's `pdftoppm` writes PDF page PNGs when it is installed; without it the bundled pypdfium2 rasterizer (required by pdfplumber) writes the same one-image-per-page set, so pages stay inspectable either way. DOCX visual acceptance needs a converter. The project ships `scripts/presentation/docx_convert.py`; the local web bridge uses it by default and `RESUMEAGENT_DOCX_CONVERTER` names a different one. Direct command-line calls pass the converter with `--converter`. A converter must accept `--headless --convert-to pdf --outdir <dir> <file>` and write `<stem>.pdf` into that directory; a converter given as a `.py` file runs with the current interpreter. Nothing is discovered automatically, so a desktop install is never used unless it is named. Never silently switch interpreters.

## Canonical content hash

`content_sha256` is SHA-256 over UTF-8 JSON serialized with `ensure_ascii=True`, sorted keys, separators `,` and `:`, and `allow_nan=False`, after omitting only the top-level `content_sha256` field. Use the shared `canonical_hash` helper rather than a local reimplementation; it is what every review, receipt and snapshot binds against.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.preflight --text "简历 Resume"
.\.venv\Scripts\python.exe -m scripts.run_state start --output-root workspace/outputs/example-job --input workspace/candidate/experience-library.md --input workspace/jobs/input/example-job.md
~~~

Use returned run_dir. Refinement output-root is workspace/outputs/refinements/<experience-slug>/. Register every source used: reviewed JSON/receipt, related raw files and confirmations. Read only canonical or explicitly supplied sources; never copy private materials into fixtures.

When focused discovery finds more relevant files, use run_state register --run-dir <run-dir> --input <source-path> (repeat --input for each). Registration preserves existing inputs and invalidates prior stages, so a newly discovered source cannot inherit an old review. Revalidate evidence and complete stages again.

Keep distinct revisions such as resume-draft-r01.json/r02.json. Standard artifacts: evidence-catalog.json, evidence-map.json for jobs, source-evidence.json for refinement, discovery.md, structured draft, quality-plan.json, content-quality-report.json, revision-notes.md, review-report.json and exports/<presentation-id>/. Raw candidates/JDs remain read-only.

Mark evidence, discovery, draft, quality, review, presentation, then optional persist stages. Each needs an artifact inside the run; manifest records byte hashes, measured time and append-only events. A COMPLETE stage records its artifacts and their hashes; it does not mean the stage passed its own review or acceptance gate. A completed review step can be PENDING or FAIL and does not authorize delivery. Document skipped discovery/formatting in audit artifacts.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.run_state status --run-dir <run-dir> --refresh
.\.venv\Scripts\python.exe -m scripts.run_state complete --run-dir <run-dir> --stage evidence --artifact <run-dir>/evidence-catalog.json --elapsed-seconds 2.3
.\.venv\Scripts\python.exe -m scripts.validate_artifacts job --draft <run-dir>/resume-draft-r01.json --catalog <run-dir>/evidence-catalog.json --map <run-dir>/evidence-map.json --review <run-dir>/review-report.json --require-pass
.\.venv\Scripts\python.exe -m scripts.content_quality --draft <run-dir>/resume-draft-r01.json --catalog <run-dir>/evidence-catalog.json --plan <run-dir>/quality-plan.json --out <run-dir>/content-quality-report.json
~~~

For refinement use validate_artifacts refinement --asset ... --review ... --require-pass. New wording/order needs new review. Job receipt v2 binds catalog/map snapshots as well as draft. Single-agent work gets PENDING without reviewed_at and only marked previews.

Status compares registered source/completed artifact bytes. Invalidation rules:

| Change | Invalidated stages |
| --- | --- |
| A registered input file changed | evidence and every later stage |
| A newly registered source was added | evidence and every later stage |
| An evidence, draft, quality or review artifact changed | that stage and every later stage |
| A presentation artifact changed | presentation and later stages only; the text review is kept, visual acceptance must be redone |

Missing inputs block resume. Complete/revalidate preceding stages before recording later ones.

Optional cache_index/cached_index APIs store indices inside a run, with explicit source/receipt/raw-source dependencies and index hashes. Register every dependency. Unrelated unchanged sources can retain their cache entries. Hits never replace conflict checks, load_reviewed_asset or new text review. Reads/hits/revisions/optional measured token totals are diagnostic; no speed percentage is promised without an end-to-end baseline.

`run_state complete` records the measured counters the manifest keeps: `--elapsed-seconds`, `--source-reads`, `--rewrite-rounds` and `--token-usage`. They are optional and never a gate.

persist_refinement requires current human authorization, full provenance, resolved blocking confirmations and exact PASS. Backups stay under working outputs/persistence-history. Ordinary write exceptions roll back the pair; reader locks prevent reuse during replacement. Termination may leave a lock/temp file: inspect backups and both hashes, recover a consistent pair, then manually remove the lock. Power-loss atomicity is not guaranteed.
