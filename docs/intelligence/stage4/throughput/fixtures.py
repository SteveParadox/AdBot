"""Two test workspaces and local queue contracts. The only web requests target the private loopback server."""
import asyncio
from hashlib import sha256
from http.server import BaseHTTPRequestHandler
import json
import time

MIXED = ("burst", "mixed")
FAULTS = ("abandoned", "persisted", "cancelled", "overdue")
AGING = 300
FIELDS = ("code", "name")


def inventory(group, count):
    return [{"code": f"F{group}-{n:03}", "name": f"Supply {n + 1} Group {group}"} for n in range(count)]


def pages():
    def table(rows, total, link=""):
        body = "".join(f'<tr><td class="key">{r["code"]}</td><td class="name">{r["name"]}</td></tr>' for r in rows)
        return (f'<!doctype html><title>Stockroom</title><main><h1>Stockroom</h1><section>'
                f'<table aria-rowcount="{total}"><thead><tr><th>Code</th><th>Name</th></tr></thead>'
                f'<tbody>{body}</tbody></table></section>{link}</main>').encode()

    result = {"/batch": table(inventory(6, 9), 9)}
    for owner in (0, 1):
        rows = inventory(4 + owner, 12)
        result[f"/stock/{owner}"] = table(rows[:6], 12, '<a rel="next" href="?page=2">Next page</a>')
        result[f"/stock/{owner}?page=2"] = table(rows[6:], 12)
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/robots.txt":
            content = b"User-agent: *\nAllow: /\n"
            kind = "text/plain"
        elif self.path in self.server.pages:
            content = self.server.pages[self.path]
            kind = "text/html"
        else:
            self.server.other += 1
            self.send_error(404)
            return
        self.server.reads.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def reject(self):
        self.server.blocked += 1
        self.send_error(405)

    do_POST = do_PUT = do_DELETE = do_PATCH = reject


def auth(key):
    return {"Authorization": "Bearer " + key}


def seed(client, keys, profile, port):
    from app.db import AutomationControl, ExtractedRecord, Job, Website, transaction
    from app.config import settings

    def post(owner, url, **payload):
        reply = client.post("/api/" + url, headers=auth(keys[owner]), json=payload)
        if reply.status_code != 201:
            raise ValueError(f"Fixture preparation failed {url} ({reply.status_code})")
        return reply.json()

    config = dict(max_pages=5, max_depth=2, delay_seconds=.1, max_duration_seconds=120,
                  screenshots=False, respect_robots=True)
    with transaction() as session:
        session.add(AutomationControl(id=1, policy={"concurrency": settings().max_concurrency}))
        sites = {}
        # Reserved domain identities for already-stored rows. No browser is assigned to these sites.
        for group in range(4):
            host = f"source-{group}.invalid"
            site = Website(owner=sha256(keys[group % 2].encode()).hexdigest(), name=f"Warehouse {group}",
                           base_url=f"https://{host}/", allowed_domains=[host], configuration=config)
            session.add(site)
            session.flush()
            sites[group] = site.id

    def dataset(owner, site):
        schema = post(owner, "extraction/schemas", definition={
            "name": "Stock", "record_selector": "tbody tr", "identity_fields": ["code"],
            "fields": {k: dict(type="string", method="css", selector=s, required=True)
                       for k, s in zip(FIELDS, (".key", ".name"), strict=True)}})
        return post(owner, "extraction/datasets", name="Shelves", website_id=site, schema_id=schema["id"])["id"]

    datasets = {}
    for group in sites:
        datasets[group] = dataset(group % 2, sites[group])
        with transaction() as session:
            for row in inventory(group, 100):
                session.add(ExtractedRecord(
                    dataset_id=datasets[group], data=row, original=row, identity=sha256(row["code"].encode()).hexdigest(),
                    content_hash=sha256(json.dumps(row, sort_keys=True).encode()).hexdigest(), provenance={},
                    validation_status="valid"))

    jobs = {}

    def insert(name, owner, group, kind, key, **extra):
        jobs[name] = dict(owner=owner, group=group, kind=kind, key=key, **extra)

    def local(owner, path):
        return post(owner, "websites", name="Counter", base_url=f"http://127.0.0.1:{port}{path}",
                    allowed_domains=["127.0.0.1"], authorized=True, configuration=config)["id"]

    if profile == "mixed":
        for owner in range(2):
            job = post(owner, "agent/tasks", website_id=local(owner, f"/stock/{owner}"), mode="autonomous",
                       objective="Collect all rows in the table.", max_tokens=2000, max_steps=20, memory_enabled=False,
                       session_persistence=False, allow_downloads=False, allow_form_input=False,
                       allow_search_input=False, visual_reasoning=False)
            insert(f"table{owner}", owner, 4, "agent", job["id"])
        target = dataset(1, local(1, "/batch"))
        insert("stock", 1, 4, "extraction", post(1, f"extraction/datasets/{target}/run")["id"], dataset=target)
    order = (0, 0, 1, 2, 3, 2, 1, 3)
    for index, group in enumerate(order * 2 if profile in MIXED else [0]):
        owner = group % 2
        kind = ("csv", "json")[sum(j["group"] == group for j in jobs.values()) % 2]
        created = post(owner, f"extraction/datasets/{datasets[group]}/exports", format=kind)
        insert(f"file{index:02}", owner, group, kind, created["job_id"])

    if profile in MIXED:
        with transaction() as session:
            parent = session.get(Job, jobs["file02"]["key"])
            session.get(Job, jobs["file08"]["key"]).depends_on = parent.id
            aged = session.get(Job, jobs["file15"]["key"])
            aged.priority = -2
            aged.created_at -= AGING * 4
    return jobs


def interrupt(profile, jobs):
    from sqlalchemy import select
    from app.db import Job, Lease, DatasetExport, transaction
    from app.extraction.exporter import export
    from app.jobs import claim
    from app.worker import execute

    key, token = claim()
    assert key == jobs["file00"]["key"]
    if profile == "persisted":
        export(key, token)
    with transaction() as session:
        job = session.get(Job, key)
        original = session.get(DatasetExport, key).filename
        job.lease_until = time.time() - 1
        job.started_at = job.lease_until - (125 if profile == "overdue" else 30)
        job.cancel_requested = profile == "cancelled"
        for row in session.scalars(select(Lease).where(Lease.token == token)):
            row.expires_at = job.lease_until
    try:
        asyncio.run(execute(key, token))
    except InterruptedError:
        pass
    with transaction() as session:
        stale_silent = (
            session.get(Job, key).status == "running" and session.get(DatasetExport, key).filename == original
        )
    return {"stale_silent": stale_silent, "original": original}
