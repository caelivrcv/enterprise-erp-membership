import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from erp.accounting.models import Journal, JournalLine
from erp.accounting.service import post, reverse
from erp.core.errors import DomainError


def lines(data):
    return [
        {"account_id": data["accounts"]["1000"], "debit_cents": 5000, "credit_cents": 0},
        {"account_id": data["accounts"]["4000"], "debit_cents": 0, "credit_cents": 5000},
    ]


def test_post_and_reverse_are_balanced_immutable_and_audited(factory, data):
    with factory.begin() as db:
        journal = post(db, data["actor"], "Test posting", lines(data))
        original_id = journal.id
    with factory.begin() as db:
        reversal = reverse(db, data["actor"], original_id)
        assert reversal.reversal_of == original_id
    with factory() as db:
        assert (
            db.scalar(select(func.sum(JournalLine.debit_cents)))
            == db.scalar(select(func.sum(JournalLine.credit_cents)))
            == 10000
        )
    with pytest.raises(DomainError, match="already"):
        with factory.begin() as db:
            reverse(db, data["actor"], original_id)
    with pytest.raises(DomainError, match="itself"):
        with factory.begin() as db:
            reverse(db, data["actor"], reversal.id)
    for statement in (
        "UPDATE journals SET memo='tampered' WHERE id=:id",
        "DELETE FROM journals WHERE id=:id",
    ):
        with pytest.raises(IntegrityError):
            with factory.begin() as db:
                db.execute(text(statement), {"id": original_id})
    with pytest.raises(IntegrityError):
        with factory.begin() as db:
            db.add(
                JournalLine(
                    org_id=data["org"].id,
                    journal_id=original_id,
                    account_id=data["accounts"]["1000"],
                    debit_cents=1,
                    credit_cents=0,
                )
            )


def test_unbalanced_entry_rejected_without_side_effects(factory, data):
    bad_lines = lines(data)
    bad_lines[0]["debit_cents"] = 4000
    with pytest.raises(DomainError, match="equal"):
        with factory.begin() as db:
            post(db, data["actor"], "Bad", bad_lines)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Journal)) == 0


def test_database_itself_rejects_empty_or_unbalanced_journal(factory, data):
    with pytest.raises(IntegrityError):
        with factory.begin() as db:
            db.add(
                Journal(org_id=data["org"].id, memo="Empty direct insertion", posted_by=data["actor"].user_id)
            )
    with pytest.raises(IntegrityError):
        with factory.begin() as db:
            journal = Journal(
                org_id=data["org"].id, memo="Unbalanced direct insertion", posted_by=data["actor"].user_id
            )
            db.add(journal)
            db.flush()
            db.add(
                JournalLine(
                    org_id=data["org"].id,
                    journal_id=journal.id,
                    account_id=data["accounts"]["1000"],
                    debit_cents=100,
                    credit_cents=0,
                )
            )


def test_cross_tenant_journal_account_rejected(factory, data):
    with pytest.raises(DomainError) as exc:
        with factory.begin() as db:
            post(db, data["other"], "Cross tenant", lines(data))
    assert exc.value.status == 404


def test_invalid_line_both_sides_and_negative_are_rejected(factory, data):
    for debit, credit in [(1, 1), (-1, 0), (0, 0)]:
        bad = lines(data)
        bad[0].update(debit_cents=debit, credit_cents=credit)
        with pytest.raises(DomainError):
            with factory.begin() as db:
                post(db, data["actor"], "Bad line", bad)
