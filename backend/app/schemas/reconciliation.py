from datetime import date, datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    DiscrepancyStatus,
    DiscrepancyType,
    MatchStatus,
    MatchType,
    RunStatus,
    Severity,
)
from app.schemas.statement import TransactionOut

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class ReconciliationRunCreate(BaseModel):
    bank_account_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    date_tolerance_days: int = Field(default=3, ge=0, le=30)
    amount_tolerance: Decimal = Field(default=Decimal("0.00"), ge=0)
    fuzzy_threshold: int = Field(default=85, ge=50, le=100)
    detect_anomalies: bool = True

    @model_validator(mode="after")
    def check_dates(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be on or before date_to")
        return self


class ReconciliationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: RunStatus
    bank_account_id: int | None
    date_from: date | None
    date_to: date | None
    params: dict
    total_bank: int
    total_internal: int
    matched_count: int
    unmatched_bank: int
    unmatched_internal: int
    discrepancy_count: int
    completion_pct: float
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    created_at: datetime


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    match_type: MatchType
    confidence: float
    amount_difference: Decimal
    date_difference_days: int
    status: MatchStatus
    bank_transaction: TransactionOut
    internal_transaction: TransactionOut


class MatchReview(BaseModel):
    status: MatchStatus


class UnmatchedOut(BaseModel):
    side: str  # "bank" | "internal"
    transaction: TransactionOut


class DiscrepancyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    type: DiscrepancyType
    severity: Severity
    status: DiscrepancyStatus
    bank_txn_id: int | None
    internal_txn_id: int | None
    amount: Decimal | None
    description: str
    details: dict
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime


class DiscrepancyUpdate(BaseModel):
    status: DiscrepancyStatus
    resolution_note: str | None = Field(default=None, max_length=2000)
