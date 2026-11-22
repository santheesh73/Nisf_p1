from datetime import UTC, datetime


def utc_now() -> datetime:
    """Timezone-aware current UTC time."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    return utc_now().isoformat()
