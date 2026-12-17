from collections import defaultdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser
from app.models import (
    BankTransaction,
    Discrepancy,
    DiscrepancyStatus,
    DiscrepancyType,
    InternalTransaction,
    ReconciliationRun,
    RunStatus,
    TransactionMatch,
)
from app.schemas.analytics import OverviewOut, TrendPoint

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=OverviewOut)
def overview(user: CurrentUser, db: DB):
    org = user.org_id
    total_bank = db.scalar(select(func.count()).where(BankTransaction.org_id == org)) or 0
    total_internal = db.scalar(select(func.count()).where(InternalTransaction.org_id == org)) or 0
    run = db.scalar(
        select(ReconciliationRun)
        .where(ReconciliationRun.org_id == org, ReconciliationRun.status == RunStatus.COMPLETED)
        .order_by(ReconciliationRun.id.desc())
        .limit(1)
    )
    if run is None:
        return OverviewOut(total_bank_transactions=total_bank, total_internal_transactions=total_internal,
                           latest_run_id=None, matched=0, unmatched=0, discrepancies_open=0, completion_pct=0.0,
                           unreconciled_amount=Decimal("0"), discrepancies_by_type={}, match_types={})

    by_type = dict(
        db.execute(
            select(Discrepancy.type, func.count()).where(Discrepancy.run_id == run.id).group_by(Discrepancy.type)
        ).all()
    )
    match_types = dict(
        db.execute(
            select(TransactionMatch.match_type, func.count())
            .where(TransactionMatch.run_id == run.id)
            .group_by(TransactionMatch.match_type)
        ).all()
    )
    open_count = db.scalar(
        select(func.count()).where(Discrepancy.run_id == run.id, Discrepancy.status == DiscrepancyStatus.OPEN)
    ) or 0
    missing_amounts = db.scalars(
        select(Discrepancy.amount).where(
            Discrepancy.run_id == run.id,
            Discrepancy.status.in_([DiscrepancyStatus.OPEN, DiscrepancyStatus.INVESTIGATING]),
            Discrepancy.type.in_([DiscrepancyType.MISSING_IN_BANK, DiscrepancyType.MISSING_IN_INTERNAL,
                                  DiscrepancyType.AMOUNT_MISMATCH]),
        )
    ).all()
    unreconciled = sum((abs(Decimal(a)) for a in missing_amounts if a is not None), Decimal("0"))

    return OverviewOut(
        total_bank_transactions=total_bank,
        total_internal_transactions=total_internal,
        latest_run_id=run.id,
        matched=run.matched_count,
        unmatched=run.unmatched_bank + run.unmatched_internal,
        discrepancies_open=open_count,
        completion_pct=run.completion_pct,
        unreconciled_amount=unreconciled.quantize(Decimal("0.01")),
        discrepancies_by_type={k.value: v for k, v in by_type.items()},
        match_types={k.value: v for k, v in match_types.items()},
    )


@router.get("/trends", response_model=list[TrendPoint])
def trends(user: CurrentUser, db: DB, granularity: Literal["day", "month"] = "day"):
    buckets: dict[str, dict] = defaultdict(
        lambda: {"bank_count": 0, "internal_count": 0, "bank_amount": Decimal("0"), "internal_amount": Decimal("0")}
    )
    for model, prefix in ((BankTransaction, "bank"), (InternalTransaction, "internal")):
        rows = db.execute(
            select(model.txn_date, func.count(), func.sum(func.abs(model.amount)))
            .where(model.org_id == user.org_id)
            .group_by(model.txn_date)
        ).all()
        for day, count, total in rows:
            key = day.isoformat() if granularity == "day" else day.strftime("%Y-%m")
            buckets[key][f"{prefix}_count"] += count
            buckets[key][f"{prefix}_amount"] += Decimal(str(total or 0))
    return [TrendPoint(period=k, **{**v, "bank_amount": v["bank_amount"].quantize(Decimal("0.01")),
                                    "internal_amount": v["internal_amount"].quantize(Decimal("0.01"))})
            for k, v in sorted(buckets.items())]
