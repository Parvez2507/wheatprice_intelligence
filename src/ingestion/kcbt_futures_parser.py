"""Parser for KCBT Wheat settlements embedded in USDA AMS report 3223."""
from __future__ import annotations

import re
from dataclasses import dataclass

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Values in report 3223 are quoted in cents per bushel.
CONTRACT_RE = re.compile(
    r"(?P<price>\d{1,4}(?:\.\d{1,4})?)\s*\(\s*"
    r"(?P<month>[A-Za-z]{3})\s+(?P<year>\d{2}|\d{4})\s*\)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class KCBTContract:
    contract_month: str  # YYYY-MM
    contract_label: str  # e.g. Mar 27
    contract_rank: int   # order in the USDA report; 1 = nearest listed
    settle_cents_per_bushel: float
    settle_usd_per_bushel: float


def _year(value: str) -> int:
    number = int(value)
    return 2000 + number if number < 100 else number


def parse_kcbt_contracts(report_text: str) -> list[KCBTContract]:
    """Extract the ordered KCBT Wheat contract settlements from report text.

    The parser intentionally does not guess a value if the KCBT Wheat section
    is absent or malformed. Contract rank preserves the order published by USDA.
    """
    match = re.search(r"\bKCBT\s+Wheat\b", report_text, flags=re.IGNORECASE)
    if not match:
        raise ValueError("KCBT Wheat section not found in report 3223")

    tail = report_text[match.end():]
    # The next exchange section normally begins with MGE Wheat.
    next_section = re.search(r"\bMGE\s+Wheat\b", tail, flags=re.IGNORECASE)
    section = tail[:next_section.start()] if next_section else tail[:2500]

    contracts: list[KCBTContract] = []
    seen_months: set[str] = set()
    for item in CONTRACT_RE.finditer(section):
        month_name = item.group("month").lower()
        if month_name not in MONTHS:
            continue
        year = _year(item.group("year"))
        month = MONTHS[month_name]
        contract_month = f"{year:04d}-{month:02d}"
        if contract_month in seen_months:
            raise ValueError(f"Duplicate KCBT contract month in report: {contract_month}")
        seen_months.add(contract_month)
        cents = float(item.group("price"))
        if cents <= 0:
            raise ValueError(f"Invalid KCBT settlement for {contract_month}: {cents}")
        contracts.append(KCBTContract(
            contract_month=contract_month,
            contract_label=f"{item.group('month').title()} {year % 100:02d}",
            contract_rank=len(contracts) + 1,
            settle_cents_per_bushel=cents,
            settle_usd_per_bushel=cents / 100.0,
        ))

    if not contracts:
        raise ValueError("KCBT Wheat section found, but no contract settlements were parsed")
    return contracts
