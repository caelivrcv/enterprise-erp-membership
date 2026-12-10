from erp.core.errors import require


def validate_lines(lines):
    require(len(lines) >= 2, "unbalanced_journal", "At least two journal lines are required.", 422)
    for line in lines:
        debit, credit = line["debit_cents"], line["credit_cents"]
        require(
            debit >= 0 and credit >= 0 and ((debit > 0) != (credit > 0)),
            "invalid_journal_line",
            "Each line must have a positive debit or credit, exclusively.",
            422,
        )
    require(
        sum(x["debit_cents"] for x in lines) == sum(x["credit_cents"] for x in lines),
        "unbalanced_journal",
        "Total debits must equal total credits.",
        422,
    )
