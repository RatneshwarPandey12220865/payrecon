"""Build downloadable reconciliation reports (CSV or multi-sheet Excel)."""

from __future__ import annotations

import io

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Discrepancy, ReconciliationRun, TransactionMatch
from app.repositories import unmatched_query


def _txn_dict(prefix: str, t) -> dict:
    return {
        f"{prefix}_id": t.id,
        f"{prefix}_date": t.txn_date.isoformat(),
        f"{prefix}_reference": t.reference,
        f"{prefix}_amount": str(t.amount),
        f"{prefix}_description": t.description,
    }


def _frame(rows: list[dict]) -> pd.DataFrame:
    """Nullable dtypes keep IDs as integers: a plain DataFrame turns an int column holding None into float (86 -> 86.0)."""
    return pd.DataFrame(rows).convert_dtypes()


def build_frames(db: Session, run: ReconciliationRun) -> dict[str, pd.DataFrame]:
    matches = db.scalars(select(TransactionMatch).where(TransactionMatch.run_id == run.id)).unique().all()
    matched_rows = [
        {"match_id": m.id, "match_type": m.match_type.value, "confidence": m.confidence, "status": m.status.value,
         "amount_difference": str(m.amount_difference), "date_difference_days": m.date_difference_days,
         **_txn_dict("bank", m.bank_transaction), **_txn_dict("internal", m.internal_transaction)}
        for m in matches
    ]
    unmatched_rows = [
        {"side": side, **_txn_dict("txn", t)}
        for side in ("bank", "internal")
        for t in db.scalars(unmatched_query(run, side))
    ]
    discrepancies = db.scalars(select(Discrepancy).where(Discrepancy.run_id == run.id).order_by(Discrepancy.id)).all()
    disc_rows = [
        {"id": d.id, "type": d.type.value, "severity": d.severity.value, "status": d.status.value,
         "amount": str(d.amount) if d.amount is not None else None, "bank_txn_id": d.bank_txn_id,
         "internal_txn_id": d.internal_txn_id, "description": d.description, "resolution_note": d.resolution_note}
        for d in discrepancies
    ]
    summary = pd.DataFrame(
        [
            ("Run ID", run.id),
            ("Status", run.status.value),
            ("Period", f"{run.date_from or 'all'} to {run.date_to or 'all'}"),
            ("Bank transactions", run.total_bank),
            ("Internal transactions", run.total_internal),
            ("Matched", run.matched_count),
            ("Unmatched (bank)", run.unmatched_bank),
            ("Unmatched (internal)", run.unmatched_internal),
            ("Discrepancies", run.discrepancy_count),
            ("Completion %", run.completion_pct),
        ],
        columns=["metric", "value"],
    )
    return {
        "Summary": summary,
        "Matched": _frame(matched_rows),
        "Unmatched": _frame(unmatched_rows),
        "Discrepancies": _frame(disc_rows),
    }


def export_report(db: Session, run: ReconciliationRun, fmt: str) -> tuple[bytes, str, str]:
    frames = build_frames(db, run)
    if fmt == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            for name, df in frames.items():
                df.to_excel(writer, sheet_name=name, index=False)
        return (buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                f"reconciliation_run_{run.id}.xlsx")
    # CSV: a single flat file of discrepancies + unmatched is what finance teams usually want
    df = pd.concat(
        [frames["Discrepancies"].assign(record="discrepancy"), frames["Unmatched"].assign(record="unmatched")],
        ignore_index=True,
    ).convert_dtypes()  # concat fills the other frame's columns with NA; keep those columns integer
    return df.to_csv(index=False).encode("utf-8"), "text/csv", f"reconciliation_run_{run.id}.csv"
