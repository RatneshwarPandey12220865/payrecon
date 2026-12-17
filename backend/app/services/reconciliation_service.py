"""Orchestrates a reconciliation run: load -> match -> detect anomalies -> persist results atomically."""

from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import (
    BankTransaction,
    Discrepancy,
    DiscrepancyType,
    InternalTransaction,
    ReconciliationRun,
    RunStatus,
    Severity,
    TransactionMatch,
)
from app.repositories import run_scope
from app.services.anomaly_service import detect_anomalies
from app.services import notification_service
from app.services.audit_service import log_action
from app.services.matching_engine import MatchingConfig, MatchingEngine, TxnRecord

logger = logging.getLogger(__name__)


def _to_record(t) -> TxnRecord:
    return TxnRecord(id=t.id, txn_date=t.txn_date, amount=Decimal(t.amount), reference=t.reference,
                     description=t.description, counterparty=t.counterparty)


def _load(db: Session, model, run: ReconciliationRun) -> list:
    return list(db.scalars(run_scope(model, run)))


def execute_run(db: Session, run_id: int) -> None:
    run = db.get(ReconciliationRun, run_id)
    if run is None or run.status not in (RunStatus.QUEUED, RunStatus.FAILED):
        return
    run.status = RunStatus.RUNNING
    run.started_at = utcnow()
    run.error = None
    db.commit()

    try:
        bank = [_to_record(t) for t in _load(db, BankTransaction, run)]
        internal = [_to_record(t) for t in _load(db, InternalTransaction, run)]
        params = run.params or {}
        config = MatchingConfig(
            date_tolerance_days=int(params.get("date_tolerance_days", 3)),
            amount_tolerance=Decimal(str(params.get("amount_tolerance", "0"))),
            fuzzy_threshold=int(params.get("fuzzy_threshold", 85)),
        )
        outcome = MatchingEngine(config).reconcile(bank, internal)

        # A re-run replaces previous results for this run inside one DB transaction.
        db.query(TransactionMatch).filter(TransactionMatch.run_id == run.id).delete()
        db.query(Discrepancy).filter(Discrepancy.run_id == run.id).delete()

        db.add_all(
            TransactionMatch(org_id=run.org_id, run_id=run.id, bank_txn_id=m.bank_id, internal_txn_id=m.internal_id,
                             match_type=m.match_type, confidence=m.confidence, amount_difference=m.amount_difference,
                             date_difference_days=m.date_difference_days)
            for m in outcome.matches
        )
        discrepancies = [
            Discrepancy(org_id=run.org_id, run_id=run.id, type=d.type, severity=d.severity, bank_txn_id=d.bank_id,
                        internal_txn_id=d.internal_id, amount=d.amount, description=d.description, details=d.details)
            for d in outcome.discrepancies
        ]

        if params.get("detect_anomalies", True):
            by_id = {t.id: t for t in bank}
            for flag in detect_anomalies(bank):
                t = by_id[flag.txn_id]
                discrepancies.append(
                    Discrepancy(org_id=run.org_id, run_id=run.id, type=DiscrepancyType.ANOMALY,
                                severity=Severity.HIGH if flag.score > 0.85 else Severity.LOW,
                                bank_txn_id=t.id, amount=t.amount,
                                description=f"Unusual transaction pattern flagged for review: {', '.join(flag.reasons)}",
                                details={"anomaly_score": flag.score, "reasons": flag.reasons,
                                         "model": "IsolationForest", "advisory_only": True})
                )
        db.add_all(discrepancies)

        run.total_bank = len(bank)
        run.total_internal = len(internal)
        run.matched_count = len(outcome.matches)
        run.unmatched_bank = len(outcome.unmatched_bank_ids)
        run.unmatched_internal = len(outcome.unmatched_internal_ids)
        run.discrepancy_count = len(discrepancies)
        run.completion_pct = outcome.match_rate
        run.status = RunStatus.COMPLETED
        run.finished_at = utcnow()
        log_action(db, run.org_id, None, "reconciliation.completed", "reconciliation_run", run.id,
                   {"matched": run.matched_count, "discrepancies": run.discrepancy_count})
        db.flush()  # discrepancies must be visible to the notification's severity check
        notification_service.run_completed(db, run)
        db.commit()
    except Exception as exc:
        logger.exception("Reconciliation run %s failed", run_id)
        db.rollback()
        run = db.get(ReconciliationRun, run_id)
        run.status = RunStatus.FAILED
        run.error = str(exc)[:2000]
        run.finished_at = utcnow()
        notification_service.run_failed(db, run)
        db.commit()
