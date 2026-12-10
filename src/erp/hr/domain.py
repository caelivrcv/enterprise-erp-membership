from dataclasses import dataclass
from datetime import UTC, datetime

from erp.core.errors import require


@dataclass(frozen=True)
class AttendanceTotals:
    worked: int
    late: int
    overtime: int


def calculate(
    clock_in: datetime,
    clock_out: datetime,
    scheduled_start: datetime,
    scheduled_minutes: int,
    break_minutes: int,
    grace_minutes: int,
) -> AttendanceTotals:
    require(
        all(x.tzinfo is not None for x in (clock_in, clock_out, scheduled_start)),
        "timezone_required",
        "Attendance timestamps must include a timezone.",
        422,
    )
    clock_in, clock_out, scheduled_start = (x.astimezone(UTC) for x in (clock_in, clock_out, scheduled_start))
    require(clock_out >= clock_in, "invalid_clock_out", "Clock-out must follow clock-in.", 422)
    elapsed = int((clock_out - clock_in).total_seconds() // 60)
    require(elapsed <= 1440, "attendance_too_long", "An attendance session cannot exceed 24 hours.", 422)
    worked = max(0, elapsed - break_minutes)
    lateness = max(0, int((clock_in - scheduled_start).total_seconds() // 60))
    return AttendanceTotals(
        worked,
        lateness if lateness > grace_minutes else 0,
        max(0, worked - (scheduled_minutes - break_minutes)),
    )
