from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status

from app.core.deps import DB, CurrentUser, ManagerUser
from app.models import BankAccount, ReconciliationRun, RunStatus
from app.repositories import TenantRepository
from app.schemas.reconciliation import Page, ReconciliationRunCreate, ReconciliationRunOut
from app.services.audit_service import log_action
from app.tasks.jobs import enqueue_reconciliation

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


@router.post("/run", response_model=ReconciliationRunOut, status_code=status.HTTP_202_ACCEPTED)
def start_run(body: ReconciliationRunCreate, user: ManagerUser, db: DB, background: BackgroundTasks):
    if body.bank_account_id is not None:
        TenantRepository(db, BankAccount, user.org_id).get_or_404(body.bank_account_id)
    run = ReconciliationRun(
        org_id=user.org_id,
        started_by=user.id,
        bank_account_id=body.bank_account_id,
        date_from=body.date_from,
        date_to=body.date_to,
        params={
            "date_tolerance_days": body.date_tolerance_days,
            "amount_tolerance": str(body.amount_tolerance),
            "fuzzy_threshold": body.fuzzy_threshold,
            "detect_anomalies": body.detect_anomalies,
        },
    )
    db.add(run)
    db.flush()
    log_action(db, user.org_id, user.id, "reconciliation.started", "reconciliation_run", run.id, run.params)
    db.commit()
    enqueue_reconciliation(run.id, background)
    return run


@router.get("", response_model=Page[ReconciliationRunOut])
def list_runs(user: CurrentUser, db: DB, limit: int = Query(20, le=100), offset: int = 0):
    repo = TenantRepository(db, ReconciliationRun, user.org_id)
    items, total = repo.paginate(repo.query().order_by(ReconciliationRun.id.desc()), limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=ReconciliationRunOut)
def get_run(run_id: int, user: CurrentUser, db: DB):
    return TenantRepository(db, ReconciliationRun, user.org_id).get_or_404(run_id)


@router.post("/{run_id}/retry", response_model=ReconciliationRunOut, status_code=status.HTTP_202_ACCEPTED)
def retry_run(run_id: int, user: ManagerUser, db: DB, background: BackgroundTasks):
    run = TenantRepository(db, ReconciliationRun, user.org_id).get_or_404(run_id)
    if run.status != RunStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed runs can be retried")
    log_action(db, user.org_id, user.id, "reconciliation.retried", "reconciliation_run", run.id)
    db.commit()
    enqueue_reconciliation(run.id, background)
    return run
