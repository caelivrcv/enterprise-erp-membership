from sqlalchemy import func, select

from erp.accounting.domain import validate_lines
from erp.accounting.models import Account, Journal, JournalLine
from erp.core.errors import require
from erp.platform.security import audit, scoped


def post(db, actor, memo, lines, source=None, reversal_of=None, internal=False):
    if not internal:
        actor.check("accounting")
    validate_lines(lines)
    for line in lines:
        scoped(db, Account, actor, line["account_id"])
    journal = Journal(
        org_id=actor.org_id, memo=memo, source=source, posted_by=actor.user_id, reversal_of=reversal_of
    )
    db.add(journal)
    db.flush()
    for line in lines:
        db.add(JournalLine(org_id=actor.org_id, journal_id=journal.id, **line))
    db.flush()
    audit(db, actor, "journal.posted", journal.id, source=source)
    return journal


def reverse(db, actor, journal_id):
    actor.check("accounting")
    journal = scoped(db, Journal, actor, journal_id, lock=True)
    require(journal.reversal_of is None, "invalid_reversal", "A reversal cannot itself be reversed.")
    require(
        not db.scalar(
            select(Journal.id).where(Journal.org_id == actor.org_id, Journal.reversal_of == journal.id)
        ),
        "already_reversed",
        "This entry has already been reversed.",
    )
    lines = db.scalars(
        select(JournalLine).where(JournalLine.org_id == actor.org_id, JournalLine.journal_id == journal.id)
    ).all()
    reversal = post(
        db,
        actor,
        "Reversal: " + journal.memo[:180],
        [
            {"account_id": x.account_id, "debit_cents": x.credit_cents, "credit_cents": x.debit_cents}
            for x in lines
        ],
        reversal_of=journal.id,
    )
    audit(db, actor, "journal.reversed", journal.id, reversal_id=reversal.id)
    return reversal


def ledger(db, actor):
    actor.check("accounting")
    query = (
        select(
            Account.id,
            Account.code,
            Account.name,
            Account.kind,
            func.coalesce(func.sum(JournalLine.debit_cents), 0).label("debit_cents"),
            func.coalesce(func.sum(JournalLine.credit_cents), 0).label("credit_cents"),
        )
        .outerjoin(
            JournalLine, (JournalLine.account_id == Account.id) & (JournalLine.org_id == Account.org_id)
        )
        .where(Account.org_id == actor.org_id)
        .group_by(Account.id)
        .order_by(Account.code)
    )
    rows = [dict(x) for x in db.execute(query).mappings()]
    for row in rows:
        row["balance_cents"] = row["debit_cents"] - row["credit_cents"]
    return rows
