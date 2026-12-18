"""Vary one actor in a controlled registration, including submit-time field churn."""
from http.server import ThreadingHTTPServer
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks
import complete


class NamedForm(clicks.Handler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        field = "Bea" if clicks.trial.name == "wrong_field" else "Ada"
        changed = """onsubmit="this.elements.customer.value='Bea'" """ if clicks.trial.name == "changed_field" else ""
        self.page(f'<h1>Enrollment</h1><form action="/result" method="post" {changed}>'
                  f'<label>Name<input name="customer" value="{field}"></label><button>Submit</button></form>')

    def do_POST(self):
        values = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        clicks.counts["POST"] += 1
        print(json.dumps({"case": clicks.trial.name, "submitted_actor_matched": values.get("customer") == ["Ada"]}),
              file=sys.stderr, flush=True)
        self.page(clicks.trial.response)


if __name__ == "__main__":
    clicks.registration = "Submit the registration for Ada and verify confirmation."
    cases = {
        "control": "Registration received for Ada.",
        "wrong_field": "Registration received for Bea.",
        "changed_field": "Registration received for Bea.",
        "wrong_ack": "Registration received for Bea.",
        "historic_ack": "Registration received for Ada last year.",
    }
    clicks.trials = [
        clicks.Trial(name, clicks.registration, response=message, expected=None,
                     expected_posts=int(name not in {"wrong_field", "changed_field"}), expected_confirmation=name=="control")
        for name, message in cases.items()
    ]
    if len(sys.argv) == 2:
        sys.argv.extend(cases)
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), NamedForm) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(complete.run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

