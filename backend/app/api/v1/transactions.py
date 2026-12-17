from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status

from app.core.deps import DB, CurrentUser, ManagerUser
from app.models import (
    BankTransaction,
    InternalTransaction,
    MatchType,
    ReconciliationRun,
    RunStatus,
    TransactionMatch,
)
from app.repositories import TenantRepository, unmatched_query
from app.schemas.reconciliation import MatchOut, MatchReview, Page, UnmatchedOut
from app.schemas.statement import TransactionOut
from app.services.audit_service import log_action

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _resolve_run(db, org_id: int, run_id: int | None) -> ReconciliationRun:
    repo = TenantRepository(db, ReconciliationRun, org_id)
    if run_id is not None:
        return repo.get_or_404(run_id)
    run = db.scalar(repo.query().where(ReconciliationRun.status == RunStatus.COMPLETED)
                    .order_by(ReconciliationRun.id.desc()).limit(1))
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No completed reconciliation run yet")
    return run


@router.get("/bank", response_model=Page[TransactionOut])
def bank_transactions(user: CurrentUser, db: DB, limit: int = Query(50, le=500), offset: int = 0):
    repo = TenantRepository(db, BankTransaction, user.org_id)
    items, total = repo.paginate(repo.query().order_by(BankTransaction.txn_date.desc()), limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/internal", response_model=Page[TransactionOut])
def internal_transactions(user: CurrentUser, db: DB, limit: int = Query(50, le=500), offset: int = 0):
    repo = TenantRepository(db, InternalTransaction, user.org_id)
    items, total = repo.paginate(repo.query().order_by(InternalTransaction.txn_date.desc()), limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/matched", response_model=Page[MatchOut])
def matched(
    user: CurrentUser,
    db: DB,
    run_id: int | None = None,
    match_type: MatchType | None = None,
    max_confidence: float | None = Query(None, ge=0, le=1, description="Show only matches at or below this confidence"),
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    run = _resolve_run(db, user.org_id, run_id)
    repo = TenantRepository(db, TransactionMatch, user.org_id)
    stmt = repo.query().where(TransactionMatch.run_id == run.id).order_by(TransactionMatch.confidence, TransactionMatch.id)
    if match_type:
        stmt = stmt.where(TransactionMatch.match_type == match_type)
    if max_confidence is not None:
        stmt = stmt.where(TransactionMatch.confidence <= max_confidence)
    items, total = repo.paginate(stmt, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/unmatched", response_model=Page[UnmatchedOut])
def unmatched(
    user: CurrentUser,
    db: DB,
    run_id: int | None = None,
    side: Literal["bank", "internal"] = "bank",
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    run = _resolve_run(db, user.org_id, run_id)
    repo = TenantRepository(db, BankTransaction if side == "bank" else InternalTransaction, user.org_id)
    items, total = repo.paginate(unmatched_query(run, side), limit, offset)
    return Page(items=[UnmatchedOut(side=side, transaction=t) for t in items], total=total, limit=limit, offset=offset)


@router.patch("/matches/{match_id}", response_model=MatchOut)
def review_match(match_id: int, body: MatchReview, user: ManagerUser, db: DB):
    """A human confirms or rejects an automatic match. Rejected matches stay recorded for the audit trail."""
    match = TenantRepository(db, TransactionMatch, user.org_id).get_or_404(match_id)
    previous = match.status
    match.status = body.status
    match.reviewed_by = user.id
    log_action(db, user.org_id, user.id, "match.reviewed", "transaction_match", match.id,
               {"from": previous.value, "to": body.status.value})
    db.commit()
    return match
