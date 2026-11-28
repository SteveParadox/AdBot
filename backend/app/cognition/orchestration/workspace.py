"""Durable, opt-in coordination of submitted read-only research artifacts.

This module is not a dispatcher. Only authenticated, policy-checked server
callers may use it. Source IDs and source groups must come from the existing
retrieval/provenance layer, never from model output.
"""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .contracts import AgentRole, CollaborationPlan, dependency_order

_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_plan (
 workspace TEXT NOT NULL, id TEXT NOT NULL, objective TEXT NOT NULL,
 sources TEXT NOT NULL, budget INTEGER NOT NULL, spent INTEGER NOT NULL DEFAULT 0,
 cancelled INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(workspace,id)
);
CREATE TABLE IF NOT EXISTS research_item (
 workspace TEXT NOT NULL, plan TEXT NOT NULL, id TEXT NOT NULL,
 role TEXT NOT NULL, objective TEXT NOT NULL, deps TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'pending', attempt INTEGER NOT NULL DEFAULT 0,
 allocation INTEGER NOT NULL DEFAULT 0, result TEXT,
 PRIMARY KEY(workspace,plan,id),
 FOREIGN KEY(workspace,plan) REFERENCES research_plan(workspace,id)
);
CREATE TABLE IF NOT EXISTS research_evidence (
 workspace TEXT NOT NULL, plan TEXT NOT NULL, id TEXT NOT NULL,
 item TEXT NOT NULL, source TEXT NOT NULL, claim TEXT NOT NULL, value TEXT NOT NULL,
 excerpt TEXT NOT NULL,
 PRIMARY KEY(workspace,plan,id),
 FOREIGN KEY(workspace,plan,item) REFERENCES research_item(workspace,plan,id)
);
"""


def _string(value: str, limit: int = 4096) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid text")
    return value


def _positive(value: int) -> int:
    if type(value) is not int or not 0 < value <= 10**9:
        raise ValueError("Invalid resource units")
    return value


class ResearchWorkspace:
    """File-backed SQLite reference adapter; one transaction per mutation.

    Workspace identifiers must be resolved by the authenticated caller.
    Budget units are caller-defined, immutable within a plan; reservations
    are charged conservatively and never refunded after a failure.
    """

    def __init__(self, path: str | Path):
        if str(path) == ":memory:":
            raise ValueError("A durable database path is required")
        self.path = str(path)
        with self._transaction() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _plan(db, workspace, plan):
        row = db.execute(
            "SELECT * FROM research_plan WHERE workspace=? AND id=?", (workspace, plan)
        ).fetchone()
        if row is None:
            raise LookupError("Unknown research plan")
        return row

    @staticmethod
    def _item(db, workspace, plan, item):
        row = db.execute(
            "SELECT * FROM research_item WHERE workspace=? AND plan=? AND id=?",
            (workspace, plan, item),
        ).fetchone()
        if row is None:
            raise LookupError("Unknown research item")
        return row

    def create(self, plan_id: str, plan: CollaborationPlan,
               sources: dict[str, str], budget: int) -> None:
        """Sources map previously authorized evidence source IDs to independent groups."""
        _string(plan_id, 256)
        _positive(budget)
        if not isinstance(plan, CollaborationPlan):
            raise ValueError("Invalid plan")
        _string(plan.workspace_id, 256)
        _string(plan.objective)
        if not isinstance(sources, dict) or not 1 <= len(sources) <= 1000:
            raise ValueError("Explicit authorized sources required")
        for source, group in sources.items():
            _string(source, 256)
            _string(group, 256)
        for item in plan.items:
            _string(item.item_id, 256)
            _string(item.objective)
        dependency_order(plan.items)
        with self._transaction() as db:
            db.execute(
                "INSERT INTO research_plan(workspace,id,objective,sources,budget) VALUES(?,?,?,?,?)",
                (plan.workspace_id, plan_id, plan.objective, json.dumps(sources), budget),
            )
            db.executemany(
                "INSERT INTO research_item(workspace,plan,id,role,objective,deps) VALUES(?,?,?,?,?,?)",
                [(plan.workspace_id, plan_id, i.item_id, i.role.value, i.objective,
                  json.dumps(i.dependencies)) for i in plan.items],
            )

    def reserve(self, workspace: str, plan: str, item: str, units: int) -> int:
        """Record an externally authorized attempt; no work is launched here."""
        _positive(units)
        with self._transaction() as db:
            p = self._plan(db, workspace, plan)
            row = self._item(db, workspace, plan, item)
            if p["cancelled"] or row["state"] not in ("pending", "failed"):
                raise ValueError("Attempt not allowed")
            if row["attempt"] >= 3:
                raise ValueError("Attempt limit reached")
            if any(self._item(db, workspace, plan, d)["state"] != "complete"
                   for d in json.loads(row["deps"])):
                raise ValueError("Dependencies incomplete")
            if p["spent"] + units > p["budget"]:
                raise ValueError("Plan budget exhausted")
            attempt = row["attempt"] + 1
            db.execute("UPDATE research_plan SET spent=spent+? WHERE workspace=? AND id=?",
                       (units, workspace, plan))
            db.execute(
                "UPDATE research_item SET state='active',attempt=?,allocation=? "
                "WHERE workspace=? AND plan=? AND id=?",
                (attempt, units, workspace, plan, item),
            )
            return attempt

    def finish(self, workspace: str, plan: str, item: str, attempt: int,
               evidence: list[dict[str, str]], summary: str) -> None:
        """Atomically commit source-bound findings from the current attempt."""
        _positive(attempt)
        _string(summary, 16000)
        if not isinstance(evidence, list) or not 1 <= len(evidence) <= 100:
            raise ValueError("Evidence required")
        with self._transaction() as db:
            p = self._plan(db, workspace, plan)
            row = self._item(db, workspace, plan, item)
            if p["cancelled"] or row["state"] != "active" or row["attempt"] != attempt:
                raise ValueError("Stale or cancelled attempt")
            sources = json.loads(p["sources"])
            for entry in evidence:
                if not isinstance(entry, dict) or set(entry) != {
                    "id", "source", "claim", "value", "excerpt"
                }:
                    raise ValueError("Invalid evidence structure")
                for key, limit in (("id", 256), ("source", 256), ("claim", 256),
                                   ("value", 4096), ("excerpt", 16000)):
                    _string(entry[key], limit)
                if entry["source"] not in sources:
                    raise ValueError("Source outside authorized scope")
                db.execute(
                    "INSERT INTO research_evidence VALUES(?,?,?,?,?,?,?,?)",
                    (workspace, plan, entry["id"], item, entry["source"], entry["claim"],
                     entry["value"], entry["excerpt"]),
                )
            db.execute(
                "UPDATE research_item SET state='complete',result=? "
                "WHERE workspace=? AND plan=? AND id=?", (summary, workspace, plan, item),
            )

    def fail(self, workspace: str, plan: str, item: str, attempt: int) -> None:
        """Trusted caller reconciles failed/interrupted work; stale attempts cannot write."""
        _positive(attempt)
        with self._transaction() as db:
            self._plan(db, workspace, plan)
            row = self._item(db, workspace, plan, item)
            if row["state"] != "active" or row["attempt"] != attempt:
                raise ValueError("Stale attempt")
            db.execute(
                "UPDATE research_item SET state='failed' WHERE workspace=? AND plan=? AND id=?",
                (workspace, plan, item),
            )

    def cancel(self, workspace: str, plan: str) -> None:
        with self._transaction() as db:
            self._plan(db, workspace, plan)
            db.execute("UPDATE research_plan SET cancelled=1 WHERE workspace=? AND id=?",
                       (workspace, plan))
            db.execute(
                "UPDATE research_item SET state='cancelled' WHERE workspace=? AND plan=? "
                "AND state IN ('active','pending','failed')", (workspace, plan),
            )

    def report(self, workspace: str, plan: str) -> dict:
        """Deterministic report with provenance, conflicts and verification status.

        Matching normalized claim values from independent groups are corroboration,
        not a proof of factual truth. Raw summaries never become verified claims.
        """
        with self._transaction() as db:
            p = self._plan(db, workspace, plan)
            items = db.execute(
                "SELECT * FROM research_item WHERE workspace=? AND plan=? ORDER BY id",
                (workspace, plan),
            ).fetchall()
            rows = db.execute(
                "SELECT e.*, i.role FROM research_evidence e JOIN research_item i "
                "ON e.workspace=i.workspace AND e.plan=i.plan AND e.item=i.id "
                "WHERE e.workspace=? AND e.plan=? AND i.state='complete' ORDER BY e.id",
                (workspace, plan),
            ).fetchall()
            sources = json.loads(p["sources"])
            claims = {}
            for row in rows:
                claims.setdefault(row["claim"], []).append({
                    "id": row["id"], "item": row["item"], "role": row["role"],
                    "source": row["source"], "group": sources[row["source"]],
                    "value": row["value"], "excerpt": row["excerpt"],
                })
            sections = []
            for claim, entries in sorted(claims.items()):
                values = {e["value"] for e in entries}
                independent = any(
                    a["role"] == AgentRole.VERIFIER.value
                    and b["role"] in (AgentRole.RESEARCHER.value, AgentRole.EXTRACTOR.value)
                    and a["item"] != b["item"] and a["group"] != b["group"]
                    for a in entries for b in entries
                )
                status = ("conflict" if len(values) > 1 else
                          "corroborated" if independent else "unverified")
                sections.append({"claim": claim, "status": status, "evidence": entries})
            states = {i["id"]: i["state"] for i in items}
            tasks = [{"id": i["id"], "role": i["role"], "state": i["state"],
                      "attempt": i["attempt"], "allocation": i["allocation"],
                      "unresolved_dependencies": [d for d in json.loads(i["deps"])
                                                  if states[d] != "complete"]}
                     for i in items]
            return {"objective": p["objective"], "cancelled": bool(p["cancelled"]),
                    "budget": p["budget"], "spent": p["spent"], "tasks": tasks,
                    "claims": sections,
                    "complete": not p["cancelled"] and all(
                        i["state"] == "complete" for i in items
                    )}
