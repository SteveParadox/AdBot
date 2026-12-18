# Baseline report

Status: NOT MEASURED. No production or benchmark execution occurred in this connector session. The original scaffold has no measured runtime baseline.

Required initial measurements: matched authorized fixtures with frozen rubric, environment, provider/model and configuration digests; task pass rate, groundedness, citation accuracy, latency and token usage; record failure causes and resource counters. Use a separate fixture-only worker and repeated seeds. Publish baseline run metadata before comparing changes. Never fabricate results from unit-test examples.

Local verification from backend: python -m pytest tests/test_cognition_learning_scaffold.py tests/test_cognition_paired_evaluation.py tests/test_adbotgym.py . Run the repository's Ruff checks as configured. These tests validate offline contracts, not end-to-end integration or security isolation.

Current limitations: no repository checkout in the connector session, no CI execution requested, no persistent registry or independent artifact verification, no held-out access enforcement, no statistical analysis, no production integration. Treat reports only as review nominations.
