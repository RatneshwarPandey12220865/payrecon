import enum

from sqlalchemy import Enum as SAEnum


def str_enum(enum_cls: type[enum.Enum]) -> SAEnum:
    """Portable enum column that stores the enum *value* as a VARCHAR (works on PostgreSQL and SQLite)."""
    return SAEnum(enum_cls, native_enum=False, length=40, values_callable=lambda e: [m.value for m in e])


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    FINANCE_MANAGER = "finance_manager"
    ANALYST = "analyst"


class StatementSource(str, enum.Enum):
    BANK = "bank"  # bank statement -> bank_transactions
    INTERNAL = "internal"  # ERP / ledger export -> internal_transactions
    GATEWAY = "gateway"  # payment gateway report -> internal_transactions


class UploadStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class RunStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class MatchType(str, enum.Enum):
    EXACT = "exact"  # same reference + same amount
    REFERENCE = "reference"  # same reference, amount differs
    COMPOSITE = "composite"  # amount + date window + similar description
    AMOUNT_DATE = "amount_date"  # same amount within date window (unique candidate)
    FUZZY = "fuzzy"  # amount within tolerance + similar description


class MatchStatus(str, enum.Enum):
    AUTO = "auto"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class DiscrepancyType(str, enum.Enum):
    MISSING_IN_BANK = "missing_in_bank"
    MISSING_IN_INTERNAL = "missing_in_internal"
    DUPLICATE = "duplicate"
    AMOUNT_MISMATCH = "amount_mismatch"
    DATE_MISMATCH = "date_mismatch"
    ANOMALY = "anomaly"


class DiscrepancyStatus(str, enum.Enum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class Severity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
