from fastapi import APIRouter, Query

from app.core.database import utcnow
from app.core.deps import DB, CurrentUser
from app.models import Discrepancy, DiscrepancyStatus, DiscrepancyType, Severity
from app.repositories import TenantRepository
from app.schemas.reconciliation import DiscrepancyOut, DiscrepancyUpdate, Page
from app.services.audit_service import log_action

router = APIRouter(prefix="/discrepancies", tags=["discrepancies"])


@router.get("", response_model=Page[DiscrepancyOut])
def list_discrepancies(
    user: CurrentUser,
    db: DB,
    run_id: int | None = None,
    type: DiscrepancyType | None = None,
    status: DiscrepancyStatus | None = None,
    severity: Severity | None = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    repo = TenantRepository(db, Discrepancy, user.org_id)
    stmt = repo.query().order_by(Discrepancy.id.desc())
    if run_id is not None:
        stmt = stmt.where(Discrepancy.run_id == run_id)
    if type:
        stmt = stmt.where(Discrepancy.type == type)
    if status:
        stmt = stmt.where(Discrepancy.status == status)
    if severity:
        stmt = stmt.where(Discrepancy.severity == severity)
    items, total = repo.paginate(stmt, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{discrepancy_id}", response_model=DiscrepancyOut)
def get_discrepancy(discrepancy_id: int, user: CurrentUser, db: DB):
    return TenantRepository(db, Discrepancy, user.org_id).get_or_404(discrepancy_id)


@router.patch("/{discrepancy_id}", response_model=DiscrepancyOut)
def update_discrepancy(discrepancy_id: int, body: DiscrepancyUpdate, user: CurrentUser, db: DB):
    """Any team member can investigate; the change is recorded in the audit log."""
    d = TenantRepository(db, Discrepancy, user.org_id).get_or_404(discrepancy_id)
    previous = d.status
    d.status = body.status
    if body.resolution_note is not None:
        d.resolution_note = body.resolution_note
    if body.status in (DiscrepancyStatus.RESOLVED, DiscrepancyStatus.IGNORED):
        d.resolved_by, d.resolved_at = user.id, utcnow()
    else:
        d.resolved_by, d.resolved_at = None, None
    log_action(db, user.org_id, user.id, "discrepancy.updated", "discrepancy", d.id,
               {"from": previous.value, "to": body.status.value, "note": body.resolution_note})
    db.commit()
    return d
