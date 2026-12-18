"""Article and connector controls for worker-backed field hints."""
from dataclasses import replace

from app.cognition.memory.service import Scope
from app.config import settings
from app.db import Job, transaction
import field_transfer_probe as fields
from history import REPEATED, check_context
from probe import TEST, record, task_id
from test_stage4_field_review import lab  # noqa: F401


NAMES = ("The Map House", "Map House", "House of Maps", "Hall of Maps")


async def test_connectors(client, lab, monkeypatch):  # noqa: F811
    create, browser = lab
    site = create()
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "memory_context_tokens", 4000)
    sources = {}
    for n, name in enumerate(NAMES):
        case = replace(TEST, source=name, original=REPEATED)
        worker = await fields.attempt(client, browser, site, case, "training")
        record("history", f"name_source_{n}", {"verified": True}, verified=worker["verified"])
        sources[name] = task_id(site)
    with transaction() as session:
        scope = Scope(session.get(Job, sources[NAMES[0]]).owner, site["id"])
    for n, name in enumerate(NAMES):
        check_context(scope, sources, f"name_original_{n}", f"What is the archive number of {name}?", name)
        check_context(scope, sources, f"name_relation_{n}", f"Archive number for {name}", name)
        check_context(scope, sources, f"name_possessive_{n}", f"{name}'s archive number", name)
    check_context(scope, sources, "extra_article", "What is the archive number of The House of Maps?")
    check_context(scope, sources, "reordered", "What is the archive number of Maps of House?")
