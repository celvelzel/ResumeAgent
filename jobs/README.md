# Job descriptions

For normal local use, place target job descriptions in `workspace/jobs/input/`, usually as `workspace/jobs/input/<job-slug>.md`. This directory is private and Git-ignored. Job descriptions are read-only evidence inputs: extract requirements and terminology, but never treat them as proof of candidate experience.

The pipeline uses a JD path or text the user provides. It asks when no target JD is identified; it does not choose an input file automatically.