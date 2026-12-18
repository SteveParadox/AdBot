"""Sequential browser observations. Run in a clean checkout, without a server or provider."""

import argparse
import asyncio
from collections import Counter, defaultdict
from contextlib import ExitStack
from functools import wraps
from hashlib import sha256
from importlib.metadata import version
import json
from math import ceil
import os
from pathlib import Path
import platform
import secrets
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from playwright.async_api import JSHandle, Locator, Page, Frame, async_playwright


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "backend"))
# Application imports validate settings. Use disposable offline settings in this process.
os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(), ADBOT_DATABASE_URL="sqlite:///:memory:",
    ADBOT_AI_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ", ADBOT_AI_FALLBACK_PROVIDER="disabled",
    ADBOT_ENVIRONMENT="development", ADBOT_REDIS_URL="",
)

from app.agent.semantic_observer import Observer  # noqa: E402


def cases():
    yield "accessibility", (ROOT / "backend/testsupport/accessibility.html").read_text()
    fields = [
        f'<label>Name {n}<input value="{n}"></label>'
        f'<label>Priority {n}<input type="checkbox"></label>'
        f'<select aria-label="Size {n}"><option>Small</option><option>Large</option></select>'
        f'<button type="button"><span aria-hidden="true">+</span> Open {n}</button>'
        for n in range(20)
    ]
    yield "form", '<form><input type="hidden" name="revision" value="A">' + "".join(fields) + "</form>"
    rows = [f"<li><span>Record {n}</span><button>Review</button></li>" for n in range(120)]
    yield "records", "<ol>" + "".join(rows) + "</ol>"
    yield "composed", "".join(
        f'<button>Light {n}</button><div></div>' for n in range(16)
    ) + """<iframe title="Results" srcdoc='""" + "".join(
        f"<button>Embedded {n}</button>" for n in range(16)
    ) + """'></iframe>
        <script>
        document.querySelectorAll('div').forEach((host,i)=>{
          host.attachShadow({mode:'open'}).innerHTML='<button>Shadow '+i+'</button>';
        });
        </script>"""


def counter(stack, calls):
    """Count actual public Playwright API awaits, excluding page setup and instrumentation."""
    def install(kind, method):
        original = getattr(kind, method)

        @wraps(original)
        async def measured(*args, **kwargs):
            calls[f"{kind.__name__}.{method}"] += 1
            return await original(*args, **kwargs)
        stack.enter_context(patch.object(kind, method, measured))

    for kind in (Page, Frame, JSHandle):
        for method in ("evaluate", "evaluate_handle"):
            install(kind, method)
    for method in ("evaluate_all", "element_handle", "aria_snapshot", "count"):
        install(Locator, method)
    install(Frame, "frame_element")
    install(JSHandle, "dispose")


