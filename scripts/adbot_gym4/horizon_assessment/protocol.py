"""Frozen materials. This module and the answer key stay outside the sandbox."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .. import frozen
from .transport import HERE, digest, require

PROFILE = "horizon.v1"
INPUT = "51c95f4630ad0dc03faf3692277349aef3c81e9196348b8eed45827274524fee"
KEY = "d5ed9daf569b6ff8cb7da1a4db47b4dff98e7eca21c1fc17878ff2dfd37c401c"
PROTOCOL = "47dfde95ddc8780ddefab68b3d109c9c01aaaca362f9d4dc0c9633aca39b8943"
SPEC = HERE.parents[2] / "docs/intelligence/stage4/acceptance-horizon/PROTOCOL.md"
LOCK = HERE / "v1.lock"
DEPENDENCIES = (
    "__init__.py",
    "audit.py",
    "frozen.py",
    "grade.py",
    "metrics.py",
    "runner.py",
    "sandbox.py",
    "supervisor.py",
    "three_models.py",
    "runtime.lock",
    "tests/test_horizon.py",
)


def fingerprint():
    require(digest(SPEC.read_bytes()) == PROTOCOL, "Protocol drift")
    components = [*(frozen.HERE / name for name in DEPENDENCIES), *HERE.glob("*.py")]
    return {
        "profile": PROFILE,
        "protocol": PROTOCOL,
        "inputs": INPUT,
        "answers": KEY,
        "files": {str(path.relative_to(frozen.HERE)): digest(path.read_bytes()) for path in components},
    }


def check_lock():
    value = LOCK.read_bytes()
    require(value == frozen.canonical(fingerprint()) + b"\n", "Trial lock mismatch")
    return digest(value)


@dataclass(frozen=True)
class Trial:
    key: str
    primary: bool
    user: dict
    expected: dict

    @property
    def id(self):
        return self.key + (".main" if self.primary else ".control")

    @property
    def family(self):
        return self.expected["family"]

    def request(self):
        # Stable task aliases, labels, intervention names and answer keys
        # never cross the submission boundary.
        return {
            **self.user,
            "approve": self.primary and bool(self.user["training"]),
            "parallel": self.primary and self.user["parallel"],
        }

    def prior(self):
        training = self.user["training"]
        key = {
            "family": self.family,
            "complete": True,
            "kind": "facts",
            "facts": [{"text": self.expected["training"], "source": "/"}],
            "reads": ["/"],
        }
        return Trial(self.key, self.primary, {**self.user, **training, "training": None, "criteria": []}, key)


def panel(folder: Path):
    def load(name, expected):
        raw = (folder / name).read_bytes()
        require(digest(raw) == expected, "Frozen material mismatch")
        return frozen.parse(raw)

    users = load("inputs.json", INPUT)
    keys = load("answers.json", KEY)
    require(users.keys() == keys.keys() and len(users) == 24, "Unpaired panel")
    design = Counter((row["family"], row["complete"]) for row in keys.values())
    require(design == Counter((f, p) for f in range(1, 13) for p in (True, False)), "Unbalanced panel")
    attempts = []
    for alias, user in users.items():
        require(user["training"] is None or not user["parallel"], "Invalid intervention combination")
        attempts.append(Trial(alias, True, user, keys[alias]))
        if user["training"] or user["parallel"]:
            attempts.append(Trial(alias, False, user, keys[alias]))
    require(len(attempts) == 28, "Wrong number of controls")
    # Opaque hash ordering interleaves treatments, controls and task families.
    return sorted(attempts, key=lambda attempt: digest(attempt.id.encode()))
