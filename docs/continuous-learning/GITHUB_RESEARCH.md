# External design research (initial pass, 2026-11-29)

The implementation is intentionally dependency-free. This is a preliminary comparison, not a complete license or maintenance audit. No third-party code or fixtures have been imported.

| Reference | Design pattern considered | Integration decision |
| --- | --- | --- |
| [BrowserGym](https://github.com/ServiceNow/BrowserGym) | Environment/task separation | Defer executable browser environments until isolated workers and authorized synthetic fixtures exist. |
| [OpenAI Evals / Promptfoo comparison](https://github.com/openai/openai-cookbook/blob/main/examples/evaluation/moving-from-openai-evals-to-promptfoo.md) | Separate datasets, providers, prompts and graders; validate graders | Use typed recorded outcomes and deterministic checks; no external judge dependency. |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | Separate utility and security verdicts | Non-compensatory safety checks; never optimize policy rejection away. |
| [MLflow dataset management](https://mlflow.org/docs/latest/genai/datasets) and [regression testing](https://mlflow.org/docs/latest/genai/eval-monitor/regression-testing/) | Dataset identity and known-failure gates | Reuse native persistence in a subsequent integration; no tracking server. |

All four are candidates for local evaluation/reference, but executable benchmarks can require browser services, containers, models or external infrastructure. No framework selected. Verify pinned revisions, SPDX licenses, dataset licenses, transitive dependencies, maintenance history, local resource use and evaluation validity before adoption.

Remaining review backlog: WebArena, VisualWebArena, WorkArena, MiniWoB++, AgentBench, AgentBoard, OSWorld, GAIA, SWE-bench, Inspect AI, lm-evaluation-harness, HELM, DeepEval, RAGAS, DSPy, TextGrad, OpenPrompt, DVC, Langfuse, Phoenix, OpenTelemetry, Evidently, Weave, TRL, PEFT, SetFit, River, Optuna and Ray Tune. No conclusions claimed for unreviewed projects.
