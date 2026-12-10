from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from erp.core.errors import require
from erp.core.types import now
from erp.hr.domain import calculate
from erp.hr.models import Attendance, Department, Employee, Position, Shift
from erp.platform.models import Organization
from erp.platform.security import audit, scoped


def create_employee(db, actor, data):
    actor.check("hr")
    for model, key in ((Department, "department_id"), (Position, "position_id"), (Shift, "shift_id")):
        scoped(db, model, actor, getattr(data, key))
    entity = Employee(org_id=actor.org_id, **data.model_dump())
    db.add(entity)
    db.flush()
    audit(db, actor, "employee.created", entity.id)
    return entity


def clock_in(db, actor, employee_id, at=None):
    employee = scoped(db, Employee, actor, employee_id, lock=True)
    if not actor.allows("attendance"):
        require(employee.user_id == actor.user_id, "forbidden", "You can only clock yourself in.", 403)
        require(at is None, "forbidden", "Self-service uses the server clock.", 403)
    require(
        not db.scalar(
            select(Attendance.id).where(
                Attendance.org_id == actor.org_id,
                Attendance.employee_id == employee.id,
                Attendance.clock_out.is_(None),
            )
        ),
        "already_clocked_in",
        "This employee already has an open attendance session.",
    )
    timestamp = at or now()
    require(timestamp.tzinfo is not None, "timezone_required", "Include a timezone.", 422)
    require(
        timestamp <= now() + timedelta(minutes=1),
        "future_attendance",
        "Clock-in cannot be in the future.",
        422,
    )
    shift = scoped(db, Shift, actor, employee.shift_id)
    zone = ZoneInfo(db.get(Organization, actor.org_id).timezone)
    local = timestamp.astimezone(zone)
    scheduled = datetime.combine(local.date(), shift.starts_at, zone)
    # Pick the closest scheduled start, including overnight shifts.
    scheduled = min(
        (scheduled - timedelta(days=1), scheduled, scheduled + timedelta(days=1)),
        key=lambda candidate: abs((local - candidate).total_seconds()),
    )
    record = Attendance(
        org_id=actor.org_id,
        employee_id=employee.id,
        clock_in=timestamp,
        scheduled_start=scheduled.astimezone(UTC),
        scheduled_minutes=shift.scheduled_minutes,
        break_minutes=shift.break_minutes,
        grace_minutes=shift.grace_minutes,
    )
    db.add(record)
    db.flush()
    audit(db, actor, "attendance.clocked_in", record.id)
    return record


def clock_out(db, actor, attendance_id, at=None):
    record = scoped(db, Attendance, actor, attendance_id, lock=True)
    employee = scoped(db, Employee, actor, record.employee_id)
    if not actor.allows("attendance"):
        require(
            employee.user_id == actor.user_id and at is None,
            "forbidden",
            "You can only clock yourself out.",
            403,
        )
    require(record.status == "open", "invalid_transition", "Only open attendance can be clocked out.")
    timestamp = at or now()
    require(timestamp.tzinfo is not None, "timezone_required", "Include a timezone.", 422)
    require(
        timestamp <= now() + timedelta(minutes=1),
        "future_attendance",
        "Clock-out cannot be in the future.",
        422,
    )
    totals = calculate(
        record.clock_in,
        timestamp,
        record.scheduled_start,
        record.scheduled_minutes,
        record.break_minutes,
        record.grace_minutes,
    )
    record.clock_out, record.status = timestamp, "pending"
    record.worked_minutes, record.late_minutes, record.overtime_minutes = (
        totals.worked,
        totals.late,
        totals.overtime,
    )
    audit(db, actor, "attendance.clocked_out", record.id, worked=totals.worked)
    return record


def review(db, actor, attendance_id, decision, note):
    actor.check("attendance")
    record = scoped(db, Attendance, actor, attendance_id, lock=True)
    require(record.status == "pending", "invalid_transition", "Only pending attendance can be reviewed.")
    require(decision in {"approved", "rejected"}, "invalid_decision", "Choose approved or rejected.", 422)
    require(
        scoped(db, Employee, actor, record.employee_id).user_id != actor.user_id,
        "self_approval",
        "A different supervisor must review your attendance.",
        403,
    )
    record.status, record.review_note, record.reviewer_id = decision, note, actor.user_id
    audit(db, actor, "attendance." + decision, record.id, note=note)
    return record
