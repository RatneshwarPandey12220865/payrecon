"""Unsupervised anomaly detection on bank transactions (Isolation Forest).

The model only *flags* transactions for human investigation. It never changes financial records,
never alters match status and never labels anything as confirmed fraud.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest

from app.core.config import settings
from app.services.matching_engine import TxnRecord


@dataclass
class AnomalyFlag:
    txn_id: int
    score: float  # higher = more unusual, roughly 0..1
    reasons: list[str]


def _features(txns: list[TxnRecord]) -> tuple[np.ndarray, dict]:
    amounts = np.array([float(t.amount) for t in txns])
    abs_amounts = np.abs(amounts)
    log_amt = np.log1p(abs_amounts)
    median = float(np.median(log_amt))
    mad = float(np.median(np.abs(log_amt - median))) or 1e-6

    # How often does this counterparty/description appear? Rare payees are more unusual.
    keys = [(t.counterparty or t.description or "").strip().lower()[:40] for t in txns]
    freq: dict[str, int] = {}
    for k in keys:
        freq[k] = freq.get(k, 0) + 1

    X = np.column_stack(
        [
            log_amt,
            (log_amt - median) / mad,  # robust z-score of size
            np.sign(amounts),
            [t.txn_date.weekday() for t in txns],
            [t.txn_date.day for t in txns],
            [1.0 if t.txn_date.weekday() >= 5 else 0.0 for t in txns],
            [math.log1p(freq[k]) for k in keys],
            [1.0 if abs_amounts[i] >= 1000 and abs_amounts[i] % 1000 == 0 else 0.0 for i in range(len(txns))],
        ]
    )
    stats = {"median_log": median, "mad_log": mad, "freq": freq, "keys": keys}
    return X, stats


def _explain(t: TxnRecord, row: np.ndarray, stats: dict, key: str) -> list[str]:
    reasons = []
    if row[1] > 3:
        reasons.append("amount far above this account's typical size")
    elif row[1] < -3:
        reasons.append("amount far below this account's typical size")
    if row[5] == 1.0:
        reasons.append("weekend transaction")
    if stats["freq"].get(key, 0) == 1:
        reasons.append("first-time counterparty")
    if row[7] == 1.0 and row[1] > 2:
        reasons.append("large round-number amount")
    return reasons or ["unusual combination of amount, timing and counterparty"]


def detect_anomalies(txns: list[TxnRecord], contamination: float | None = None) -> list[AnomalyFlag]:
    if len(txns) < settings.ANOMALY_MIN_SAMPLES:
        return []
    X, stats = _features(txns)
    model = IsolationForest(
        n_estimators=200,
        contamination=contamination or settings.ANOMALY_CONTAMINATION,
        random_state=42,
    )
    labels = model.fit_predict(X)
    raw = -model.score_samples(X)  # higher = more anomalous
    lo, hi = float(raw.min()), float(raw.max())
    span = (hi - lo) or 1.0

    flags = []
    for idx, (t, label) in enumerate(zip(txns, labels)):
        if label == -1:
            flags.append(
                AnomalyFlag(
                    txn_id=t.id,
                    score=round((float(raw[idx]) - lo) / span, 3),
                    reasons=_explain(t, X[idx], stats, stats["keys"][idx]),
                )
            )
    return sorted(flags, key=lambda f: f.score, reverse=True)
