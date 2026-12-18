"""Compare two observers on the same inline page with counterbalanced ordering."""

import argparse
import asyncio
from contextlib import contextmanager
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
import json
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))

import measure  # noqa: E402


BASE = "cf66d8fef0b7925988cffb56734405193e17349c"
MODULES = {"backend/app/agent/semantic_observer.py", "backend/app/agent/semantics.py"}


@contextmanager
def reference():
    """Load the two pinned modules separately. Only share unchanged dependencies."""
    if measure.git("status", "--porcelain", "--", "backend/app", "backend/testsupport/accessibility.html"):
        raise ValueError("Check out a clean application revision first")
    changed = measure.git("diff", "--name-only", BASE, "HEAD", "--", "backend/app", "backend/testsupport")
    if set(changed.splitlines()) != MODULES:
        raise ValueError("This paired study requires a checkout differing only in the two observer modules")
    with TemporaryDirectory(dir=measure.ROOT) as directory:
        for name in MODULES:
            source = subprocess.check_output(["git", "show", f"{BASE}:{name}"], cwd=measure.ROOT)
            (Path(directory) / Path(name).name).write_bytes(source)
        package = ModuleType("app.observer_reference")
        package.__path__ = [directory, str(measure.ROOT / "backend/app/agent")]
        sys.modules[package.__name__] = package
        yield import_module(".semantic_observer", package.__name__).Observer


def summarize(trials):
    before, after = ([trial[key] for trial in trials] for key in ("baseline", "candidate"))
    mismatches = [
        n for n, (a, b) in enumerate(zip(before, after), start=1)
        if a["observation_sha256"] != b["observation_sha256"]
    ]
    relative = {}
    for field in ("observe_ms", "resolve_pair_ms", "python_cpu_ms", "tree_cpu_ms", "heartbeat_gap_ms"):
        changes = [100 * (1 - b[field] / a[field]) for a, b in zip(before, after) if a[field] > 0]
        relative[field] = {
            "pairs": len(changes), "candidate_lower": sum(x > 0 for x in changes),
            "median_paired_reduction_percent": round(statistics.median(changes), 2) if changes else None,
        }
    return {
        "baseline": measure.summary(before), "candidate": measure.summary(after),
        "changed_observation_trials": mismatches, "paired": relative,
    }


async def compare(reference_observer, rounds):
    report = {
        "baseline": BASE, "candidate": measure.git("rev-parse", "HEAD"),
        "baseline_tree": measure.git("rev-parse", f"{BASE}:backend/app"),
        "candidate_tree": measure.git("rev-parse", "HEAD:backend/app"),
        "script_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "measure_sha256": sha256(Path(measure.__file__).read_bytes()).hexdigest(),
        "viewport": {"width": 1024, "height": 768}, "pairs_per_case": rounds,
        "engine": "chromium", "playwright": version("playwright"), "cases": {},
    }
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            report["browser_version"] = browser.version
            for label, html in measure.cases():
                page = await browser.new_page(viewport=report["viewport"], service_workers="block")
                await page.route("**/*", lambda r: r.abort())
                await page.set_content(html)
                observers = {"baseline": reference_observer(), "candidate": measure.Observer()}
                trials, tree = [], {}
                for n in range(rounds + 1):
                    await page.evaluate("""n => {
                        const control=document.querySelector('button');
                        control.setAttribute('aria-pressed',String(Boolean(n%2)));
                    }""", n)
                    # ABBA balances which revision sees each pressed state first.
                    order = ("baseline", "candidate") if n % 4 in (0, 1) else ("candidate", "baseline")
                    trial = {"first": order[0]}
                    for key in order:
                        trial[key] = await measure.sample(page, observers[key], tree)
                    if n:
                        trials.append(trial)
                    else:
                        tree = measure.process_tree()
                summary = summarize(trials)
                report["cases"][label] = {
                    "html_sha256": sha256(html.encode()).hexdigest(), "summary": summary, "trials": trials,
                }
                print(label, json.dumps(summary["paired"]), file=sys.stderr, flush=True)
                await page.context.close()
        finally:
            await browser.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=20)
    args = parser.parse_args()
    if not 4 <= args.rounds <= 100 or args.rounds % 4:
        parser.error("rounds must be a multiple of four between 4 and 100")
    with reference() as observer:
        results = asyncio.run(compare(observer, args.rounds))
    print(json.dumps(results, separators=(",", ":")))
    if any(case["summary"]["changed_observation_trials"] for case in results["cases"].values()):
        sys.exit(1)
