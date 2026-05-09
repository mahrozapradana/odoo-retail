import pytz
from datetime import datetime, timedelta


def seconds_until_next_midnight(timezone_name: str) -> int:
    tz = pytz.timezone(timezone_name)
    now = datetime.now(tz)
    next_midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((next_midnight - now).total_seconds())
