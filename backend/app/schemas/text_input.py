"""Validation shared by every endpoint that accepts copy (optimize, generate)."""

PLACEHOLDER_VALUES = frozenset(
    {"string", "text", "sample", "example", "placeholder", "your text", "enter text", "lorem ipsum"}
)


def normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.split())
    return normalized or None


def reject_placeholder(value: str | None, field_name: str) -> None:
    if value is not None and value.strip().lower() in PLACEHOLDER_VALUES:
        raise ValueError(f"{field_name} must contain real content, not placeholder text")
