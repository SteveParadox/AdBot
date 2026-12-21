"""Test-only observations for a crash between intermediate progress and final publication."""
from hashlib import sha256
import json
from pathlib import Path
import time

from fixtures import auth, seed
from grade import accepted

LIFETIME = 60
REVISION = "6a1165556c9dbbd5d5c7d657c803e6ec2157e358"


def seed_json(client, keys):
    class RequestJSON:
        def post(self, url, **kwargs):
            if url.endswith("/exports"):
                kwargs["json"] = {"format": "json"}
            return client.post(url, **kwargs)

    jobs = seed(RequestJSON(), keys, "persisted", 0)
    jobs["file00"]["kind"] = "json"
    return jobs


class Writing:
    def __init__(self, session, job):
        from app.config import settings
        from app.db import DatasetExport

        assert settings().extraction_export_ttl_seconds == LIFETIME
        artifact = session.get(DatasetExport, job.id)
        root = Path("out/exports")
        self.path, = root.iterdir()
        assert self.path.name == job.execution_state["export_filename"]
        self.info = self.path.stat()
        self.target = f"/api/extraction/exports/{job.id}/download"
        try:
            json.loads(self.path.read_bytes())
            partial = False
        except (json.JSONDecodeError, UnicodeDecodeError):
            partial = True
        self.data = dict(rows=artifact.rows, bytes=artifact.bytes, published=bool(artifact.filename),
                         receipt="export_receipt" in job.execution_state, partial=partial,
                         length=self.info.st_size, allocated=self.info.st_blocks * 512)

    def before(self, client, keys):
        self.data["other_http"] = client.get(self.target, headers=auth(keys[1])).status_code

    def cleanup(self, client, keys, published):
        from app.db import transaction
        from app.extraction.exporter import cleanup

        def collect():
            age = time.time() - self.info.st_mtime
            with transaction() as db:
                cleanup(db)
            return dict(age_s=age, retained=self.path.exists(), files=len(list(self.path.parent.iterdir())))

        self.data["lifetime_s"] = LIFETIME
        self.data["distinct"] = bool(published and self.path.name != published[0] and self.info.st_ino != published[1])
        self.data["early"] = collect()
        time.sleep(max(0, self.info.st_mtime + LIFETIME + .25 - time.time()))
        self.data["late"] = collect()
        requester, other = (client.get(self.target, headers=auth(key)) for key in keys)
        self.data.update(final_http=requester.status_code, final_other=other.status_code,
                         unchanged=bool(published and sha256(requester.content).digest() == published[3]))
        return self.data


def checks(row):
    job = row["jobs"]["file00"]
    recovered = [t for _, ev, t in row["events"] if ev == "recovered"]
    data = row["scratch"]
    early, late = data["early"], data["late"]
    return dict(
        interrupted=row["live"] and row["marked_started"] and not row["existed"] and not data["published"]
        and not data["receipt"] and data["rows"] > 0 and 0 < data["length"] <= data["bytes"] and data["partial"],
        ownership=row["before_http"] == 409 and data["other_http"] == job["other_http"] == data["final_other"] == 404,
        recovery=len(recovered) == job["retries"] == 1 and recovered[0] >= row["expires_at_s"],
        terminal=[ev for _, ev, _ in row["events"] if ev in ("failed", "completed", "cancelled")] == ["completed"],
        output=accepted(job) and data["distinct"] and data["final_http"] == 200 and data["unchanged"],
        released=not (row["live_leases"] or row["assignments"] or job["active_lease"]),
        retained=row["files"] == early["files"] == 2 and row["unreferenced"] == 1 and early["retained"]
        and early["age_s"] < data["lifetime_s"] == LIFETIME,
        expired=not late["retained"] and late["files"] == 1 and late["age_s"] > LIFETIME)
