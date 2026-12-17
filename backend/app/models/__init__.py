"""Importing every model here registers it on Base.metadata (needed by create_all and Alembic)."""

from app.models.audit import AuditLog
from app.models.enums import (
    DiscrepancyStatus,
    DiscrepancyType,
    MatchStatus,
    MatchType,
    RunStatus,
    Severity,
    StatementSource,
    UploadStatus,
    UserRole,
)
from app.models.notification import Notification
from app.models.organization import BankAccount, Organization, User
from app.models.reconciliation import Discrepancy, ReconciliationRun, TransactionMatch
from app.models.transaction import BankTransaction, InternalTransaction, StatementUpload

__all__ = [
    "AuditLog",
    "BankAccount",
    "BankTransaction",
    "Discrepancy",
    "DiscrepancyStatus",
    "DiscrepancyType",
    "InternalTransaction",
    "MatchStatus",
    "MatchType",
    "Notification",
    "Organization",
    "ReconciliationRun",
    "RunStatus",
    "Severity",
    "StatementSource",
    "StatementUpload",
    "TransactionMatch",
    "UploadStatus",
    "User",
    "UserRole",
]
