"""Inspect API-facing partial claims for failed and successful browser jobs."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from format_worker import launch, start  # noqa: E402

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-retained-") as directory:
        engine = start(directory)
        try:
            launch(prose_audit=True)
        finally:
            engine.dispose()
