from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status

from app.core.deps import DB, CurrentUser
from app.models import ReconciliationRun, RunStatus
from app.repositories import TenantRepository
from app.services.audit_service import log_action
from app.services.report_service import export_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/export")
def export(user: CurrentUser, db: DB, run_id: int, format: Literal["csv", "xlsx"] = "xlsx"):
    run = TenantRepository(db, ReconciliationRun, user.org_id).get_or_404(run_id)
    if run.status != RunStatus.COMPLETED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Run has not completed yet")
    content, media_type, filename = export_report(db, run, format)
    log_action(db, user.org_id, user.id, "report.exported", "reconciliation_run", run.id, {"format": format})
    db.commit()
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
