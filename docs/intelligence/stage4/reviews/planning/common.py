"""Local-only module path and ephemeral in-memory settings."""

from pathlib import Path
import os
import secrets
import sys
from types import SimpleNamespace as Namespace  # noqa: F401

os.environ.clear()
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_AI_PROVIDER="disabled",
    ADBOT_DATABASE_URL="sqlite:///:memory:",
)
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "backend"))
from app.agent import planning, routing  # noqa: E402


def plan(text, criteria=(), max_steps=35):
    options = dict(
        success_criteria=list(criteria or [text]),
        allow_form_input=False,
        allow_downloads=False,
        max_steps=max_steps,
    )
    spec = planning.specification(text, options["success_criteria"], options, ["example.test"])
    return options, planning.initial_plan(spec, max_steps)


def judge(text, criteria=()):
    options, state = plan(text, criteria)
    return (state["specification"].get("quantity"), routing.select_route(text, options).name)
