from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.core.deps import DB, AdminUser, CurrentUser
from app.core.security import hash_password
from app.models import AuditLog, BankAccount, Organization, User
from app.repositories import TenantRepository
from app.schemas.analytics import AuditLogOut
from app.schemas.auth import OrganizationOut, UserCreate, UserOut, UserUpdate
from app.schemas.statement import BankAccountCreate, BankAccountOut
from app.services.audit_service import log_action

router = APIRouter(tags=["organization"])


@router.get("/organizations/me", response_model=OrganizationOut)
def my_organization(user: CurrentUser, db: DB):
    return db.get(Organization, user.org_id)


@router.get("/organizations/users", response_model=list[UserOut])
def list_users(user: CurrentUser, db: DB):
    return db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.id)).all()


@router.post("/organizations/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def add_user(body: UserCreate, admin: AdminUser, db: DB):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    user = User(org_id=admin.org_id, email=body.email.lower(), full_name=body.full_name,
                hashed_password=hash_password(body.password), role=body.role)
    db.add(user)
    db.flush()
    log_action(db, admin.org_id, admin.id, "user.created", "user", user.id, {"role": body.role.value})
    db.commit()
    return user


@router.patch("/organizations/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: AdminUser, db: DB):
    user = TenantRepository(db, User, admin.org_id).get_or_404(user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role or status")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    log_action(db, admin.org_id, admin.id, "user.updated", "user", user.id,
               {k: (v.value if hasattr(v, "value") else v) for k, v in changes.items()})
    db.commit()
    return user


@router.get("/bank-accounts", response_model=list[BankAccountOut])
def list_bank_accounts(user: CurrentUser, db: DB):
    return db.scalars(TenantRepository(db, BankAccount, user.org_id).query().order_by(BankAccount.id)).all()


@router.post("/bank-accounts", response_model=BankAccountOut, status_code=status.HTTP_201_CREATED)
def create_bank_account(body: BankAccountCreate, admin: AdminUser, db: DB):
    account = BankAccount(org_id=admin.org_id, **body.model_dump())
    db.add(account)
    db.flush()
    log_action(db, admin.org_id, admin.id, "bank_account.created", "bank_account", account.id)
    db.commit()
    return account


@router.get("/audit-logs", response_model=list[AuditLogOut])
def audit_logs(admin: AdminUser, db: DB, limit: int = Query(100, le=500), offset: int = 0):
    stmt = TenantRepository(db, AuditLog, admin.org_id).query().order_by(AuditLog.id.desc())
    return db.scalars(stmt.limit(limit).offset(offset)).all()
