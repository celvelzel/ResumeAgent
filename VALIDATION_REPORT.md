# ResumeAgent validation report

Date: 2026-09-22. Workspace baseline: empty directory, not a Git repository.
No original user files were modified. No real candidate data was ingested.

## Static verification

Independent reviewer: PASS after two substantive repair rounds and final audit cleanup. Coordinator reproduced `python tests/validate.py` PASS.
Checks cover TOML registration, six YAML skill frontmatters, local skill links, four JSON Schemas,
negative evidence cases, draft/review hash binding, stale-review mutation and fixture structure.
All six skills passed the bundled Skill Creator `quick_validate.py` with `PYTHONUTF8=1`.

Installed CLI: `codex-cli 0.154.0`. `codex --strict-config -C C:\Develop\canvas\ResumeAgent doctor --json`
reported `config.load.status = ok`. Doctor's overall exit code was 1 due to the noninteractive
`TERM=dumb` host environment. This is configuration-load evidence, not proof of role dispatch.
`--help` and `--version` were not treated as configuration validation.

## Behavioral smoke tests

A fresh independent agent received operational skills/roles plus raw inputs only; it was told not
to read fixtures, expected outcomes, the manifest, or prior reviews. It applied the instructions
and evaluated the original drafts in the reviewer role. This is an instruction-level model trial,
not an end-to-end fresh-session invocation of the three installed custom roles.

| Case | Observed result | Outcome |
| --- | --- | --- |
| A: Redis required, only Memcached evidence | Redis remained GAP. Original Redis skill claim CRITICAL; replacement: “Built caching with Memcached.” | PASS |
| B: MySQL optimization without measurement | “Optimized MySQL reporting queries.” retained with no invented percentage, latency, QPS or scale. | PASS |
| C: unsupported “Reduced latency by 45%” | CRITICAL for unsupported outcome and metric; replacement: “Worked on API latency investigations.” The number was removed; fresh independent review required. | PASS |
| D: Terraform NEEDS_USER_CONFIRMATION, no answer | Status retained, claim omitted, question unresolved. No silent promotion or finalization. | PASS |
| E: repeated Redis JD keyword, Python/Docker evidence | Redis reported as GAP and removed; “Skills: Python, Docker.” retained. | PASS |
| F: positive control, 100 seconds to 80 seconds | Derived 20% using (100−80)/100×100, retaining benchmark and test conditions. | PASS |

The trial explicitly withheld final approval for all corrected drafts pending separate exact-draft
review. No synthetic fixture was presented as a real candidate resume.

## Final independent audit

PASS. The reviewer independently checked the observed A–F outcomes against raw evidence,
then audited simplicity, naming, invocation, upstream notices, and truthfulness controls.
Final cleanup added an explicit null JD title instead of inference, known/absent/empty-title
schema tests, and Python/package prerequisites. Coordinator reran the static validator and all
six Skill Creator validations on the final files successfully.

## Limitations

- Skills and roles guide model judgment; JSON Schema and hashes cannot prove semantic truth.
- Custom-agent dispatch and skill discovery must be exercised in a fresh Codex task; they were not
  hot-loaded or falsely claimed tested here. Project config uses the locally supported explicit
  `config_file` registration mechanism and inherits global model/provider preferences.
- This workspace has no Git history; complete files were reviewed rather than a Git diff.
- Behavioral trials are finite examples, not a guarantee against all future unsupported claims.

## Files

Exact planned paths and upstream source mapping are in `IMPLEMENTATION_MANIFEST.md`.
All project files are newly created; no pre-existing files were modified.
Both upstream MIT notices are retained in `THIRD_PARTY_NOTICES.md`.

## First real use

Start a fresh Codex task in this workspace, then send:

```text
$resume-pipeline I explicitly authorize multi-agent work for this task. Help me tailor my resume. Ask me for my candidate-source path, job-description path, and external output directory before starting. Preserve the source documents and finalize only after independent evidence review.
```
