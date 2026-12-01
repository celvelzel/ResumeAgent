"""One audit timestamp format for run records and persisted receipts."""
from datetime import datetime, timezone


def timestamp():
    """Timezone-aware UTC timestamp used by audit records."""
    return datetime.now(timezone.utc).isoformat()
