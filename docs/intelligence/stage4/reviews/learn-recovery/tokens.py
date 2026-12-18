"""Ordinary API token limits, with no edits to adaptive model admission."""
import hashlib
from pathlib import Path

import probe
import wire

BUDGETS = (2000, 2800, 5300, 20000)


async def run(client, emit, baseline):
    emit(dict(tokens_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), token_limits=BUDGETS))
    await wire.run(client, emit, baseline, budgets=BUDGETS)


if __name__ == "__main__":
    probe.run = run
    probe.main()
