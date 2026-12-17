from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UTCDateTime
from app.models.enums import (
    DiscrepancyStatus,
    DiscrepancyType,
    MatchStatus,
    MatchType,
    RunStatus,
    Severity,
    str_enum,
)


class ReconciliationRun(TimestampMixin, Base):
    __tablename__ = "reconciliation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    started_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    bank_account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))
    status: Mapped[RunStatus] = mapped_column(str_enum(RunStatus), default=RunStatus.QUEUED, index=True)
    date_from: Mapped[date | None] = mapped_column(Date)
    date_to: Mapped[date | None] = mapped_column(Date)
    params: Mapped[dict] = mapped_column(JSON, default=dict)

    total_bank: Mapped[int] = mapped_column(Integer, default=0)
    total_internal: Mapped[int] = mapped_column(Integer, default=0)
    matched_count: Mapped[int] = mapped_column(Integer, default=0)
    unmatched_bank: Mapped[int] = mapped_column(Integer, default=0)
    unmatched_internal: Mapped[int] = mapped_column(Integer, default=0)
    discrepancy_count: Mapped[int] = mapped_column(Integer, default=0)
    completion_pct: Mapped[float] = mapped_column(Float, default=0.0)

    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    error: Mapped[str | None] = mapped_column(Text)


class TransactionMatch(TimestampMixin, Base):
    __tablename__ = "transaction_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), index=True)
    bank_txn_id: Mapped[int] = mapped_column(ForeignKey("bank_transactions.id", ondelete="CASCADE"))
    internal_txn_id: Mapped[int] = mapped_column(ForeignKey("internal_transactions.id", ondelete="CASCADE"))
    match_type: Mapped[MatchType] = mapped_column(str_enum(MatchType), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    amount_difference: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    date_difference_days: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[MatchStatus] = mapped_column(str_enum(MatchStatus), default=MatchStatus.AUTO)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    bank_transaction: Mapped["BankTransaction"] = relationship(lazy="joined")  # noqa: F821
    internal_transaction: Mapped["InternalTransaction"] = relationship(lazy="joined")  # noqa: F821


class Discrepancy(TimestampMixin, Base):
    __tablename__ = "discrepancies"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), index=True)
    type: Mapped[DiscrepancyType] = mapped_column(str_enum(DiscrepancyType), nullable=False, index=True)
    severity: Mapped[Severity] = mapped_column(str_enum(Severity), default=Severity.MEDIUM)
    status: Mapped[DiscrepancyStatus] = mapped_column(
        str_enum(DiscrepancyStatus), default=DiscrepancyStatus.OPEN, index=True
    )
    bank_txn_id: Mapped[int | None] = mapped_column(ForeignKey("bank_transactions.id", ondelete="CASCADE"))
    internal_txn_id: Mapped[int | None] = mapped_column(ForeignKey("internal_transactions.id", ondelete="CASCADE"))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
