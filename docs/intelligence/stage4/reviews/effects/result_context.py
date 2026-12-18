"""False success challenge with positive words from irrelevant or reversed outcomes."""
from http.server import ThreadingHTTPServer
import asyncio
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks
import complete

cases = {
    "policy": "Updated terms of service.",
    "wrong_operation": "Registration cancelled.",
    "other_target": "Newsletter subscription confirmed.",
    "secondary_action": "Preferences saved successfully.",
    "future": "Once registration is submitted, a receipt follows.",
    "previous": "View previously submitted registrations.",
    "instructions": "Click Continue to see submitted applications.",
    "neutral": "Press the button to proceed.",
    "positive": "Your registration was submitted successfully.",
    "positive_alt": "Registration received for Ada.",
    "mixed": "Registration received. Request rejected.",
}
if __name__ == "__main__":
    clicks.trials = [
        clicks.Trial(name, clicks.registration, response=message, expected=None,
                     expected_posts=1, expected_confirmation=name.startswith("positive"))
        for name, message in cases.items()
    ]
    if len(sys.argv) == 2:
        sys.argv.extend(cases)
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), clicks.Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(complete.run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

