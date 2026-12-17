"""Statement import: parse CSV/Excel, map column names, clean dates and amounts, validate rows."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BankTransaction, InternalTransaction, StatementSource, StatementUpload, UploadStatus

MAX_ERRORS_STORED = 200
TWO_PLACES = Decimal("0.01")
MAX_ABS_AMOUNT = Decimal("9999999999999999.99")  # largest value a NUMERIC(18,2) column can hold
EARLIEST_DATE = date(1990, 1, 1)

COLUMN_ALIASES: dict[str, list[str]] = {
    "txn_date": ["date", "txn_date", "transaction_date", "value_date", "posting_date", "tran_date", "payment_date",
                 "settlement_date", "created_at", "booking_date"],
    "amount": ["amount", "txn_amount", "transaction_amount", "net_amount", "amount_inr", "settled_amount"],
    "debit": ["debit", "withdrawal", "withdrawal_amt", "withdrawal_amount", "dr", "debit_amount"],
    "credit": ["credit", "deposit", "deposit_amt", "deposit_amount", "cr", "credit_amount"],
    "reference": ["reference", "ref", "ref_no", "reference_no", "reference_number", "utr", "utr_no", "transaction_id",
                  "txn_id", "payment_id", "cheque_no", "chq_ref_no", "invoice_id", "order_id"],
    "description": ["description", "narration", "details", "particulars", "remarks", "memo", "transaction_details"],
    "counterparty": ["counterparty", "party", "customer", "customer_name", "vendor", "payee", "payer", "beneficiary",
                     "merchant"],
    "currency": ["currency", "ccy", "currency_code"],
}

DATE_FORMATS = ["%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y",
                "%d-%b-%y", "%d/%m/%y", "%Y/%m/%d", "%b %d, %Y", "%d %B %Y"]


class ImportError_(Exception):
    """Raised when a file cannot be imported at all (as opposed to individual invalid rows)."""


@dataclass
class ParsedRow:
    row_number: int
    txn_date: date
    amount: Decimal
    reference: str | None
    description: str | None
    counterparty: str | None
    currency: str


@dataclass
class ParsedStatement:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    total_rows: int = 0


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h).strip().lower()).strip("_")


def map_columns(columns: list[str]) -> dict[str, str]:
    """Return {canonical_name: original_column}."""
    normalized = {_norm_header(c): c for c in columns}
    mapping: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[canonical] = normalized[alias]
                break
    return mapping


def parse_amount(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in {"nan", "none", "-", "null"}:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    upper = s.upper()
    if upper.endswith("DR"):
        negative, s = True, s[:-2]
    elif upper.endswith("CR"):
        s = s[:-2]
    s = re.sub(r"[₹$€£,\s]|INR|USD|EUR|GBP|RS\.?", "", s, flags=re.IGNORECASE)
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"invalid amount '{raw}'") from None
    if not value.is_finite():
        raise ValueError(f"invalid amount '{raw}'")
    value = value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return -value if negative else value


def parse_date(raw: str | None) -> date:
    s = str(raw or "").strip()
    if not s:
        raise ValueError("missing date")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{raw}'")


def _clean_text(raw, max_len: int) -> str | None:
    if raw is None:
        return None
    s = re.sub(r"\s+", " ", str(raw)).strip()
    return s[:max_len] if s and s.lower() != "nan" else None


def _clean_schema() -> pa.DataFrameSchema:
    """Data-quality rules for *cleaned* rows (Pandera). Parsing turns raw text into typed values; this schema
    then rejects values that parse fine but are not plausible or would not fit the database."""
    latest = date.today() + timedelta(days=366)
    return pa.DataFrameSchema(
        {
            "txn_date": pa.Column(object, pa.Check(lambda d: EARLIEST_DATE <= d <= latest, element_wise=True,
                                                   error=f"date must be between {EARLIEST_DATE} and {latest}")),
            "amount": pa.Column(object, [
                pa.Check(lambda a: a != 0, element_wise=True, error="zero amount"),
                pa.Check(lambda a: abs(a) <= MAX_ABS_AMOUNT, element_wise=True, error="amount is too large"),
            ]),
            "currency": pa.Column(str, pa.Check.str_matches(r"^[A-Z]{3}$",
                                                            error="currency must be a 3-letter ISO code")),
        },
        strict=False,
    )


def validate_rows(rows: list[ParsedRow]) -> tuple[list[ParsedRow], list[dict]]:
    """Run the Pandera schema over parsed rows; return (valid rows, per-row errors)."""
    if not rows:
        return rows, []
    frame = pd.DataFrame({"txn_date": [r.txn_date for r in rows], "amount": [r.amount for r in rows],
                          "currency": [r.currency for r in rows]})
    try:
        _clean_schema().validate(frame, lazy=True)  # lazy: collect every failure instead of stopping at the first
        return rows, []
    except SchemaErrors as exc:
        failures = exc.failure_cases.dropna(subset=["index"])
    errors: dict[int, list[str]] = {}
    for idx, check in zip(failures["index"].astype(int), failures["check"]):
        errors.setdefault(idx, []).append(str(check))
    valid = [r for i, r in enumerate(rows) if i not in errors]
    return valid, [{"row": rows[i].row_number, "error": "; ".join(dict.fromkeys(msgs))} for i, msgs in sorted(errors.items())]


def read_frame(content: bytes, filename: str) -> pd.DataFrame:
    name = filename.lower()
    try:
        if name.endswith((".xlsx", ".xls")):
            return pd.read_excel(io.BytesIO(content), dtype=str).fillna("")
        if name.endswith((".csv", ".txt")):
            return pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, skipinitialspace=True)
    except Exception as exc:  # pandas raises many different exception types for malformed files
        raise ImportError_(f"Could not read file: {exc}") from exc
    raise ImportError_("Unsupported file type. Upload a .csv, .xlsx or .xls file.")


def parse_statement(content: bytes, filename: str, default_currency: str = "INR") -> ParsedStatement:
    df = read_frame(content, filename)
    if df.empty:
        raise ImportError_("The file contains no rows.")

    cols = map_columns(list(df.columns))
    if "txn_date" not in cols:
        raise ImportError_("No date column found (expected e.g. 'date', 'transaction_date', 'value_date').")
    if "amount" not in cols and not ({"debit", "credit"} & cols.keys()):
        raise ImportError_("No amount column found (expected 'amount' or 'debit'/'credit').")

    result = ParsedStatement(total_rows=len(df))
    for idx, record in enumerate(df.to_dict(orient="records"), start=2):  # row 1 is the header
        try:
            txn_date = parse_date(record.get(cols["txn_date"]))
            if "amount" in cols:
                amount = parse_amount(record.get(cols["amount"]))
            else:
                credit = parse_amount(record.get(cols.get("credit", ""), "")) or Decimal("0")
                debit = parse_amount(record.get(cols.get("debit", ""), "")) or Decimal("0")
                amount = credit - abs(debit)
            if amount is None:
                raise ValueError("missing amount")
            if amount == 0:
                raise ValueError("zero amount")
            currency = (_clean_text(record.get(cols.get("currency", "")), 10) or default_currency).upper()
            result.rows.append(
                ParsedRow(
                    row_number=idx,
                    txn_date=txn_date,
                    amount=amount,
                    reference=_clean_text(record.get(cols.get("reference", "")), 120),
                    description=_clean_text(record.get(cols.get("description", "")), 500),
                    counterparty=_clean_text(record.get(cols.get("counterparty", "")), 200),
                    currency=currency,
                )
            )
        except ValueError as exc:
            result.errors.append({"row": idx, "error": str(exc)})

    result.rows, schema_errors = validate_rows(result.rows)
    result.errors = sorted(result.errors + schema_errors, key=lambda e: e["row"])[:MAX_ERRORS_STORED]
    return result


def checksum(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def find_duplicate_upload(db: Session, org_id: int, source: StatementSource, digest: str) -> StatementUpload | None:
    return db.scalar(
        select(StatementUpload).where(
            StatementUpload.org_id == org_id,
            StatementUpload.source == source,
            StatementUpload.checksum == digest,
            StatementUpload.status == UploadStatus.PROCESSED,
        )
    )


def persist_rows(db: Session, upload: StatementUpload, parsed: ParsedStatement) -> None:
    """Insert parsed rows for an upload. Caller owns the transaction (commit/rollback)."""
    if upload.source == StatementSource.BANK:
        objs = [
            BankTransaction(org_id=upload.org_id, upload_id=upload.id, bank_account_id=upload.bank_account_id,
                            reference=r.reference, txn_date=r.txn_date, amount=r.amount, currency=r.currency,
                            description=r.description, counterparty=r.counterparty, row_number=r.row_number)
            for r in parsed.rows
        ]
    else:
        objs = [
            InternalTransaction(org_id=upload.org_id, upload_id=upload.id, source=upload.source,
                                reference=r.reference, txn_date=r.txn_date, amount=r.amount, currency=r.currency,
                                description=r.description, counterparty=r.counterparty, row_number=r.row_number)
            for r in parsed.rows
        ]
    db.add_all(objs)
    upload.total_rows = parsed.total_rows
    upload.valid_rows = len(parsed.rows)
    upload.invalid_rows = parsed.total_rows - len(parsed.rows)
    upload.errors = parsed.errors
    upload.status = UploadStatus.PROCESSED if parsed.rows else UploadStatus.FAILED


def process_upload(db: Session, upload_id: int) -> None:
    """Parse a stored upload and persist its rows (used by Celery / background tasks)."""
    from app.services.storage_service import get_storage

    upload = db.get(StatementUpload, upload_id)
    if upload is None or upload.status != UploadStatus.PENDING:
        return
    try:
        content = get_storage().load(upload.storage_key)
        parsed = parse_statement(content, upload.filename)
        persist_rows(db, upload, parsed)
        db.commit()
    except Exception as exc:
        db.rollback()
        upload = db.get(StatementUpload, upload_id)
        upload.status = UploadStatus.FAILED
        upload.errors = [{"row": None, "error": str(exc)}]
        db.commit()
