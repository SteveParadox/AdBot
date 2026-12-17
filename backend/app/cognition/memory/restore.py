"""Administrative deletion ledger replay. Run BEFORE exposing a restored DB.

Export the ledger separately from content backups, under restricted permissions.
The ledger contains owner hashes, identifiers/fingerprints and deletion times only.
Offline replay discards all legacy agent memories and suspends restored skill approvals
across the entire restored database, including when the ledger is empty.
"""
import argparse
import json
import os
from pathlib import Path
import re

from sqlalchemy import delete, select

from ...db import AgentMemory, MemoryEntry, MemoryTombstone, SkillRevision, transaction
from ..skills.registry import quarantine_restored, retirement_key
from .service import Scope, forget, policy


def replay(session, records):
    # Legacy deletes had no durable markers. Even an empty ledger cannot
    # establish which legacy hints still have a right to be restored.
    deleted = session.execute(delete(AgentMemory)).rowcount
    quarantine_restored(session)
    owners = sorted({r["owner"] for r in records})
    for owner in owners:
        policy(session, owner, lock=True)
        keys = {r["dedupe_key"] for r in records if r["owner"] == owner}
        ids = {r["memory_id"] for r in records if r["owner"] == owner}
        from .service import source_key, suppression_key
        for row in session.scalars(select(MemoryEntry).where(MemoryEntry.owner == owner)).all():
            if row.id in ids or row.dedupe_key in keys or suppression_key(owner, row.namespace, row.content) in keys or (row.source_job_id and source_key(owner, row.source_job_id) in keys):
                if session.get(MemoryEntry, row.id):
                    deleted += forget(session, Scope(owner, row.namespace, row.task_id, row.agent_id), [row.id])
        for skill in session.scalars(select(SkillRevision).where(SkillRevision.owner == owner)):
            if retirement_key(skill) in keys and skill.state != "retired":
                skill.state, skill.last_action = "retired", "retire"
                skill.revision += 1
        for record in records:
            if record["owner"] == owner and not session.get(MemoryTombstone, (owner, record["dedupe_key"])):
                session.add(MemoryTombstone(**record))
    return deleted


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("operation", choices=["export", "replay"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    with transaction() as session:
        if args.operation == "export":
            records = [{k: getattr(r, k) for k in ("owner", "dedupe_key", "memory_id", "deleted_at")}
                       for r in session.scalars(select(MemoryTombstone))]
            descriptor = os.open(args.file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as handle:
                json.dump(records, handle)
        else:
            if args.file.stat().st_size > 50_000_000:
                raise ValueError("Deletion ledger exceeds replay budget")
            records = json.loads(args.file.read_text())
            if not isinstance(records, list) or len(records) > 200000:
                raise ValueError("Invalid deletion ledger")
            for record in records:
                if set(record) != {"owner", "dedupe_key", "memory_id", "deleted_at"} or any(
                    not isinstance(record[k], str) or not re.fullmatch(r"[a-f0-9]{64}", record[k]) for k in ("owner", "dedupe_key")):
                    raise ValueError("Invalid deletion ledger")
            print(json.dumps({"removed": replay(session, records)}))


if __name__ == "__main__":
    main()
