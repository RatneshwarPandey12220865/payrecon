from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Date, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin
from app.models.enums import StatementSource, UploadStatus, str_enum

MONEY = Numeric(18, 2)


class StatementUpload(TimestampMixin, Base):
    __tablename__ = "statement_uploads"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    bank_account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))
    source: Mapped[StatementSource] = mapped_column(str_enum(StatementSource), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[UploadStatus] = mapped_column(str_enum(UploadStatus), default=UploadStatus.PENDING)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSON, default=list)


class _TransactionColumns:
    """Columns shared by bank and internal transactions."""

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str | None] = mapped_column(String(120), index=True)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)  # signed: credit > 0, debit < 0
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    counterparty: Mapped[str | None] = mapped_column(String(200))
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)  # row in the source file (for audit)


class BankTransaction(_TransactionColumns, TimestampMixin, Base):
    __tablename__ = "bank_transactions"
    __table_args__ = (Index("ix_bank_txn_org_date", "org_id", "txn_date"),)

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("statement_uploads.id", ondelete="CASCADE"), index=True)
    bank_account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"))


class InternalTransaction(_TransactionColumns, TimestampMixin, Base):
    __tablename__ = "internal_transactions"
    __table_args__ = (Index("ix_internal_txn_org_date", "org_id", "txn_date"),)

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("statement_uploads.id", ondelete="CASCADE"), index=True)
    source: Mapped[StatementSource] = mapped_column(str_enum(StatementSource), default=StatementSource.INTERNAL)
