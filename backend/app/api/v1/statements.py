from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from app.core.config import settings
from app.core.deps import DB, CurrentUser, ManagerUser
from app.models import BankAccount, StatementSource, StatementUpload
from app.repositories import TenantRepository
from app.schemas.reconciliation import Page
from app.schemas.statement import StatementUploadOut
from app.services import import_service, notification_service
from app.services.audit_service import log_action
from app.services.storage_service import get_storage

router = APIRouter(prefix="/statements", tags=["statements"])


@router.post("/upload", response_model=StatementUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_statement(
    user: ManagerUser,
    db: DB,
    file: Annotated[UploadFile, File(description="CSV or Excel export")],
    source: Annotated[StatementSource, Form()] = StatementSource.BANK,
    bank_account_id: Annotated[int | None, Form()] = None,
):
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {settings.MAX_UPLOAD_MB} MB")
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty file")
    if bank_account_id is not None:
        TenantRepository(db, BankAccount, user.org_id).get_or_404(bank_account_id)

    digest = import_service.checksum(content)
    if dup := import_service.find_duplicate_upload(db, user.org_id, source, digest):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This file was already imported (upload #{dup.id})")

    # Validate structure before storing anything, so obviously broken files fail fast.
    try:
        parsed = import_service.parse_statement(content, file.filename or "upload.csv")
    except import_service.ImportError_ as exc:
        raise HTTPException(422, str(exc)) from None

    key = get_storage().save(content, file.filename or "upload.csv", prefix=f"org_{user.org_id}/statements")
    upload = StatementUpload(org_id=user.org_id, uploaded_by=user.id, bank_account_id=bank_account_id, source=source,
                             filename=file.filename or "upload.csv", storage_key=key, checksum=digest)
    db.add(upload)
    db.flush()
    import_service.persist_rows(db, upload, parsed)
    log_action(db, user.org_id, user.id, "statement.uploaded", "statement_upload", upload.id,
               {"filename": upload.filename, "source": source.value, "valid_rows": upload.valid_rows,
                "invalid_rows": upload.invalid_rows})
    notification_service.upload_has_invalid_rows(db, upload)
    db.commit()
    return upload


@router.get("", response_model=Page[StatementUploadOut])
def list_statements(
    user: CurrentUser,
    db: DB,
    source: StatementSource | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    repo = TenantRepository(db, StatementUpload, user.org_id)
    stmt = repo.query().order_by(StatementUpload.id.desc())
    if source:
        stmt = stmt.where(StatementUpload.source == source)
    items, total = repo.paginate(stmt, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{upload_id}", response_model=StatementUploadOut)
def get_statement(upload_id: int, user: CurrentUser, db: DB):
    return TenantRepository(db, StatementUpload, user.org_id).get_or_404(upload_id)
