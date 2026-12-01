"""Shared error type for artifact and workspace gates."""


class ArtifactValidationError(ValueError):
    """Artifact cannot safely cross the requested validation gate."""
