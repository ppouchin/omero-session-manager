from typing import Any


def minutes_to_millis(value: Any) -> int:
    """Convert an optional number of minutes to milliseconds (0 = server default)."""
    if value in (None, ""):
        return 0
    try:
        minutes = float(value)
    except (TypeError, ValueError):
        raise ValueError("Timeouts must be numbers of minutes")
    return int(minutes * 60000)


def timeout_update_millis(value: Any) -> int | None:
    """
    Like minutes_to_millis, but None means "leave unchanged".
    """
    if value in (None, ""):
        return None
    millis = minutes_to_millis(value)
    return millis
