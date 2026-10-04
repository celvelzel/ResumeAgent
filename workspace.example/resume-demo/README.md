# Synthetic template inputs

The cn/en JSON files are invented candidates and provenance, never real candidate material. Public review reports use PENDING without reviewed_at; no actual independent review is claimed. Rendering tests create separate synthetic PASS receipts strictly as test fixtures.

From the repository root, use the project Python environment:

~~~powershell
.\.venv\Scripts\python.exe -m scripts.render_resume --draft workspace.example/resume-demo/cn/synthetic-draft.json --catalog workspace.example/resume-demo/cn/synthetic-catalog.json --review workspace.example/resume-demo/cn/synthetic-review.json --output-dir workspace/outputs/template-preview-cn --preview
~~~

For English, use en and a different output directory. Outputs must be new. Inspect every PDF PNG; the editable DOCX remains visually unverified without a suitable converter. Preview visual acceptance does not change PENDING to PASS.
