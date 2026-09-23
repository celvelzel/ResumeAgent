# Validation

Requires Python 3.11+ with `jsonschema` and `PyYAML`. Install prerequisites when needed with `python -m pip install jsonschema PyYAML`, then run `python tests/validate.py`. It validates registration TOML, skill frontmatter and references, JSON schemas, and fixture structure. The fixture checks are deterministic policy examples, not proof of model behavior, custom-agent discovery, or independent review.
