from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class OverviewOut(BaseModel):
    total_bank_transactions: int
    total_internal_transactions: int
    latest_run_id: int | None
    matched: int
    unmatched: int
    discrepancies_open: int
    completion_pct: float
    unreconciled_amount: Decimal
    discrepancies_by_type: dict[str, int]
    match_types: dict[str, int]


class TrendPoint(BaseModel):
    period: str
    bank_count: int
    internal_count: int
    bank_amount: Decimal
    internal_amount: Decimal


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    details: dict
    created_at: datetime
