from sqlalchemy.orm import Session

from app.models import AuditLog


def log_action(
    db: Session,
    org_id: int,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: dict | None = None,
) -> None:
    """Add an audit entry to the current transaction (committed together with the change it describes)."""
    db.add(AuditLog(org_id=org_id, user_id=user_id, action=action, entity_type=entity_type,
                    entity_id=entity_id, details=details or {}))
