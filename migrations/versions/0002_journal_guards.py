"""Database enforcement of posted journal invariants and append-only history.

Revision ID: 0002
Revises: 711f4c8776cf
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "711f4c8776cf"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "journals",
        sa.Column(
            "transaction_id", sa.BigInteger(), server_default=sa.text("txid_current()"), nullable=False
        ),
    )
    op.execute("""
    CREATE FUNCTION reject_history_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      RAISE EXCEPTION 'Posted records are immutable; append a reversal instead' USING ERRCODE = '23514';
    END; $$;

    CREATE FUNCTION guard_journal_line() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE journal_tx bigint;
    BEGIN
      SELECT transaction_id INTO journal_tx FROM journals
        WHERE id = NEW.journal_id AND org_id = NEW.org_id;
      IF journal_tx IS DISTINCT FROM txid_current() THEN
        RAISE EXCEPTION 'Cannot append to a posted journal' USING ERRCODE = '23514';
      END IF;
      RETURN NEW;
    END; $$;

    CREATE FUNCTION check_journal_balance() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE journal_key varchar; tenant_key varchar; line_count bigint; debit bigint; credit bigint;
    BEGIN
      IF TG_TABLE_NAME = 'journals' THEN
        journal_key := NEW.id;
      ELSE
        journal_key := NEW.journal_id;
      END IF;
      tenant_key := NEW.org_id;
      SELECT count(*), coalesce(sum(debit_cents), 0), coalesce(sum(credit_cents), 0)
        INTO line_count, debit, credit FROM journal_lines
        WHERE journal_id = journal_key AND org_id = tenant_key;
      IF line_count < 2 OR debit <= 0 OR debit <> credit THEN
        RAISE EXCEPTION 'Journal must have at least two balanced positive lines' USING ERRCODE = '23514';
      END IF;
      RETURN NEW;
    END; $$;

    CREATE TRIGGER journal_immutable BEFORE UPDATE OR DELETE ON journals
      FOR EACH ROW EXECUTE FUNCTION reject_history_mutation();
    CREATE TRIGGER journal_line_immutable BEFORE UPDATE OR DELETE ON journal_lines
      FOR EACH ROW EXECUTE FUNCTION reject_history_mutation();
    CREATE TRIGGER journal_line_new BEFORE INSERT ON journal_lines
      FOR EACH ROW EXECUTE FUNCTION guard_journal_line();
    CREATE CONSTRAINT TRIGGER journal_balance AFTER INSERT ON journals
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_journal_balance();
    CREATE CONSTRAINT TRIGGER journal_line_balance AFTER INSERT ON journal_lines
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_journal_balance();
    """)
    for table in ("audit_events", "membership_history", "stock_movements", "payments", "command_results"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_history_mutation()"
        )


def downgrade():
    for table in ("audit_events", "membership_history", "stock_movements", "payments", "command_results"):
        op.execute(f"DROP TRIGGER {table}_immutable ON {table}")
    op.execute("DROP TRIGGER journal_balance ON journals")
    op.execute("DROP TRIGGER journal_line_balance ON journal_lines")
    op.execute("DROP TRIGGER journal_line_new ON journal_lines")
    op.execute("DROP TRIGGER journal_line_immutable ON journal_lines")
    op.execute("DROP TRIGGER journal_immutable ON journals")
    op.execute("DROP FUNCTION check_journal_balance()")
    op.execute("DROP FUNCTION guard_journal_line()")
    op.execute("DROP FUNCTION reject_history_mutation()")
    op.drop_column("journals", "transaction_id")
