# Classifying a catalog from a user objective

The [offline evidence guide](stage4/semantics/README.md) covers the current
worker, asset versions, calibration, resource limits and review evidence.
The comparisons below preserve the earlier PR experiments and their failures.

Use “List all torque wrenches” to request records that belong to that category. Use “List all entries labeled torque wrench” when the site's own label defines the answer. The second request is a literal filter, with case and spacing normalized. It needs a visible category field. A missing label stays unresolved.

## How the agent decides

1. The router retains the subject of a simple inventory request. Structural nouns such as “articles” and “tools” help select the source. They do not define the topic. Multiple goals, extra criteria, datasets and complex constraints keep their established planning or extraction routes. The deterministic English parser accepts up to eight subject words. The original objective goes to the classifier.
2. The browser observes a bounded set of records, their labels and descriptions. Counts may use the requested subject itself. Error responses cannot supply a directory. Scope, filters, pagination, resource limits and the advertised total are checked separately from membership.
3. A visible matching category or unambiguous self-identification can qualify a record locally. Contradictions and instructions embedded in observations can block acceptance. A mention in a tag or an unrelated description cannot qualify a record by itself. English inflection and denial checks are conservative heuristics.
4. The optional offline classifier evaluates eligible unresolved descriptions and labels against the complete requested role. The generative path is available only with a configured provider. It asks for a decision from each supplied ID's own text and sends the objective and observations in reverse record order with a separate review instruction. The reviewer cannot see the proposal. Both must agree on the verdict and the exact excerpt number. An unknown-only batch skips review. The same provider may serve both calls, so correlated mistakes remain possible. Agreement does not create a second source. Explicit competing identities can require independent local evidence or abstention.
5. Directory batches reserve up to two calls within the configured classification ceiling before dispatch. Existing provider, time, concurrency and token limits remain in force. Identical observed records share an assessment. A batch without enough budget for review stays unresolved. Pending records prevent an exhaustive success. An exact site-label request never falls back to guessed synonyms.
6. Structured discovery retains source fields when the output projects only a name. A model cannot disable category filtering by dropping a flag. It uses the existing separate completion verifier, which checks the selected records and cited captures. Reobserving the same identity at the same source supersedes the old verdict. A different source keeps its own record.
7. Checkpoint digests bind verdicts to their objective, observation and source. They detect stale or inconsistent internal state. They are unkeyed and provide no independent proof that a website is truthful. Legacy directory coverage is recollected when its scope is missing. A legacy structured capture without a valid observation digest cannot certify completion and can require a fresh task.

No domain, category synonym map, training step, database migration or new provider is required to add a category. Direct decisions can run with inference disabled. Semantic comparisons require a separately installed classifier or a configured provider and sufficient budget. The exact label of a site can be narrower than the user's intended meaning.

## Review corrections

Catalog type and record membership are separate checks. A product listing can contain tools, but a product is not necessarily a tool. A category such as “Pottery” on a generic product page needs additional evidence to qualify an item as a pottery tool. Literal label matching preserves punctuation, including the difference between C, C++ and C#. Structured extraction ignores incidental tags as membership evidence and keeps unfiltered requests for table rows out of classification. The updated checkpoint digests invalidate older verdicts.

## Historical evaluation before offline inference

The pinned main commit is `ea05abb13052bb1f57d6a589ee0c7863bf084838`. It already contains the merge of PR #39. The tested code is `2db66b4d415973216fa277d224ae0a57ab653ba9`, tree `a14f39f3623059541959ccdb720447724d795dbc`. The following [paired results](category-transfer.json) use the same tests on both revisions. Timings include pytest setup and teardown and are single observations.

| Check | Main | Candidate |
| --- | ---: | ---: |
| Direct category labels, identities and contradictory labels | 5/15 | 15/15 |
| Scripted semantic verdicts on functional descriptions, denials and stale excerpts | 8/15 | 15/15 |
| Loopback Chromium worker, objective switches, disagreement, disabled provider | 2/5 | 5/5 |
| Recorded assessments, same six records under different objectives | 0/3 | 3/3 |
| Structured fallback, superseded matches and changed evidence | 0/11 | 11/11 |

The first 30 checks were frozen before the implementer saw the five categories. They cover hygrometers, ceramic kilns, yarn winders, kerning tools and photogrammetry tools. The browser switches the same catalog between desalination and avalanche forecasting. A shipping contract auditor mentions desalination but does not perform it. A first-pass match disputed by review remains unresolved.

