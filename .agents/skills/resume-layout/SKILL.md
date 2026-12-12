---
name: resume-layout
description: Render structured evidence-linked resume drafts through reusable Chinese and English templates and verify each output format without rewriting claims.
---

This internal presentation stage belongs to [resume-pipeline](../resume-pipeline/SKILL.md), the only user-facing entry. It owns visual acceptance for each output format; command syntax and run continuation live in [runtime operations](../resume-pipeline/references/runtime-operations.md), and review validity in [the evidence contract](../resume-pipeline/references/evidence-contract.md). Use it after drafting/review or for a marked pending preview. Do not discover facts, tailor wording, add keywords or silently shorten content.

Read the exact v2 draft, full catalog, optional map and bound review. All candidate text is a claim referenced by header/section/entry IDs, rendered exactly once. V1 needs a new structured draft and fresh review; never infer sections from claim positions.

Default to [cn-tech-clean](../../../templates/cn-tech-clean.json) for zh-CN or [en-classic](../../../templates/en-classic.json) for en. Shared settings: A4 single column, body 10.5/11 pt, clear name/section hierarchy, independently aligned dates, hanging bullets and restrained rules. Respect user preferences within legibility/evidence constraints.

Choose the optional [cn-v6](../../../templates/cn-v6.json) with `--template cn-v6` for the centered Chinese header and blue section tabs. Add `--photo <file>` only with a specifically selected JPEG or PNG for this template. Review the crop and clearance in each rendered format. Changing the photo keeps the text review and requires fresh visual acceptance.

For V6 drafts, use `subtitle_after_contacts` to review the name, contact information and subtitle in the intended reading order. For education, reference the school with `title_claim_id` and the degree with `qualification_claim_id` when each has evidence. Keep the date as its own claim. The renderer aligns these fields when they fit, and stacks long fields in the same order.

Run preflight with selected text. Record actual font/fallback and verify used codepoints. Missing glyphs block export. Template version/settings/hash live outside content; style edits retain text review and invalidate visual acceptance.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.render_resume --draft <run-dir>/resume-draft-r01.json --catalog <run-dir>/evidence-catalog.json --map <run-dir>/evidence-map.json --review <run-dir>/review-report.json --output-dir <run-dir>/exports/clean-v1
~~~

Use --preview when review is PENDING or absent. Both formats visibly say NOT FINAL / REVIEW PENDING. FAIL/BLOCKED cannot export. Normal export needs current PASS and shared validation, and produces files for visual acceptance. New output directories preserve previous exports.

Use PDF/documents artifact skills for render/inspection when available. Inspect every PDF PNG page and `presentation-report.json`: coverage/order, page count, size, bounds, possible overlap, glyphs and whitespace. Page images come from Poppler when present and otherwise from the bundled pypdfium2 rasterizer, so every rendered PDF has one image per page. DOCX text/format checks do not verify layout. `formats.docx.layout_audit` is a font-metric estimate measured on the written DOCX: it gives the estimated page count, the text area and the paragraphs that do not fit, and it is not a render. The project ships `scripts/presentation/docx_convert.py`, and the local web bridge uses it by default; direct calls add `--converter <executable>` (the same project script or another that accepts the headless contract). The tool converts the DOCX, checks the rendered pages for coverage, order and bounds, writes `<stem>-docx.pdf` with its page images, and sets `visual_qa` to RENDERED. Without a converter visual_qa stays UNVERIFIED and the format is not delivered as accepted. RENDERED means the pages were produced and machine-checked, not that a person approved them. Follow artifact-skill rules for bundled LibreOffice; never silently use a desktop install.

Record actual acceptance per format, inspected page numbers, artifact hashes and limitations after inspection. Delivery needs current text review and visual PASS for the delivered format. A pending preview retains pending status after visual QA.

Content shortage goes first to [completeness](../resume-pipeline/references/content-completeness.md), then normal spacing/font adjustment. Excess content goes to evidence-based selection; never drop a reviewed claim or shrink below readable bounds to force one page. Long tokens and entries may span pages. Wording, selected-claim or content-order edits return to drafting, new hash and review.
