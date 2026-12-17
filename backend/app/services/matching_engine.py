"""Transaction matching engine.

Pure-Python and database-free so it can be unit-tested in isolation and reused by the API, Celery workers
or batch scripts. It works on lightweight `TxnRecord`s and returns matches + discrepancies.

Matching passes (each pass only sees records that earlier passes left unmatched):

1. EXACT        same normalised reference and same amount             (confidence 1.00, 0.85 if dates drift)
2. REFERENCE    same reference, amount differs -> AMOUNT_MISMATCH      (confidence 0.70)
3. COMPOSITE    same amount + date window + similar description        (confidence 0.75-0.95)
4. AMOUNT_DATE  same amount + date window, unique on *both* sides      (confidence 0.50-0.70)
5. FUZZY        amount within tolerance + date window + similar text   (confidence <= 0.60, only if tolerance > 0)

Anything left over becomes MISSING_IN_INTERNAL / MISSING_IN_BANK, or DUPLICATE when an identical record
(same reference/description, amount and date) already exists on the same side.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from rapidfuzz import fuzz
from rapidfuzz.utils import default_process

from app.models.enums import DiscrepancyType, MatchType, Severity

_NON_ALNUM = re.compile(r"[^A-Z0-9]")


@dataclass(frozen=True)
class TxnRecord:
    id: int
    txn_date: date
    amount: Decimal
    reference: str | None = None
    description: str | None = None
    counterparty: str | None = None


@dataclass
class MatchingConfig:
    date_tolerance_days: int = 3
    amount_tolerance: Decimal = Decimal("0.00")
    fuzzy_threshold: int = 85
    high_value_threshold: Decimal = Decimal("100000")


@dataclass
class MatchResult:
    bank_id: int
    internal_id: int
    match_type: MatchType
    confidence: float
    amount_difference: Decimal  # bank - internal
    date_difference_days: int


@dataclass
class DiscrepancyResult:
    type: DiscrepancyType
    severity: Severity
    description: str
    bank_id: int | None = None
    internal_id: int | None = None
    amount: Decimal | None = None
    details: dict = field(default_factory=dict)


@dataclass
class MatchingOutcome:
    matches: list[MatchResult]
    discrepancies: list[DiscrepancyResult]
    unmatched_bank_ids: list[int]
    unmatched_internal_ids: list[int]

    @property
    def match_rate(self) -> float:
        total = len(self.matches) + len(self.unmatched_bank_ids) + len(self.unmatched_internal_ids)
        return round(100.0 * len(self.matches) / total, 2) if total else 100.0


def normalize_reference(ref: str | None) -> str | None:
    if not ref:
        return None
    norm = _NON_ALNUM.sub("", str(ref).upper())
    return norm or None


def text_of(t: TxnRecord) -> str:
    return " ".join(p for p in (t.description, t.counterparty) if p)


def similarity(a: TxnRecord, b: TxnRecord) -> float:
    ta, tb = text_of(a), text_of(b)
    if not ta or not tb:
        return 0.0
    return float(fuzz.token_set_ratio(ta, tb, processor=default_process))


def duplicate_key(t: TxnRecord) -> tuple:
    ident = normalize_reference(t.reference) or default_process(text_of(t))
    return (ident, t.amount, t.txn_date)


class MatchingEngine:
    def __init__(self, config: MatchingConfig | None = None):
        self.config = config or MatchingConfig()

    # ------------------------------------------------------------------ public API
    def reconcile(self, bank: list[TxnRecord], internal: list[TxnRecord]) -> MatchingOutcome:
        cfg = self.config
        self._bank = sorted(bank, key=lambda t: (t.txn_date, t.id))
        self._internal = {t.id: t for t in internal}
        self._used_bank: set[int] = set()
        self._used_internal: set[int] = set()
        self._matches: list[MatchResult] = []
        self._discrepancies: list[DiscrepancyResult] = []

        # indexes over the internal side
        self._by_ref: dict[str, list[TxnRecord]] = defaultdict(list)
        self._by_amount: dict[Decimal, list[TxnRecord]] = defaultdict(list)
        self._by_date: dict[date, list[TxnRecord]] = defaultdict(list)
        for t in sorted(internal, key=lambda t: (t.txn_date, t.id)):
            if ref := normalize_reference(t.reference):
                self._by_ref[ref].append(t)
            self._by_amount[t.amount].append(t)
            self._by_date[t.txn_date].append(t)

        self._pass_exact()
        self._pass_reference()
        self._pass_composite()
        self._pass_amount_date()
        if cfg.amount_tolerance > 0:
            self._pass_fuzzy()

        unmatched_bank = [t for t in self._bank if t.id not in self._used_bank]
        unmatched_internal = [t for t in internal if t.id not in self._used_internal]
        self._classify_leftovers(unmatched_bank, self._bank, side="bank")
        self._classify_leftovers(unmatched_internal, internal, side="internal")

        return MatchingOutcome(
            matches=self._matches,
            discrepancies=self._discrepancies,
            unmatched_bank_ids=[t.id for t in unmatched_bank],
            unmatched_internal_ids=[t.id for t in unmatched_internal],
        )

    # ------------------------------------------------------------------ helpers
    def _free(self, t: TxnRecord) -> bool:
        return t.id not in self._used_internal

    def _within_window(self, a: TxnRecord, b: TxnRecord) -> bool:
        return abs((a.txn_date - b.txn_date).days) <= self.config.date_tolerance_days

    def _window_candidates(self, b: TxnRecord):
        tol = self.config.date_tolerance_days
        for offset in range(-tol, tol + 1):
            for t in self._by_date.get(b.txn_date + timedelta(days=offset), ()):
                if self._free(t):
                    yield t

    def _record(self, b: TxnRecord, i: TxnRecord, match_type: MatchType, confidence: float) -> None:
        self._used_bank.add(b.id)
        self._used_internal.add(i.id)
        diff = b.amount - i.amount
        days = (b.txn_date - i.txn_date).days
        self._matches.append(MatchResult(b.id, i.id, match_type, round(confidence, 3), diff, days))

        if diff != 0:
            rel = abs(diff) / abs(i.amount) if i.amount else Decimal(1)
            severity = Severity.HIGH if rel > Decimal("0.05") or abs(diff) >= self.config.high_value_threshold else Severity.MEDIUM
            self._discrepancies.append(
                DiscrepancyResult(
                    DiscrepancyType.AMOUNT_MISMATCH,
                    severity,
                    f"Amount differs by {diff} (bank {b.amount} vs internal {i.amount})",
                    bank_id=b.id,
                    internal_id=i.id,
                    amount=diff,
                    details={"bank_amount": str(b.amount), "internal_amount": str(i.amount), "match_type": match_type.value},
                )
            )
        if abs(days) > self.config.date_tolerance_days:
            self._discrepancies.append(
                DiscrepancyResult(
                    DiscrepancyType.DATE_MISMATCH,
                    Severity.LOW,
                    f"Dates differ by {abs(days)} days (bank {b.txn_date} vs internal {i.txn_date})",
                    bank_id=b.id,
                    internal_id=i.id,
                    amount=b.amount,
                    details={"bank_date": b.txn_date.isoformat(), "internal_date": i.txn_date.isoformat()},
                )
            )

    def _remaining_bank(self):
        return [b for b in self._bank if b.id not in self._used_bank]

    # ------------------------------------------------------------------ passes
    def _pass_exact(self) -> None:
        for b in self._remaining_bank():
            ref = normalize_reference(b.reference)
            if not ref:
                continue
            cands = [i for i in self._by_ref.get(ref, ()) if self._free(i) and i.amount == b.amount]
            if not cands:
                continue
            best = min(cands, key=lambda i: abs((b.txn_date - i.txn_date).days))
            self._record(b, best, MatchType.EXACT, 1.0 if self._within_window(b, best) else 0.85)

    def _pass_reference(self) -> None:
        for b in self._remaining_bank():
            ref = normalize_reference(b.reference)
            if not ref:
                continue
            cands = [i for i in self._by_ref.get(ref, ()) if self._free(i)]
            if not cands:
                continue
            best = min(cands, key=lambda i: (abs(b.amount - i.amount), abs((b.txn_date - i.txn_date).days)))
            self._record(b, best, MatchType.REFERENCE, 0.70)

    def _pass_composite(self) -> None:
        threshold = self.config.fuzzy_threshold
        for b in self._remaining_bank():
            scored = [
                (similarity(b, i), i)
                for i in self._by_amount.get(b.amount, ())
                if self._free(i) and self._within_window(b, i)
            ]
            scored = [(s, i) for s, i in scored if s >= threshold]
            if not scored:
                continue
            sim, best = max(scored, key=lambda si: (si[0], -abs((b.txn_date - si[1].txn_date).days)))
            self._record(b, best, MatchType.COMPOSITE, 0.75 + 0.20 * sim / 100)

    def _pass_amount_date(self) -> None:
        remaining_bank = self._remaining_bank()
        bank_by_amount: dict[Decimal, list[TxnRecord]] = defaultdict(list)
        for b in remaining_bank:
            bank_by_amount[b.amount].append(b)

        for b in remaining_bank:
            if b.id in self._used_bank:
                continue
            cands = [i for i in self._by_amount.get(b.amount, ()) if self._free(i) and self._within_window(b, i)]
            if len(cands) != 1:
                continue  # ambiguous or nothing: leave it for a human
            i = cands[0]
            rivals = [x for x in bank_by_amount[b.amount] if x.id not in self._used_bank and self._within_window(x, i)]
            if len(rivals) != 1:
                continue
            days = abs((b.txn_date - i.txn_date).days)
            self._record(b, i, MatchType.AMOUNT_DATE, max(0.5, 0.70 - 0.05 * days))

    def _pass_fuzzy(self) -> None:
        tol = self.config.amount_tolerance
        threshold = self.config.fuzzy_threshold
        for b in self._remaining_bank():
            scored = [
                (similarity(b, i), i)
                for i in self._window_candidates(b)
                if abs(b.amount - i.amount) <= tol
            ]
            scored = [(s, i) for s, i in scored if s >= threshold]
            if not scored:
                continue
            sim, best = max(scored, key=lambda si: (si[0], -abs(b.amount - si[1].amount)))
            self._record(b, best, MatchType.FUZZY, 0.60 * sim / 100)

    # ------------------------------------------------------------------ leftovers
    def _classify_leftovers(self, unmatched: list[TxnRecord], all_records: list[TxnRecord], side: str) -> None:
        unmatched_ids = {t.id for t in unmatched}
        # Keys of records already "accounted for": matched ones, plus earlier unmatched ones as we go.
        seen: dict[tuple, int] = {}
        for t in sorted(all_records, key=lambda t: (t.txn_date, t.id)):
            if t.id not in unmatched_ids:
                seen.setdefault(duplicate_key(t), t.id)

        for t in sorted(unmatched, key=lambda t: (t.txn_date, t.id)):
            key = duplicate_key(t)
            ids = {"bank_id": t.id} if side == "bank" else {"internal_id": t.id}
            if key in seen:
                self._discrepancies.append(
                    DiscrepancyResult(
                        DiscrepancyType.DUPLICATE,
                        Severity.HIGH,
                        f"Possible duplicate {side} transaction of #{seen[key]} ({t.amount} on {t.txn_date})",
                        amount=t.amount,
                        details={"side": side, "duplicate_of": seen[key]},
                        **ids,
                    )
                )
                continue
            seen[key] = t.id
            severity = Severity.HIGH if abs(t.amount) >= self.config.high_value_threshold else Severity.MEDIUM
            if side == "bank":
                dtype, msg = DiscrepancyType.MISSING_IN_INTERNAL, "Bank transaction has no matching internal record"
            else:
                dtype, msg = DiscrepancyType.MISSING_IN_BANK, "Internal record not found on bank statement"
            self._discrepancies.append(
                DiscrepancyResult(dtype, severity, f"{msg} ({t.amount} on {t.txn_date})", amount=t.amount,
                                  details={"side": side, "reference": t.reference}, **ids)
            )
