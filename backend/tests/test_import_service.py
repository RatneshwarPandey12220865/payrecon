from datetime import date
from decimal import Decimal

import pytest

from app.services.import_service import ImportError_, parse_amount, parse_date, parse_statement


@pytest.mark.parametrize("raw,expected", [
    ("1,234.50", Decimal("1234.50")),
    ("₹ 1,000", Decimal("1000.00")),
    ("(250.10)", Decimal("-250.10")),
    ("500 DR", Decimal("-500.00")),
    ("500CR", Decimal("500.00")),
    ("10.005", Decimal("10.01")),
    ("", None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_parse_amount_invalid():
    with pytest.raises(ValueError):
        parse_amount("abc")


@pytest.mark.parametrize("raw", ["2026-01-31", "31/01/2026", "31-Jan-2026", "31 Jan 2026", "2026-01-31 00:00:00"])
def test_parse_date_formats(raw):
    assert parse_date(raw) == date(2026, 1, 31)


def test_parse_statement_with_debit_credit_columns_and_bad_rows():
    csv = (
        "Value Date,Narration,Chq/Ref No,Withdrawal Amt,Deposit Amt\n"
        "01/01/2026,NEFT CR ACME,UTR1,,1000.00\n"
        "02/01/2026,ATM WDL,,500.00,\n"
        "not-a-date,BROKEN,,,10\n"
        "03/01/2026,ZERO,,,\n"
    ).encode()
    parsed = parse_statement(csv, "stmt.csv")
    assert parsed.total_rows == 4
    assert [r.amount for r in parsed.rows] == [Decimal("1000.00"), Decimal("-500.00")]
    assert parsed.rows[0].reference == "UTR1"
    assert [e["row"] for e in parsed.errors] == [4, 5]


def test_parse_statement_requires_date_column():
    with pytest.raises(ImportError_):
        parse_statement(b"foo,amount\nx,1\n", "a.csv")


def test_unsupported_extension():
    with pytest.raises(ImportError_):
        parse_statement(b"x", "a.pdf")


def test_pandera_rejects_implausible_rows_but_keeps_the_rest():
    content = (
        b"date,reference,amount,currency\n"
        b"2026-01-05,UTR1,1000.00,INR\n"
        b"2026-01-06,UTR2,99999999999999999999.00,INR\n"  # parses, but does not fit NUMERIC(18,2)
        b"2026-01-07,UTR3,50.00,RUPEES\n"  # not an ISO currency code
        b"1985-03-01,UTR4,75.00,usd\n"  # before 1990
        b"2026-01-08,UTR5,20.00,usd\n"
    )
    parsed = parse_statement(content, "bank.csv")
    assert [r.reference for r in parsed.rows] == ["UTR1", "UTR5"]
    assert parsed.rows[1].currency == "USD"
    errors = {e["row"]: e["error"] for e in parsed.errors}
    assert errors.keys() == {3, 4, 5}
    assert "too large" in errors[3] and "ISO code" in errors[4] and "between" in errors[5]
