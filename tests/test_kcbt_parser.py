import pytest

from src.ingestion.kcbt_futures_parser import parse_kcbt_contracts


def test_parse_kcbt_contracts_converts_cents_to_usd_and_preserves_order():
    text = """Futures Settlements
KCBT
Wheat
553.25 (Mar 25)
562.75 (May 25)
572.25 (Jul 25)
MGE
Wheat
585.75 (Mar 25)
"""
    rows = parse_kcbt_contracts(text)
    assert len(rows) == 3
    assert rows[0].contract_month == "2025-03"
    assert rows[0].contract_rank == 1
    assert rows[0].settle_cents_per_bushel == pytest.approx(553.25)
    assert rows[0].settle_usd_per_bushel == pytest.approx(5.5325)
    assert rows[1].contract_month == "2025-05"


def test_parse_kcbt_contracts_supports_four_digit_year():
    text = "KCBT Wheat 609.00 (Dec 2027) MGE Wheat 610.00 (Dec 2027)"
    rows = parse_kcbt_contracts(text)
    assert rows[0].contract_month == "2027-12"


def test_missing_kcbt_section_fails_closed():
    with pytest.raises(ValueError, match="section not found"):
        parse_kcbt_contracts("CBOT Wheat 500.00 (Mar 27) MGE Wheat 510.00 (Mar 27)")


def test_malformed_kcbt_section_fails_closed():
    with pytest.raises(ValueError, match="no contract settlements"):
        parse_kcbt_contracts("KCBT Wheat not available MGE Wheat 510.00 (Mar 27)")
