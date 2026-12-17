from datetime import date
from decimal import Decimal

from app.models.enums import DiscrepancyType, MatchType
from app.services.matching_engine import MatchingConfig, MatchingEngine, TxnRecord, normalize_reference


def T(id, d, amount, ref=None, desc=None, party=None):
    return TxnRecord(id=id, txn_date=date.fromisoformat(d), amount=Decimal(amount), reference=ref,
                     description=desc, counterparty=party)


def types(outcome):
    return sorted(d.type for d in outcome.discrepancies)


def test_normalize_reference():
    assert normalize_reference(" utr-123/45 ") == "UTR12345"
    assert normalize_reference("") is None
    assert normalize_reference("--") is None


def test_exact_match_by_reference_and_amount():
    out = MatchingEngine().reconcile([T(1, "2026-01-05", "100.00", "UTR1")], [T(10, "2026-01-05", "100.00", "utr1")])
    assert len(out.matches) == 1
    m = out.matches[0]
    assert (m.bank_id, m.internal_id, m.match_type, m.confidence) == (1, 10, MatchType.EXACT, 1.0)
    assert out.discrepancies == []
    assert out.match_rate == 100.0


def test_reference_match_with_amount_mismatch():
    out = MatchingEngine().reconcile([T(1, "2026-01-05", "990.00", "UTR1")], [T(10, "2026-01-05", "1000.00", "UTR1")])
    assert out.matches[0].match_type == MatchType.REFERENCE
    assert out.matches[0].amount_difference == Decimal("-10.00")
    assert types(out) == [DiscrepancyType.AMOUNT_MISMATCH]


def test_exact_match_outside_date_window_flags_date_mismatch():
    out = MatchingEngine(MatchingConfig(date_tolerance_days=2)).reconcile(
        [T(1, "2026-01-15", "50.00", "R1")], [T(10, "2026-01-05", "50.00", "R1")])
    assert out.matches[0].confidence == 0.85
    assert types(out) == [DiscrepancyType.DATE_MISMATCH]


def test_composite_match_without_reference_uses_description():
    bank = [T(1, "2026-02-02", "2500.00", None, "NEFT CR ZENITH FOODS PAYMENT")]
    internal = [T(10, "2026-02-01", "2500.00", "INV-9", "Payment received Zenith Foods", "Zenith Foods"),
                T(11, "2026-02-01", "2500.00", "INV-10", "Payment received Orbit Pharma", "Orbit Pharma")]
    out = MatchingEngine(MatchingConfig(fuzzy_threshold=70)).reconcile(bank, internal)
    assert len(out.matches) == 1
    assert out.matches[0].internal_id == 10
    assert out.matches[0].match_type == MatchType.COMPOSITE


def test_amount_date_match_only_when_unambiguous():
    bank = [T(1, "2026-03-01", "777.00", None, "xyz")]
    out = MatchingEngine().reconcile(bank, [T(10, "2026-03-02", "777.00", None, "abc")])
    assert out.matches[0].match_type == MatchType.AMOUNT_DATE

    ambiguous = MatchingEngine().reconcile(bank, [T(10, "2026-03-02", "777.00", None, "abc"),
                                                  T(11, "2026-03-01", "777.00", None, "def")])
    assert ambiguous.matches == []


def test_missing_and_duplicate_detection():
    bank = [T(1, "2026-01-05", "100.00", "R1"), T(2, "2026-01-05", "100.00", "R1"), T(3, "2026-01-07", "-59.00", None, "BANK CHARGES")]
    internal = [T(10, "2026-01-05", "100.00", "R1"), T(11, "2026-01-09", "400.00", "R9")]
    out = MatchingEngine().reconcile(bank, internal)
    assert len(out.matches) == 1
    assert types(out) == sorted([DiscrepancyType.DUPLICATE, DiscrepancyType.MISSING_IN_INTERNAL,
                                 DiscrepancyType.MISSING_IN_BANK])
    assert set(out.unmatched_bank_ids) == {2, 3}
    assert out.unmatched_internal_ids == [11]


def test_fuzzy_pass_with_amount_tolerance():
    bank = [T(1, "2026-01-05", "995.00", None, "Payment from Kaveri Exports")]
    internal = [T(10, "2026-01-04", "1000.00", None, "Kaveri Exports payment")]
    strict = MatchingEngine(MatchingConfig(amount_tolerance=Decimal("0"))).reconcile(bank, internal)
    assert strict.matches == []
    loose = MatchingEngine(MatchingConfig(amount_tolerance=Decimal("10"), fuzzy_threshold=80)).reconcile(bank, internal)
    assert loose.matches[0].match_type == MatchType.FUZZY
    assert DiscrepancyType.AMOUNT_MISMATCH in types(loose)


def test_each_internal_record_matched_at_most_once():
    bank = [T(i, "2026-01-05", "100.00", "R1") for i in range(1, 4)]
    internal = [T(10, "2026-01-05", "100.00", "R1"), T(11, "2026-01-05", "100.00", "R1")]
    out = MatchingEngine().reconcile(bank, internal)
    assert len({m.internal_id for m in out.matches}) == len(out.matches) == 2