For the replay, two isolated reviewers each received only their respective serialized classification payloads for clinometers, anemometers and ceilometers. They returned IDs, verdicts and excerpt indices. The test stores their responses compactly and replays them through both versions. Main receives the first response because it had no review argument. All four correct functional matches were previously rejected for lack of literal overlap. Both reviewers abstained on the release announcement. These small, now public examples test the decision rules. They do not measure a deployed model's accuracy, latency or costs.

### Compatibility cost

The [unchanged AdBotGym comparison](category-gym.json) deliberately runs main's original fixtures on both versions. Both revisions passed all 48 deterministic Gym checks. Main passed 26/26 loopback tests and the candidate passed 22/26. The original provider-disabled request for “conversational AI platforms” relied on an internal alias for “AI chatbot”. Removing it means the four formerly complete directory runs now stop with partial results. The two interrupted runs remain partial but retain fewer matches. The browser regression gate fails. No strategy is promoted.

A shared token such as “AI” cannot resolve this failure. The same token occurs in “predictive AI platforms” and “non-conversational AI platforms”. Tests in `test_directory_strategy.py` require abstention on these controls when the record only describes a chatbot. The original four cases remain required for compatibility. Recheck them with the frozen Gym command below and a candidate SHA that includes any proposed offline fix.

The updated workflow suite keeps the original objective under a simulated classifier and separately exercises the literal site label without a provider. Both paths return all 23 expected matches from 119 records on normal, recovery, rankings and reload fixtures. The original objective without a model retains the 119 observations as unknown. In the test configuration the semantic path uses 28 simulated requests per full traversal versus zero for literal labels. Mocked requests bypass provider token accounting. They cannot demonstrate that a real deployment fits the same 2,000-token task budget.

### Regression suites

The updated backend suite passed 1,137 non-browser tests on SQLite. Four service-dependent checks skipped there and all four ran successfully in the 210-test targeted run with disposable PostgreSQL 17.12, pgvector 0.8.0 and Redis 8.0.2. These counts overlap. The three browser groups passed 29, 93 and 74 tests, covering all 196 collected browser cases. The browser suite ran before the last denial and multiline identity changes. All 51 affected browser tests passed again on the final code. Ruff and the Git whitespace check passed.

These results cover the changed backend and synthetic catalog. There was no live site run, external model call, merge or deployment for this evaluation. The XavKit benchmark's synthetic sample now builds a real observation and a reviewed verdict. Its independent reference and scoring code are unchanged.

### Reproduction

Use the backend test dependencies, Python 3.12 and Playwright Chromium. Set `PLAYWRIGHT_BROWSERS_PATH` if using a nondefault cache. From the repository root, use a fresh temporary directory for the comparison. The baseline intentionally fails some regression tests.

```bash
base=ea05abb13052bb1f57d6a589ee0c7863bf084838
candidate=2db66b4d415973216fa277d224ae0a57ab653ba9
work=$(mktemp -d)
git worktree add --detach "$work/main" "$base"
git worktree add --detach "$work/candidate" "$candidate"
mkdir "$work/probes"
cp "$work/candidate"/backend/tests/test_{classification_replay,objective_category_browser,structured_categories,unseen_category_transfer}.py "$work/probes/"
for rev in main candidate
do
  (cd "$work/$rev/backend" && PYTHONPATH=.:tests python -m pytest -p conftest -q -c pyproject.toml \
    --noconftest --import-mode=importlib "$work/probes" --tb=short --junitxml="$work/$rev.xml" \
    -k 'test_unseen_category_transfer or test_objective_category_browser or test_classification_replay or exhaustive_directory_fallback or reobserving or changed_observation')
done
python -m scripts.adbot_gym --base "$base" --candidate "$candidate" --split all --browser --out "$work/gym.json"
(cd backend && python -m pytest -q -m 'not browser' -ra --tb=short)
(cd backend && python -m pytest -q -m browser -ra --tb=short)
# Run the following service check with isolated ADBOT_TEST_DATABASE_URL and ADBOT_TEST_REDIS_URL, and ADBOT_TEST_PGVECTOR=1
(cd backend && python -m pytest -q -m 'not browser' tests/test_{classification_replay,unseen_category_transfer,directory_strategy,structured_categories,category_enumeration,structure_discovery,execution_intelligence,execution_orchestration,concurrency_audit,memory_pgvector,xavkit_benchmark}.py -ra --tb=short)
(cd backend && python -m pytest -q -s -m browser tests/test_{directory_strategy,directory_workflow,category_enumeration,structure_discovery,objective_category_browser}.py --tb=short -ra)
ruff check backend
git diff --check "$base" "$candidate"
```

The test commands use Bash brace expansion. Rescore the archived Gym output with `python -m scripts.adbot_gym_verify docs/intelligence/category-gym.json`. Exit code 1 reflects the four failed compatibility checks.
