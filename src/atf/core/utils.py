import logging
from datetime import datetime, timezone

# Configure base logging for the ATF library
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("atf")

def parse_timestamp(ts_str: str) -> datetime:
    """
    Parses an ISO-8601 timestamp string into a timezone-aware datetime object.
    Supports 'Z' suffix, timezone offsets, and falls back to current UTC time.
    """
    if not ts_str:
        return datetime.now(timezone.utc)
    try:
        # Normalize 'Z' to UTC offset
        if ts_str.endswith('Z'):
            ts_str = ts_str[:-1] + '+00:00'
        return datetime.fromisoformat(ts_str)
    except Exception as e:
        logger.warning(f"Failed to parse timestamp '{ts_str}': {e}. Using current UTC time.")
        return datetime.now(timezone.utc)