def process_tree():
    """Freeze a Linux process tree after warmup. PID and start tick identify each process."""
    children, starts = defaultdict(list), {}
    # Linux builds without CONFIG_CHECKPOINT_RESTORE omit task/<tid>/children.
    # Use only numeric process statistics, never arguments or environment.
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            stat = path.read_text(errors="replace").rsplit(")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        pid = int(path.parent.name)
        children[int(stat[1])].append(pid)
        starts[pid] = int(stat[19])
    pids, seen = [os.getpid()], set()
    while pids:
        pid = pids.pop()
        if pid in seen:
            continue
        seen.add(pid)
        pids.extend(children[pid])
    if len(seen) < 3:
        raise RuntimeError("Expected this process and at least two Playwright descendants")
    return {pid: starts[pid] for pid in seen}


def usage(tree):
    sample = {}
    for pid, start in tree.items():
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(errors="replace").rsplit(")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        if int(stat[19]) == start:
            sample[pid] = sum(map(int, stat[11:13])), int(stat[21])
    return sample


START = """() => {
  let previous=performance.now(), longest=0;
  const tick=()=>{
    const now=performance.now();
    longest=Math.max(longest,now-previous);
    previous=now;
  };
  const timer=setInterval(tick,16);
  window.finishMeasure=()=>{clearInterval(timer);tick();return longest};
}"""


async def sample(page, observer, tree):
    before = usage(tree)
    await page.evaluate(START)
    calls = Counter()
    with ExitStack() as stack:
        counter(stack, calls)
        cpu, t0 = time.process_time(), time.perf_counter()
        obs = await observer.observe(page, "t1")
        t1 = time.perf_counter()
        observed = dict(calls)
        calls.clear()
        target = next(e for e in obs["elements"] if e["role"] == "button" and e["actionable"])
        decision = SimpleNamespace(decision="CLICK", target=SimpleNamespace(element_id=target["element_id"]))
        first = await observer.resolve(decision, page, "t1")
        second = await observer.resolve(decision, page, "t1")
        elapsed, used = time.perf_counter() - t1, time.process_time() - cpu
        if first[2] is not second[2]:
            raise ValueError("Binding changed across equal reads")
    gap = await page.evaluate("window.finishMeasure()")
    after = usage(tree)
    common = before.keys() & after.keys()
    ticks = sum(after[pid][0] - before[pid][0] for pid in common)
    rss = max(sum(row[pid][1] for pid in common) for row in (before, after))
    metrics = obs["observation_metrics"]
    for key in ("duration_ms", "characters"):
        metrics.pop(key)
    return {
        "observe_ms": round((t1 - t0) * 1000, 2), "resolve_pair_ms": round(elapsed * 1000, 2),
        "python_cpu_ms": round(used * 1000, 2), "tree_cpu_ms": round(ticks * 1000 / os.sysconf("SC_CLK_TCK"), 2),
        "tree_rss_mib": round(rss * os.sysconf("SC_PAGE_SIZE") / 2**20, 2),
        "tree_size": len(common), "heartbeat_gap_ms": round(gap, 2),
        "observe_calls": sum(observed.values()), "resolve_pair_calls": sum(calls.values()),
        "observe_by_method": observed, "resolve_by_method": dict(calls),
        "attempts": metrics["read_attempts"], "candidates": metrics["candidates"],
        "included": metrics["included"], "native": metrics["native_semantics"],
        "observation_sha256": sha256(json.dumps(obs, sort_keys=True).encode()).hexdigest(),
    }


def summary(rows):
    groups = {}
    for key in ("observe_ms", "resolve_pair_ms", "python_cpu_ms", "tree_cpu_ms",
                "tree_rss_mib", "heartbeat_gap_ms", "observe_calls", "resolve_pair_calls"):
        values = sorted(row[key] for row in rows)
        groups[key] = {"median": round(statistics.median(values), 2), "p95": values[ceil(.95 * len(values)) - 1]}
    return groups


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


async def run(engine, repeats):
    if git("status", "--porcelain", "--", "backend/app", "backend/testsupport/accessibility.html"):
        raise ValueError("Check out the application revision to be measured first")
    report = {
        "revision": git("rev-parse", "HEAD"), "agent_tree": git("rev-parse", "HEAD:backend/app/agent"),
        "script_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "playwright": version("playwright"), "python": platform.python_version(),
        "platform": platform.system(), "arch": platform.machine(), "engine": engine, "repeats": repeats,
        "viewport": {"width": 1024, "height": 768}, "cases": {},
    }
    async with async_playwright() as pw:
        browser = await getattr(pw, engine).launch()
        try:
            report["browser_version"] = browser.version
            for label, html in cases():
                page = await browser.new_page(viewport=report["viewport"], service_workers="block")
                await page.route("**/*", lambda r: r.abort())
                await page.set_content(html)
                observer = Observer()
                rows, tree = [], {}
                for n in range(repeats + 1):
                    # Keep node identity constant but change state before every read.
                    await page.evaluate("""n => {
                        const control=document.querySelector('button');
                        control.setAttribute('aria-pressed',String(Boolean(n%2)));
                    }""", n)
                    row = await sample(page, observer, tree)
                    if n:
                        rows.append(row)
                    else:
                        tree = process_tree()
                report["cases"][label] = {
                    "html_sha256": sha256(html.encode()).hexdigest(), "summary": summary(rows), "samples": rows,
                }
                print(label, json.dumps(summary(rows)), file=sys.stderr, flush=True)
                await page.context.close()
        finally:
            await browser.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error("repeats must be between 1 and 100")
    print(json.dumps(asyncio.run(run(args.engine, args.repeats)), separators=(",", ":")))
