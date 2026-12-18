"""Adjudicate the sanitized browser transcripts for the reported regressions."""
from pathlib import Path
import sys


def substrate(lines):
    cases = [line for line in lines if " witnesses " in line]
    assert len(cases) == 27 and sum(row.endswith("evidence_fetches 1") for row in cases) == 6
    assert "real requests_off_origin_or_unexpected 0" in lines
    assert "damaged requests_off_origin_or_unexpected 0" in lines
    assert "lifecycle delayed response isolated, evidence offsets [0, 1] workspace expiry cleared history" in lines
    return cases


def resilience(lines):
    cases = lines[lines.index("real requests_off_origin_or_unexpected 0") + 1:
                  lines.index("damaged requests_off_origin_or_unexpected 0")]
    assert len(cases) == len({row.split()[0] for row in cases}) == 12
    return {row.split()[0]: row for row in cases}


def fee(lines):
    row, = [row for row in lines if row.startswith("fee details ")]
    return row


if __name__ == "__main__":
    baseline = Path(__file__).with_name("ui-9131f41.txt").read_text().splitlines()
    candidate = Path(sys.argv[1]).read_text().splitlines()
    assert substrate(baseline) == substrate(candidate)
    before, after = resilience(baseline), resilience(candidate)
    assert before.keys() == after.keys()
    for name, row in after.items():
        assert row == f"{name} selected 0 table_subtotal False note_subtotal False", row
    assert "Free shipping" in fee(baseline)
    assert "Delivery fee unverified" in fee(candidate) and "Free shipping" not in fee(candidate)
    print("Reproduced all 27 selection results, corrected the fee caveat and cleared all 12 resilience probes.")
