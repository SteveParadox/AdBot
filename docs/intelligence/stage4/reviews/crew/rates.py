"""Cross-format monthly prices when the rate is visible in the label or the value."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from formats import entry, inspect, start  # noqa: E402

REPRESENTATIONS = [("Monthly price", "€18"), ("Price (monthly)", "€18"),
                   ("Price (per month)", "€18"), ("Price", "€18 per month"), ("Price", "€18/month")]
CONTRASTS = [("€18 per month", False), ("€63 per month", True), ("€63 per year", False)]


async def test(layout, label, value, amount, conflict):
    a = entry("a", layout, value)
    if layout == "horizontal":
        a["table_header"] = label
    else:
        a["table_label"] = label
        a["quote"] = label + " " + value
    b = entry("b", "prose", amount)
    result = await inspect(layout, "prose", amount, "River Trial", conflict,
                           supplied={"a": a, "b": b}, question="What is the monthly price of River Trial?")
    return {"label": label, "amount": value, **result}


async def main():
    records = [await test(layout, label, value, amount, disputed) for layout in ("vertical", "horizontal")
               for label, value in REPRESENTATIONS for amount, disputed in CONTRASTS]
    print(json.dumps(records, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-rates-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
