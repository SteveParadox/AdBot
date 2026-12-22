"""Compare syntax order at selected lifecycle boundaries, independently of runtime instrumentation."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
APP = "backend/app/agent/"
REFERENCES = ("d7cb67e918f18be61bfae74b57ad8fef2dd1a3a7", "f9a02be179dcec29c1487568800b5e6cc545ec63",
              "bc7186a551c1f0ca7d9379a5453f0e2152e727cd")
CALLS = {"transaction", "guard", "owned_job", "guard_navigation", "guard_strategy", "preflight",
         "check_input_restrictions", "interaction_options", "self.checkpoint", "self.review", "self.gate.wait",
         "controller.act", "controller.observe", "self.prepare_plan", "self.ask_model", "database_call",
         "replan", "record_evidence_progress", "track_progress", "decide_strategy", "remember_strategy"}


def checksum(payload):
    return hashlib.sha256(payload).hexdigest()


def body(reference, filename):
    return subprocess.check_output(["git", "show", f"{reference}:{APP}{filename}.py"], cwd=HERE)


def measure(reference):
    source = body(reference, "runner")
    file = ast.parse(source)
    runner = next(node for node in file.body if isinstance(node, ast.ClassDef) and node.name == "AgentRunner")
    block = next(node for node in runner.body if isinstance(node, ast.AsyncFunctionDef)
                 and node.name == "execute_routed_steps")
    kept = [(node.lineno, node.col_offset, ast.unparse(node.func), ast.dump(node))
            for node in ast.walk(block) if isinstance(node, ast.Call) and ast.unparse(node.func) in CALLS]
    kept.sort()
    awaits = sorted((node.lineno, node.col_offset, ast.dump(node)) for node in ast.walk(block)
                    if isinstance(node, ast.Await))
    return {
        "files": {name: checksum(body(reference, name)) for name in (
            "runner", "controller", "search", "discovery", "progress", "planning", "policy_memory", "adaptation")},
        "method_span": block.end_lineno - block.lineno + 1,
        "awaits": len(awaits),
        "await_order": checksum(json.dumps([s for line, col, s in awaits]).encode()),
        "selected_call_counts": Counter(k for line, col, k, expr in kept),
        "selected_calls": [name for line, col, name, expr in kept],
        "selected_call_order": checksum(json.dumps([s for line, col, name, s in kept]).encode()),
    }


if __name__ == "__main__":
    print(json.dumps({ref: measure(ref) for ref in REFERENCES}, indent=2, sort_keys=True))
