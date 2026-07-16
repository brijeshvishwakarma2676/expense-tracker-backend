import calendar
import re
from datetime import date, datetime, timezone

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def utc_now() -> datetime:
    """Naive UTC now, safe to store in a MySQL DATETIME column (no tz info)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string with a Z suffix, per §9/§16.6."""
    return utc_now().isoformat(timespec="seconds") + "Z"


def as_utc_iso(value: datetime) -> str:
    """A naive-UTC DATETIME value (as read back from the DB) rendered with a Z suffix."""
    return value.isoformat(timespec="seconds") + "Z"


def current_month_str() -> str:
    return utc_now().strftime("%Y-%m")


def is_valid_month_str(month: str) -> bool:
    return bool(MONTH_PATTERN.match(month))


def parse_month(month: str) -> date:
    """"YYYY-MM" -> first-of-month DATE. Caller must validate with is_valid_month_str first."""
    year, mon = month.split("-")
    return date(int(year), int(mon), 1)


def format_month(d: date) -> str:
    return d.strftime("%Y-%m")


def month_bounds(first_of_month: date) -> tuple[date, date]:
    """(first day, last day) of the calendar month containing first_of_month."""
    last_day = calendar.monthrange(first_of_month.year, first_of_month.month)[1]
    return first_of_month, first_of_month.replace(day=last_day)


def shift_month(first_of_month: date, delta: int) -> date:
    """first_of_month shifted by `delta` calendar months (may be negative)."""
    month_index = first_of_month.month - 1 + delta
    year = first_of_month.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)
