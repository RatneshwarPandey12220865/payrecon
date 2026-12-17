"""In-app notifications for the events finance teams act on: finished/failed runs and imports with bad rows.

Notifications are added to the caller's transaction, so they are committed (or rolled back) together with the
change they describe, exactly like audit log entries.
"""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Discrepancy, Notification, ReconciliationRun, Severity, StatementUpload, User, UserRole

MANAGERS = (UserRole.ADMIN, UserRole.FINANCE_MANAGER)


def _recipients(db: Session, org_id: int, roles: tuple[UserRole, ...] | None = None) -> list[int]:
    stmt = select(User.id).where(User.org_id == org_id, User.is_active.is_(True))
    if roles:
        stmt = stmt.where(User.role.in_(roles))
    return list(db.scalars(stmt))


def notify(db: Session, org_id: int, title: str, message: str, *, level: str = "info", link: str | None = None,
           roles: tuple[UserRole, ...] | None = None) -> int:
    """Notify every active user of the organisation (optionally only some roles). Returns the recipient count."""
    user_ids = _recipients(db, org_id, roles)
    db.add_all(Notification(org_id=org_id, user_id=uid, level=level, title=title, message=message, link=link)
               for uid in user_ids)
    return len(user_ids)


def run_completed(db: Session, run: ReconciliationRun) -> None:
    high = db.scalar(
        select(Discrepancy.id).where(Discrepancy.run_id == run.id, Discrepancy.severity == Severity.HIGH).limit(1)
    )
    level = "warning" if high is not None else "success"
    notify(db, run.org_id, f"Reconciliation run #{run.id} completed",
           f"{run.completion_pct:.1f}% matched ({run.matched_count} pairs), {run.discrepancy_count} discrepancies"
           + (" including high-severity items to review." if high is not None else "."),
           level=level, link=f"/reconciliation/{run.id}")


def run_failed(db: Session, run: ReconciliationRun) -> None:
    notify(db, run.org_id, f"Reconciliation run #{run.id} failed", (run.error or "Unknown error")[:300],
           level="error", link=f"/reconciliation/{run.id}", roles=MANAGERS)


def upload_has_invalid_rows(db: Session, upload: StatementUpload) -> None:
    if not upload.invalid_rows:
        return
    notify(db, upload.org_id, f"{upload.invalid_rows} invalid row(s) in {upload.filename}",
           f"{upload.valid_rows} of {upload.total_rows} rows were imported; the rest were skipped. "
           "Open the upload to see each row's error.", level="warning", link="/uploads", roles=MANAGERS)


def list_for_user(db: Session, user: User, limit: int = 30) -> list[Notification]:
    return list(db.scalars(select(Notification).where(Notification.user_id == user.id)
                           .order_by(Notification.id.desc()).limit(limit)))


def unread_count(db: Session, user: User) -> int:
    return db.scalar(select(func.count()).select_from(Notification)
                     .where(Notification.user_id == user.id, Notification.read_at.is_(None))) or 0


def mark_read(db: Session, user: User, notification_id: int | None = None) -> int:
    stmt = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if notification_id is not None:
        stmt = stmt.where(Notification.id == notification_id)
    return db.execute(stmt.values(read_at=utcnow())).rowcount
