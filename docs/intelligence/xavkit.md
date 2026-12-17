# XavKit chatbot acceptance

## Independent reference

On December 17, 2026 (Africa/Lagos), a separate browser session opened the [homepage](https://xavkit.com/), selected Tools and inspected the [unfiltered directory](https://xavkit.com/tools) through its visible Next control. Seven pages had 15 entries each. The eighth showed 14 and disabled Next. The site's total and the number of distinct manually recorded links both came to 119. The catalog was reviewed independently of AdBot's classifier. No model was asked to grade its own results.

The question was “list all AI chatbots”. The scope covers standalone conversational assistants and answer engines as presented by the catalog at review time. These are the expected records.

| Page | Title and directory ID | Basis |
| --- | --- | --- |
| 5 | [Kimi](https://xavkit.com/tools/kimi) | Standalone assistant for long documents |
| 5 | [Perplexity](https://xavkit.com/tools/perplexity) | Answers questions using search and citations |
| 6 | [ChatGPT](https://xavkit.com/tools/chatgpt) | General-purpose assistant |
| 6 | [Claude](https://xavkit.com/tools/claude) | Assistant for writing and analysis |
| 6 | [Gemini](https://xavkit.com/tools/gemini) | Multimodal assistant |

Streamlabs and VS Code with Copilot offer chat inside another product. Kagi and Google Search are listed as search engines. The directory describes Notion AI as a feature inside a workspace. These are exclusions even if related products now offer other capabilities. This reference measures agreement with the website's catalog, not the market.

The [reference](xavkit-reference.json) stores the digest of the sorted absolute directory links joined with a single LF and no trailing newline, encoded as UTF-8. It also records the word count and SHA-256 digest of each reviewed role statement's opening words after case folding, replacing curly apostrophes with straight ones and joining words with a single space. Source content is not redistributed. A changed link set, page total, title or role citation prevents certification. Before every new live comparison, recheck all pages including excluded listings, refresh the versioned reference and compare both trees within the same review window. A URL digest cannot detect an edited description at the same URL.

If the catalog advertises a different total or the same number of retained links produces a different digest, the grader flags `requires_reference_review` and withholds rates and false-success classification. The run still fails acceptance. Recheck the catalog independently to distinguish a stale reference from an extraction error. The receipt retains the agent's completion signal, row count and link digest. Missing rows alone with an unchanged advertised total do not trigger this exception.

## Execution and boundaries

The [site rules](https://xavkit.com/terms) require permission for scraping or republication. [Robots rules](https://xavkit.com/robots.txt) exclude the API. No bulk download, alternate egress, login or paid inference was used. The default command exercises the normal local website registration endpoint with a disposable database, disabled providers and a single authorized host. It performs DNS validation and, when possible, queues the task locally. It never starts a website worker. Preflight returns exit code 2 even when registration succeeds.

From the candidate checkout with backend dependencies installed, no deployment environment loaded and an unchanged baseline worktree next to it, run

```sh
python scripts/benchmark_xavkit.py --tree ../baseline
python scripts/benchmark_xavkit.py --tree .
(cd backend && python -m pytest -q tests/test_xavkit_benchmark.py)
```

The pinned [baseline preflight](xavkit-baseline.json) and [candidate preflight](xavkit-candidate.json) both stopped at target registration with HTTP 422 because AdBot could not resolve the public hostname. This is an environment failure. Browser execution, completion, coverage, citation precision, latency and cost remain unmeasured. Manual review establishes the reference only. The synthetic tests exercise the grader independently of live network availability.

For an explicitly permitted live run, append `--authorized-live` only after the same-day catalog review. The runner uses the normal worker with robots checks and a supervised read-only directory objective. No search, form input, downloads, persistence or model classification are authorized. Only independent success returns exit code 0. The grader checks the retained catalog, exact title and URL pairs, citation linkage, reviewed excerpts and agreement between the published records and checkpoint. Field accuracy measures title and URL correctness over returned claims. Match and supported coverage use the five reference records as denominator. Citation precision measures unique supported matches per published evidence entry. Incomplete runs retain diagnostic counts. There is no live Groq or Qwen quality measurement here.
