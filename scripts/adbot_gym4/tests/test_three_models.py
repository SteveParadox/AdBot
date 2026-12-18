"""Transport, provenance and fault checks without installing assets or executing an application."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from scripts.adbot_gym4 import frozen, grade, runner, sandbox, three_models as adapter


def test_private_transport_only_changes_the_approved_file_projection(tmp_path):
    old, git = sandbox.MODEL.copy(), sandbox.git
    transport = adapter.transport()
    assert sandbox.MODEL == old and len(old) == 4 and sandbox.git is git
    assert transport.MODEL == adapter.HASHES and len(transport.MODEL) == 6
    assert transport.ASSET == adapter.BUNDLE and sandbox.ASSET != adapter.BUNDLE
    assert transport.IMAGE == sandbox.IMAGE and transport.LIMITS == sandbox.LIMITS
    assert adapter.diagnostic_worker() != adapter.WORKER
    args = transport.command(tmp_path, "check", True)
    mounts = [x for x in args if x.startswith("type=bind,")]
    assert set(mounts) == {
        f"type=bind,source={tmp_path}/libs,target=/libs,readonly",
        f"type=bind,source={tmp_path}/submission,target=/submission,readonly",
        f"type=bind,source={tmp_path}/asset,target=/usr/share/adbot/{adapter.BUNDLE},readonly",
    }
    assert "--network=none" in args and "--user=65534:65534" in args and "--read-only" in args
    assert sandbox.ASSET not in str(args)


def test_public_probe_does_not_load_keys_or_other_tasks(monkeypatch):
    def reject(*args):
        pytest.fail("Answer files cannot be read by the installation probe")

    monkeypatch.setattr(frozen, "load", reject)
    old = frozen._committed

    def public(path, expected):
        assert path.name in {"manifest.json", "development.inputs.jsonl"}
        return old(path, expected)

    monkeypatch.setattr(frozen, "_committed", public)
    row = adapter.public_input()
    assert row["operation"] == "semantic" and "description" in row
    assert not {"id", "answer", "domain", "facet"}.intersection(row)


@pytest.fixture
def inventory(tmp_path, monkeypatch):
    # Scale the local shape fixture down. No model file is read or staged for execution.
    sizes = {p: 0 if p == "installed" else 3 for p in adapter.SIZES}
    monkeypatch.setattr(adapter, "SIZES", sizes)
    root = tmp_path / "share/adbot" / adapter.BUNDLE
    for name, size in sizes.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
    adapter.inventory(root)
    return root


@pytest.mark.parametrize(
    "fault", ["extra", "hidden", "missing", "marker", "truncated", "symlink", "subdir", "hardlink"]
)
def test_inventory_has_no_unapproved_material(inventory, fault, tmp_path):
    target = inventory / adapter.RERANKER / "tokenizer.json"
    if fault == "extra":
        (target.parent / "config.json").write_bytes(b"{}")
    elif fault == "hidden":
        (inventory / ".hidden").mkdir()
    elif fault == "missing":
        target.unlink()
    elif fault == "marker":
        (inventory / "installed").write_bytes(b"not empty")
    elif fault == "truncated":
        target.write_bytes(b"x")
    elif fault == "symlink":
        target.replace(tmp_path / "file")
        target.symlink_to(tmp_path / "file")
    elif fault == "subdir":
        target.parent.rename(tmp_path / "directory")
        target.parent.symlink_to(tmp_path / "directory", target_is_directory=True)
    else:
        (tmp_path / "link").hardlink_to(target)
    with pytest.raises((OSError, ValueError)):
        adapter.inventory(inventory)


def test_equal_lengths_do_not_substitute_for_hash_verification(inventory, tmp_path, monkeypatch):
    transport = adapter.transport()
    for name in ("runtime.lock", "semantic.lock"):
        (tmp_path / name).touch()
    (tmp_path / "lib/python3.12/site-packages").mkdir(parents=True)
    monkeypatch.setattr(transport, "HERE", tmp_path)
    with pytest.raises(ValueError, match="Offline model verification failed"):
        transport.runtime(tmp_path / "stage/libs", tmp_path)


def listing():
    files = [f"100644 blob {blob} {size}\t{name}" for name, (blob, size, _) in adapter.NOTICES.items()]
    files.extend(f"100644 blob {'3' * 40} 20\tbackend/app/agent/{name}.py" for name in ("membership", "offline_nli"))
    return ("\0".join(files) + "\0").encode()


@pytest.mark.parametrize("mutation", ["blob", "mode", "size", "duplicate", "missing"])
def test_notices_are_exact_blob_exceptions(monkeypatch, mutation):
    raw = listing()
    first = raw.split(b"\0", 1)[0] + b"\0"
    if mutation == "blob":
        raw = raw.replace(first.split()[2], b"1" * 40)
    elif mutation == "mode":
        raw = raw.replace(b"100644", b"120000", 1)
    elif mutation == "size":
        raw = raw.replace(first.split()[3], b"123", 1)
    elif mutation == "duplicate":
        raw += first
    else:
        raw = raw[len(first) :]
    monkeypatch.setattr(sandbox, "git", lambda *args, **kwargs: raw)
    with pytest.raises(ValueError):
        adapter.application_git("ls-tree", "-lr", "-z", "a" * 40, "--", "backend/app")


def test_no_general_markdown_exception(tmp_path, monkeypatch):
    raw = listing() + f"100644 blob {'9' * 40} 22\tbackend/app/agent/lexicon/other.md\0".encode()
    monkeypatch.setattr(sandbox, "git", lambda *args, **kwargs: b"commit\n" if args[0] == "cat-file" else raw)
    with pytest.raises(ValueError, match="Unsupported candidate file type"):
        adapter.transport().checkout(tmp_path, "a" * 40)


@pytest.fixture
def diagnostic(monkeypatch):
    tree = "c" * 40

    def git(*args, **kwargs):
        if args[0] == "ls-tree":
            return listing()
        assert args[0] == "rev-parse"
        return tree.encode()

    monkeypatch.setattr(sandbox, "git", git)
    item = adapter.public_input()
    data = adapter.identity() | {
        "kind": "unscored_installation",
        "installation": "installed",
        "input_sha256": frozen.digest(frozen.canonical(item)),
        "build": {
            "revision": "f" * 40,
            "app_tree": tree,
            "image": sandbox.IMAGE,
            "limits": sandbox.LIMITS.copy(),
            "asset": adapter.HASHES.copy(),
            "libraries": adapter.LIBRARIES,
            "worker": adapter.diagnostic_worker(),
        },
        "container_seconds": 6,
        "reply": {
            "supervisor": {
                "cpu_affinity": 2,
                "wall_seconds": 5.0,
                "peak_sampled_threads": 2,
                "peak_sampled_rss_kib": 10000,
            },
            "worker": {
                "models": list(adapter.REVISIONS),
                "access": {
                    "directory": True,
                    "marker": True,
                    "onnxruntime_visible": True,
                    "tokenizers_visible": True,
                    "attempted": 3,
                    "refused": 0,
                    "completed": 3,
                },
                "bundle": adapter.BUNDLE,
                "scores": [0.9, [0.05, 0.90, 0.05], -2.2],
                "direct_usage": {
                    "asset": adapter.BUNDLE,
                    "pairs": 3,
                    "cache_hits": 0,
                    "tokens": 56,
                    "unavailable": 0,
                    "elapsed_ms": 20,
                    "cpu_ms": 18,
                },
                "decision": {"evidence": item["description"], "prediction": "match", "method": "entailment"},
            },
        },
    }
    adapter.check_probe(data)
    return data


@pytest.mark.parametrize(
    "field,value",
    [
        ("adapter", "c" * 64),
        ("grader", "c" * 64),
        ("input_sha256", "a" * 64),
        ("build.worker", adapter.WORKER),
        ("build.asset", sandbox.MODEL),
        ("build.limits.memory_mib", 9999),
        ("build.libraries", "a" * 64),
        ("build.revision", "HEAD"),
        ("build.app_tree", "4" * 40),
        ("reply.supervisor.cpu_affinity", 3),
        ("reply.worker.scores", [0.9, [0.1, 0.6, 0.1], 2.3]),
        ("reply.worker.scores", [True, [0.3, 0.5, 0.2], 0.4]),
        ("reply.worker.models", list(adapter.REVISIONS[:2])),
        ("reply.worker.direct_usage.pairs", 2),
        ("reply.worker.direct_usage.cache_hits", 1),
        ("reply.worker.direct_usage.unavailable", 1),
        ("reply.worker.decision.method", "unavailable"),
        ("reply.worker.decision.evidence", "unobserved"),
    ],
)
def test_partial_or_wrong_model_probe_is_rejected(diagnostic, field, value):
    path = field.split(".")
    obj = diagnostic
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        adapter.check_probe(diagnostic)


def test_probe_cannot_certify_a_different_application(diagnostic):
    build = deepcopy(diagnostic["build"]) | {"worker": adapter.WORKER}
    adapter.matching_probe(diagnostic, build)
    with pytest.raises(ValueError):
        adapter.matching_probe(diagnostic, build | {"revision": "5" * 40})


def test_scoring_is_identical_to_the_published_development_trial(diagnostic, monkeypatch, tmp_path):
    # Exercise the new host shell using a published response as a test fixture. No candidate runs.
    directory = Path(__file__).resolve().parents[3] / "docs/intelligence/stage4/evaluation-results"
    historic = frozen.parse((directory / "main-development.json").read_bytes())
    example = historic["trials"][0]
    rows = [{k: v for k, v in row.items() if k not in {"passed", "mode", "id"}} for row in example["rows"]]
    response = {"supervisor": example["supervisor"], "worker": {"environment": example["environment"], "rows": rows}}
    preflight = tmp_path / "probe.json"
    runner.save(preflight, diagnostic)
    assert adapter.replay(preflight)[0] == diagnostic
    build = diagnostic["build"] | {"worker": adapter.WORKER}

    class TestTransport:
        @staticmethod
        def isolated(root, submitted, *, semantic):
            assert semantic is True
            assert len(submitted) == len(rows)
            assert all(set(entry) == {"task", "input", "mode"} for entry in submitted)
            return response, example["container_seconds"]

    monkeypatch.setattr(adapter, "stage", lambda *args: (TestTransport(), build))
    report = adapter.run(build["revision"], "development", tmp_path, preflight, None, 1)
    trial = report["trials"][0]
    assert grade.exact({k: v for k, v in trial.items() if k != "postflight"}, example)
    assert trial["postflight"]["semantic_measurement_usable"]
    receipt = tmp_path / "receipt.json"
    runner.save(receipt, report)
    assert grade.exact(adapter.replay(receipt)[0], report)
    with pytest.raises(ValueError):
        adapter.compare(receipt, receipt)

    other = tmp_path / "second.json"
    runner.save(other, {**report, "finished": "different trial"})
    paired = adapter.compare(receipt, other)
    assert paired["unique_tasks"] == len(frozen.load("development"))
    assert paired["trials"][0]["all"]["gained"] == []
    for i, field in enumerate(("id", "mode", "passed")):
        damaged = deepcopy(report)
        damaged["trials"][0]["rows"][0][field] = "changed"
        forged = tmp_path / f"forged{i}"
        runner.save(forged, damaged)
        with pytest.raises(ValueError):
            adapter.replay(forged)
    report["trials"][0]["postflight"]["semantic_measurement_usable"] = False
    forged = tmp_path / "false-audit"
    runner.save(forged, report)
    with pytest.raises(ValueError):
        adapter.replay(forged)


def test_adapter_falls_back_to_unmodified_historical_replay(tmp_path, monkeypatch):
    source = tmp_path / "legacy"
    runner.save(source, {"manifest": frozen.MANIFEST})
    sentinel = object()
    monkeypatch.setattr(runner, "replay", lambda path, sealed: sentinel if path == source and sealed is None else None)
    assert adapter.replay(source) is sentinel


@pytest.fixture
def no_assets(diagnostic):
    data = deepcopy(diagnostic)
    data["build"].update(asset=None, libraries=adapter.BASE_LIBRARIES)
    data["installation"] = "no_assets"
    worker = data["reply"]["worker"]
    worker.update(
        scores=[None, None, None], decision={"evidence": "", "prediction": "unknown", "method": "insufficient"}
    )
    worker["access"].update(
        directory=False, marker=False, onnxruntime_visible=False, tokenizers_visible=False, completed=0, refused=3
    )
    worker["direct_usage"].update(pairs=0, tokens=0, cpu_ms=0, elapsed_ms=0)
    adapter.check_probe(data)
    return data


def test_control_is_physical_absence_with_separately_counted_attempts(no_assets, diagnostic, tmp_path):
    args = adapter.transport().command(tmp_path, "dry", False)
    assert adapter.BUNDLE not in str(args) and sum(x.startswith("type=bind") for x in args) == 2
    access = no_assets["reply"]["worker"]["access"]
    assert access["refused"] == access["attempted"] == 3
    assert access["completed"] == 0 and no_assets["build"]["asset"] is None
    with pytest.raises(ValueError):
        adapter.matching_probe(no_assets, diagnostic["build"] | {"worker": adapter.WORKER})
    with pytest.raises(ValueError):
        adapter.matching_probe(diagnostic, no_assets["build"] | {"worker": adapter.WORKER})
    cached = tmp_path / "cached"
    runner.save(cached, diagnostic)
    with pytest.raises(ValueError):
        adapter.run(diagnostic["build"]["revision"], "development", None, cached, None, 1)


@pytest.mark.parametrize(
    "keys,change",
    [
        ("installation", "installed"),
        ("build.libraries", adapter.LIBRARIES),
        ("reply.worker.scores", [None, None, 0.8]),
        ("reply.worker.access.directory", True),
        ("reply.worker.access.marker", True),
        ("reply.worker.access.tokenizers_visible", True),
        ("reply.worker.access.onnxruntime_visible", True),
        ("reply.worker.access.refused", 0),
        ("reply.worker.access.completed", 1),
        ("reply.worker.access.attempted", 1),
        ("reply.worker.direct_usage.tokens", 1),
        ("reply.worker.direct_usage.pairs", 1),
        ("reply.worker.direct_usage.cache_hits", 1),
    ],
)
def test_control_rejects_partial_installation_or_unobserved_attempt(no_assets, keys, change):
    path = keys.split(".")
    data = no_assets
    for key in path[:-1]:
        data = data[key]
    data[path[-1]] = change
    with pytest.raises(ValueError):
        adapter.check_probe(no_assets)


@pytest.mark.parametrize("mode_args", [[], ["--assets", "/tmp/optional-prefix", "--no-assets"]])
def test_mode_selection_is_explicit(monkeypatch, mode_args):
    import sys

    monkeypatch.setattr(sys, "argv", ["check", "probe", "--revision", "1" * 40, "--out", "unused", *mode_args])
    with pytest.raises(SystemExit) as caught:
        adapter.main()
    assert caught.value.code == 2


def test_archived_installation_checks_are_not_scored_trials():
    """Check committed public metadata in shallow clones. CLI replay additionally requires the Git tree."""
    root = Path(__file__).resolve().parents[3] / "docs/intelligence/stage4/evaluation-results"
    for label, enabled in (("absent", False), ("installed", True)):
        raw = (root / f"models-fba31ab-{label}.json").read_bytes()
        data = frozen.parse(raw)
        assert frozen.canonical(data) + b"\n" == raw
        assert all(data[k] == v for k, v in adapter.identity().items())
        assert data["kind"] == "unscored_installation" and "trials" not in data
        assert data["installation"] == adapter.mode(enabled)
        assert data["input_sha256"] == frozen.digest(frozen.canonical(adapter.public_input()))
        build = data["build"]
        assert build["revision"] == "fba31abb2923ed4814579798e5d83ead1840af30"
        assert build["app_tree"] == "a90bb46655d94c18c99480e1d2705e8f6706905b"
        assert build["worker"] == adapter.diagnostic_worker()
        assert build["image"] == sandbox.IMAGE and grade.exact(build["limits"], sandbox.LIMITS)
        assert build["asset"] == (adapter.HASHES if enabled else None)
        assert build["libraries"] == (adapter.LIBRARIES if enabled else adapter.BASE_LIBRARIES)
        observed = data["reply"]["worker"]
        assert observed["models"] == list(adapter.REVISIONS)
        assert observed["access"]["attempted"] == 3
        assert observed["access"]["completed"] == observed["direct_usage"]["pairs"] == (3 if enabled else 0)
        assert observed["access"]["refused"] == (0 if enabled else 3)
        assert (observed["direct_usage"]["tokens"] > 0) is enabled
        assert all(
            observed["access"][k] is enabled
            for k in ("directory", "marker", "onnxruntime_visible", "tokenizers_visible")
        )
        assert all((score is not None) is enabled for score in observed["scores"])
        assert "grade" not in observed and "passed" not in observed
