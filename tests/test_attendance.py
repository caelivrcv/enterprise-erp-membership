from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from erp.core.errors import DomainError
from erp.hr.domain import calculate
from erp.hr.models import Attendance
from erp.hr.service import clock_in, clock_out, review
from erp.platform.security import Actor


@pytest.mark.parametrize(
    "offset,elapsed,expected",
    [(0, 540, (480, 0, 0)), (4, 540, (480, 0, 0)), (12, 570, (510, 12, 30)), (-20, 30, (0, 0, 0))],
)
def test_attendance_calculations(offset, elapsed, expected):
    start = datetime(2026, 1, 1, 14, tzinfo=UTC)
    at = start + timedelta(minutes=offset)
    result = calculate(at, at + timedelta(minutes=elapsed), start, 540, 60, 5)
    assert (result.worked, result.late, result.overtime) == expected


def test_aware_timestamp_and_invalid_duration():
    at = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(DomainError):
        calculate(at, at - timedelta(seconds=1), at, 480, 0, 0)
    with pytest.raises(DomainError):
        calculate(at.replace(tzinfo=None), at, at, 480, 0, 0)
    with pytest.raises(DomainError):
        calculate(at, at + timedelta(hours=25), at, 480, 0, 0)


def test_dst_elapsed_uses_actual_instants():
    zone = ZoneInfo("America/New_York")
    at = datetime(2026, 3, 8, 1, tzinfo=zone)
    out = datetime(2026, 3, 8, 4, tzinfo=zone)
    assert calculate(at, out, at, 480, 0, 0).worked == 120


def test_attendance_full_workflow_and_shift_snapshot(factory, data):
    from erp.hr.models import Shift

    actor = data["actor"]
    at = datetime(2026, 1, 5, 14, 12, tzinfo=UTC)
    with factory.begin() as db:
        attendance = clock_in(db, actor, data["employee"].id, at)
        attendance_id = attendance.id
    with factory.begin() as db:
        db.get(Shift, data["shift"].id).break_minutes = 0
        record = clock_out(db, actor, attendance_id, at + timedelta(hours=9, minutes=30))
        assert record.worked_minutes == 510 and record.late_minutes == 12 and record.overtime_minutes == 30
        review(db, actor, attendance_id, "approved", "Checked shift")
    with factory.begin() as db:
        with pytest.raises(DomainError, match="Only pending"):
            review(db, actor, attendance_id, "rejected", "Repeated")
    with factory() as db:
        assert db.get(Attendance, attendance_id).status == "approved"


def test_duplicate_clockin_and_self_review(factory, data):
    employee_actor = Actor(data["users"]["employee"].id, data["org"].id, "attendance_supervisor")
    at = datetime(2026, 1, 5, 14, tzinfo=UTC)
    with factory.begin() as db:
        record = clock_in(db, employee_actor, data["employee"].id, at)
        with pytest.raises(DomainError, match="already"):
            clock_in(db, employee_actor, data["employee"].id, at)
        clock_out(db, employee_actor, record.id, at + timedelta(hours=8))
        with pytest.raises(DomainError, match="different supervisor"):
            review(db, employee_actor, record.id, "approved", "Self review")


def test_naive_timestamp_rejected_at_api(client, headers, data, url):
    response = client.post(
        url + "/attendance/clock-in",
        headers=headers,
        json={"employee_id": data["employee"].id, "at": "2026-01-01T09:00:00"},
    )
    assert response.status_code == 422
