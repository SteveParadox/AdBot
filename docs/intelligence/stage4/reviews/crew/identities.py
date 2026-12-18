"""Ordered product names whose distinguishing information includes punctuation or number tokens."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subjects import inspect, start  # noqa: E402

PAIRS = (
    ("Trek 20", "Trek 21"),
    ("Nadir 2.0", "Nadir 2.1"),
    ("C# Primer", "C Primer"),
    ("C++ Studio", "C Studio"),
    (".NET Classroom", "NET Classroom"),
    ("A.I. Scanner", "I.A. Scanner"),
    ("Shift 4 Pro", "Shift Pro 4"),
    ("Winds", "Wind"),
)


async def main():
    records = [await inspect(subject, actor, "{} costs €31.")
               for subject, alternate in PAIRS for actor in (subject, alternate)]
    print(json.dumps(records, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-identity-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
