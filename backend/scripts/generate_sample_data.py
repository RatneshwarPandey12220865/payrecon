"""Generate a synthetic bank statement + internal ledger with deliberate discrepancies.

    python scripts/generate_sample_data.py --rows 500 --out sample_data

Injected problems: missing records on each side, duplicate bank postings, amount mismatches,
settlement date drift, re-worded descriptions, missing references and a few outsized payments.
"""

import argparse
import sys
import csv
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

CUSTOMERS = ["Acme Retail Pvt Ltd", "Bluestone Traders", "Zenith Foods", "Nova Logistics", "Orbit Pharma",
             "Sunrise Textiles", "Pixel Studios", "Greenleaf Organics", "Metro Hardware", "Lotus Hospitality",
             "Vertex Software", "Kaveri Exports", "Indus Motors", "Crescent Healthcare", "Summit Builders"]
VENDORS = ["AWS India", "Office Rent - Prestige", "BESCOM Electricity", "Airtel Broadband", "Payroll Transfer",
           "GST Payment", "Courier - BlueDart", "Zoho Subscription"]


def main(rows: int, out: Path, seed: int) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    start = date(2026, 1, 1)
    internal, bank = [], []

    for n in range(rows):
        d = start + timedelta(days=rng.randint(0, 89))
        if rng.random() < 0.7:
            party = rng.choice(CUSTOMERS)
            amount = Decimal(rng.randint(500, 250000)) + Decimal(rng.randint(0, 99)) / 100
            desc = f"Payment received {party}"
        else:
            party = rng.choice(VENDORS)
            amount = -(Decimal(rng.randint(1000, 90000)) + Decimal(rng.randint(0, 99)) / 100)
            desc = f"Payment to {party}"
        ref = f"UTR{2026000000 + n}"
        internal.append({"date": d, "reference": ref, "description": desc, "counterparty": party, "amount": amount})

        r = rng.random()
        if r < 0.04:
            continue  # missing on bank statement
        b = {"date": d, "reference": ref, "description": desc.upper(), "counterparty": party, "amount": amount}
        if r < 0.10:
            b["date"] = d + timedelta(days=rng.randint(1, 2))  # settlement delay (within tolerance)
        elif r < 0.13:
            b["amount"] = amount - Decimal(rng.choice([10, 25, 99, 500]))  # bank charges / short payment
        elif r < 0.20:
            b["reference"] = ""  # bank dropped the reference -> needs composite matching
            b["description"] = f"NEFT CR {party.upper()} PAYMENT"
        elif r < 0.22:
            b["date"] = d + timedelta(days=rng.randint(6, 10))  # late posting (date mismatch)
        bank.append(b)
        if rng.random() < 0.015:
            bank.append(dict(b))  # duplicate posting

    # Bank-only items: charges, interest, unknown receipts, and a few outsized payments (anomalies)
    for _ in range(max(3, rows // 60)):
        d = start + timedelta(days=rng.randint(0, 89))
        bank.append({"date": d, "reference": "", "description": "BANK CHARGES SMS ALERT", "counterparty": "",
                     "amount": -Decimal(rng.choice([59, 118, 236]))})
    for _ in range(3):
        d = start + timedelta(days=rng.randint(0, 89))
        bank.append({"date": d, "reference": f"IMPS{rng.randint(10**8, 10**9)}", "description": "IMPS CR UNKNOWN SENDER",
                     "counterparty": "Unknown", "amount": Decimal(rng.choice([2500000, 4999999, 1750000]))})

    def write(path: Path, records: list[dict], date_fmt: str) -> None:
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Date", "Reference", "Description", "Counterparty", "Amount"])
            for rec in sorted(records, key=lambda x: x["date"]):
                w.writerow([rec["date"].strftime(date_fmt), rec["reference"], rec["description"], rec["counterparty"],
                            f"{rec['amount']:.2f}"])

    write(out / "internal_ledger.csv", internal, "%Y-%m-%d")
    write(out / "bank_statement.csv", bank, "%d/%m/%Y")  # banks often use DD/MM/YYYY
    print(f"Wrote {len(internal)} internal and {len(bank)} bank rows to {out.resolve()}")


if __name__ == "__main__":
    # Windows consoles default to cp1252, which cannot print ₹ or arrows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=500)
    parser.add_argument("--out", type=Path, default=Path("sample_data"))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    main(args.rows, args.out, args.seed)
