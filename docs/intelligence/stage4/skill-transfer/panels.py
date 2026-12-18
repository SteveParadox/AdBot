"""Reproduce synthetic field-format validation separately from the frozen worker probe."""
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tempfile


def compare(field, value):
    from app.agent.review_protocol import digest
    from app.cognition.skills import field_lookup as lookup, field_validation as checks

    shape = lookup.infer(value)
    plan = digest(["public-replay", lookup.ENGINE, field, asdict(shape)])
    panel = digest([checks.SUITE, plan, "developer-check"])[:32]
    receipt = checks.evaluate(plan, field, shape, panel)
    assert checks.compatible(receipt) and receipt == checks.evaluate(plan, field, shape, panel)
    missed, untyped = [], []
    for case in checks.FRESH + checks.REJECT:
        seed = digest([checks.SUITE, plan, panel, case])
        data, expected = checks._fixture(case, field, shape, seed)
        if checks._literal(*data) != expected:
            missed.append(case)
        result = lookup.read(*data)
        if (result.reference if result and result.context is not None else None) != expected:
            untyped.append(case)
    assert receipt["baseline_passed"] == checks.SIZE - min(len(missed), len(untyped))
    return {"field": field, "shape": asdict(shape), "validation": receipt,
            "literal_missed": missed, "without_format_missed": untyped}


def main():
    root = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(root / "scripts"))
    from benchmark_stage4_memory import configure

    with tempfile.TemporaryDirectory(prefix="adbot-field-panels-") as directory:
        configure(root, Path(directory))
        rows = [compare(label, value) for label, value in (
            ("Sensor reference", "R-123.X"), ("Renewal date", "2028-10-12"),
            ("Station count", "41"), ("Test score", "22.75"), ("Travel distance", "128.4 km"),
            ("Vessel volume", "68 L"))]
        print(json.dumps({"use": "deterministic developer replay only", "panels": rows}, indent=2))


if __name__ == "__main__":
    main()
