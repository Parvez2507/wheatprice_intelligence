import re
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import json


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = PROJECT_ROOT / "data" / "raw" / "usda"

# USDA futures month symbols:
# F=Jan, G=Feb, H=Mar, J=Apr, K=May, M=Jun,
# N=Jul, Q=Aug, U=Sep, V=Oct, X=Nov, Z=Dec.
MONTH_SYMBOL = r"[FGHJKMNQUVXZ]"
BASIS_VALUE = rf"[+-]?\d+(?:\.\d+)?{MONTH_SYMBOL}"
BASIS_RANGE = rf"{BASIS_VALUE}(?:\s+to\s+{BASIS_VALUE})?"

# Handles UNCH, UP 0.05, DN 0.05, UNCH-UP 7.00,
# UP 0.05-DN 0.02, and similar paired change values.
CHANGE_VALUE = r"(?:UNCH|(?:UP|DN)\s+[\d.]+)"
CHANGE_FIELD = rf"{CHANGE_VALUE}(?:-{CHANGE_VALUE})?"
PRICE_RANGE = r"[\d.]+(?:-[\d.]+)?"


def find_latest_report(report_id: str) -> Path:
    """Find the most recently downloaded text version of a report."""
    files = list(ARCHIVE_DIR.glob(f"report_{report_id}_*.txt"))

    if not files:
        raise FileNotFoundError(
            f"No text report found for USDA report {report_id}"
        )

    return max(files, key=lambda file: file.stat().st_mtime)


def extract_report_date(text: str) -> str:
    """Extract the USDA publication date."""
    match = re.search(
        r"\b(January|February|March|April|May|June|July|August|"
        r"September|October|November|December)\s+"
        r"(\d{1,2}),\s+(\d{4})\b",
        text,
        re.IGNORECASE,
    )

    if not match:
        raise ValueError("Could not identify USDA report date")

    parsed = datetime.strptime(
        f"{match.group(1)} {match.group(2)} {match.group(3)}",
        "%B %d %Y",
    )
    return parsed.date().isoformat()


def _normalize(text: str) -> str:
    """Collapse PDF line breaks and repeated whitespace."""
    return " ".join(text.split())


def _extract_section(
    text: str,
    start_pattern: str,
    end_pattern: str | None,
    section_name: str,
) -> str:
    """Return text between two report headings."""
    start_match = re.search(start_pattern, text, re.IGNORECASE)

    if not start_match:
        raise ValueError(
            f"Could not find the expected report section: {section_name}"
        )

    section_start = start_match.end()

    if end_pattern is None:
        return text[section_start:]

    end_match = re.search(
        end_pattern,
        text[section_start:],
        re.IGNORECASE,
    )

    if not end_match:
        return text[section_start:]

    return text[section_start:section_start + end_match.start()]


def extract_wheat(text: str) -> Decimal:
    """
    Extract the approved wheat Average:
    US #1 Hard Red Winter Wheat -> Mills and Processors ->
    Ordinary protein -> FOB-R -> Current.
    """
    normalized = _normalize(text)

    commodity_section = _extract_section(
        normalized,
        r"US\s*#\s*1\s+Hard\s+Red\s+Winter\s+Wheat\s*\(Bulk\)",
        r"US\s*#\s*\d+",
        "US #1 Hard Red Winter Wheat (Bulk)",
    )

    mills_section = _extract_section(
        commodity_section,
        r"Mills\s+and\s+Processors\s*-\s*Conventional",
        r"(?:Barge\s+Loading\s+Elevators|Terminal\s+Elevators)\s*-\s*Conventional",
        "Mills and Processors - Conventional (wheat)",
    )

    pattern = (
        r"\bBid\s+Ordinary\s+"
        + BASIS_RANGE + r"\s+"
        + rf"(?:{CHANGE_FIELD}\s+)?"
        + PRICE_RANGE + r"\s+"
        + CHANGE_FIELD + r"\s+"
        + r"([\d.]+)\s+"       # Average
        + r"[\d.]+\s+"         # Year Ago
        + r"FOB-R\s+Current\b"
    )

    matches = re.findall(pattern, mills_section, re.IGNORECASE)

    if len(matches) != 1:
        raise ValueError(
            "Expected exactly one approved wheat row "
            f"(Hard Red Winter / Mills and Processors / Ordinary / "
            f"FOB-R / Current), found {len(matches)}"
        )

    return Decimal(matches[0])


def extract_corn(text: str) -> Decimal:
    """
    Extract the approved corn Average:
    US #2 Yellow Corn -> Country Elevators -> North Central ->
    Bid -> DLVD-T -> Current.
    """
    normalized = _normalize(text)

    commodity_section = _extract_section(
        normalized,
        r"US\s*#\s*2\s+Yellow\s+Corn\s*\(Bulk\)",
        r"US\s*#\s*\d+",
        "US #2 Yellow Corn (Bulk)",
    )

    country_section = _extract_section(
        commodity_section,
        r"Country\s+Elevators\s*-\s*Conventional",
        r"(?:Mills\s+and\s+Processors|Terminal\s+Elevators|"
        r"Barge\s+Loading\s+Elevators)\s*-\s*Conventional",
        "Country Elevators - Conventional (corn)",
    )

    pattern = (
        r"\bNorth\s+Central\s+Bid\s+"
        + BASIS_RANGE + r"\s+"
        + rf"(?:{CHANGE_FIELD}\s+)?"
        + PRICE_RANGE + r"\s+"
        + CHANGE_FIELD + r"\s+"
        + r"([\d.]+)\s+"       # Average
        + r"[\d.]+\s+"         # Year Ago
        + r"DLVD-T\s+Current\b"
    )

    matches = re.findall(pattern, country_section, re.IGNORECASE)

    if len(matches) != 1:
        raise ValueError(
            "Expected exactly one approved corn row "
            "(Yellow Corn / Country Elevators / North Central / "
            "DLVD-T / Current), found "
            f"{len(matches)}"
        )

    return Decimal(matches[0])


def parse_report(report_id: str) -> dict:
    """Parse one downloaded USDA report and return its approved price."""
    path = find_latest_report(report_id)
    text = path.read_text(encoding="utf-8")

    report_date = extract_report_date(text)

    if report_id == "3223":
        price = extract_wheat(text)
        commodity = "wheat"
    elif report_id == "3192":
        price = extract_corn(text)
        commodity = "corn"
    else:
        raise ValueError(f"Unsupported report ID: {report_id}")

    return {
        "report_id": report_id,
        "commodity": commodity,
        "report_date": report_date,
        "price_usd_per_bushel": str(price),
        "source_file": path.name,
    }


def main():
    results = [
        parse_report("3223"),
        parse_report("3192"),
    ]

    print("\nEXTRACTED USDA OBSERVATIONS\n")
    print(json.dumps(results, indent=4, ensure_ascii=False))


if __name__ == "__main__":
    main()
