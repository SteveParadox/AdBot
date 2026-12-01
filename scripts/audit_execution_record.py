"""Read-only SQLite task diagnostics without printing source text or credentials."""
import argparse
import json
import sqlite3
from pathlib import Path


def audit(database, task_id):
    with sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        task = connection.execute("SELECT * FROM agent_tasks WHERE job_id=?", (task_id,)).fetchone()
        if task is None:
            raise ValueError("Task not found")
        memory = json.loads(task["memory"])
        return {"task_id": task_id, "route": memory.get("execution_route", {}).get("name"),
                "prompt_tokens": task["prompt_tokens"], "completion_tokens": task["completion_tokens"],
                "model_calls": task["model_calls"], "evidence_count": len(memory.get("evidence", [])),
                "steps": [{"number": row["number"], "raw_chars": len(row["observation"]),
                           "research_chunks": len(json.loads(row["observation"]).get("research_chunks", [])),
                           "action": json.loads(row["decision"]).get("decision"), "status": row["status"]}
                          for row in connection.execute("SELECT * FROM agent_steps WHERE job_id=? ORDER BY number", (task_id,))]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("task_id")
    args = parser.parse_args()
    print(json.dumps(audit(args.database, args.task_id), indent=2))
