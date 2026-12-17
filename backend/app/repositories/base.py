"""Tenant-aware data access. Every query built here is filtered by org_id, so one organisation can never
read or modify another organisation's records through these repositories."""

from __future__ import annotations

from typing import Generic, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import BankTransaction, InternalTransaction, ReconciliationRun, TransactionMatch

M = TypeVar("M")


class TenantRepository(Generic[M]):
    def __init__(self, db: Session, model: type[M], org_id: int):
        self.db = db
        self.model = model
        self.org_id = org_id

    def query(self) -> Select:
        return select(self.model).where(self.model.org_id == self.org_id)

    def get(self, obj_id: int) -> M | None:
        return self.db.scalar(self.query().where(self.model.id == obj_id))

    def get_or_404(self, obj_id: int) -> M:
        obj = self.get(obj_id)
        if obj is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{self.model.__name__} not found")
        return obj

    def paginate(self, stmt: Select, limit: int, offset: int) -> tuple[list[M], int]:
        total = self.db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
        items = list(self.db.scalars(stmt.limit(limit).offset(offset)).unique())
        return items, total


def run_scope(model, run: ReconciliationRun) -> Select:
    """Transactions that fall inside a run's scope (org, date range, bank account)."""
    stmt = select(model).where(model.org_id == run.org_id)
    if run.date_from:
        stmt = stmt.where(model.txn_date >= run.date_from)
    if run.date_to:
        stmt = stmt.where(model.txn_date <= run.date_to)
    if model is BankTransaction and run.bank_account_id:
        stmt = stmt.where(BankTransaction.bank_account_id == run.bank_account_id)
    return stmt


def unmatched_query(run: ReconciliationRun, side: str) -> Select:
    if side == "bank":
        matched = select(TransactionMatch.bank_txn_id).where(TransactionMatch.run_id == run.id)
        return run_scope(BankTransaction, run).where(BankTransaction.id.not_in(matched)).order_by(BankTransaction.txn_date)
    matched = select(TransactionMatch.internal_txn_id).where(TransactionMatch.run_id == run.id)
    return (
        run_scope(InternalTransaction, run)
        .where(InternalTransaction.id.not_in(matched))
        .order_by(InternalTransaction.txn_date)
    )
