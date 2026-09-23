# ResumeAgent example workspace

This directory contains synthetic examples for understanding ResumeAgent paths and formats. It is safe to track; do not copy real candidate or job data here.

Mapping:

- `workspace.example/` → safe tracked examples
- `workspace/` → real private local data, ignored by Git

The private runtime workspace is where normal local use stores candidate sources, job descriptions, and generated artifacts. `.gitignore` helps prevent accidental Git tracking. It is not encryption and does not restrict local processes, manual copying, archives, backup software, or cloud-sync software.

The examples are not candidate evidence and must never be selected automatically by the pipeline.

Job tailoring defaults to `workspace/outputs/<job-slug>/`. Experience refinement defaults to `workspace/outputs/refinements/<experience-slug>/`; no JD is required for that mode.
