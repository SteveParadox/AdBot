# Reproduce the worker comparison

The protocols are in [PROTOCOL.md](PROTOCOL.md), [BACKLOG.md](BACKLOG.md), [REDIS.md](REDIS.md) and [PROCESS.md](PROCESS.md). Use Linux with Python 3.12, the backend environment in [baseline](../baseline/README.md), installed Playwright Chromium and an empty writable temporary directory. The benchmark launches the exact application package from the Git object store. Run only trusted application revisions. A temporary directory and stripped environment do not isolate arbitrary code.

The Git object store must include each application commit. Run from `docs/intelligence/stage4/throughput` in the study checkout. Use ordinary Python with assertions enabled. Keep one run active at a time, with the same niceness for each. Set the normal Playwright path and shared library search path for the machine. No credentials are needed. SQLite, the API clients and browser permissions are local to each case. The workers receive short-lived random fixture keys. The only real site requests are to the dynamic loopback server.

~~~sh
unset ADBOT_GROQ_API_KEY
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
out=$(mktemp -d)
main=ff02191853056399a96a5e8b033ed2bd6a4c2821
before=1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816
refill=8aec5bfab291ea9141c375401d5bd74598a5a07e
recovery=3162cc1d17b794c1d19009965f5082fb39a24f67
queue=56f5dd4d4bc31c5fa9654ae7cdb86df2511e0fa7
idle=fed13905aad86af724b766c45c503aeb55840771
joint=6a1165556c9dbbd5d5c7d657c803e6ec2157e358
nice -n 12 python -B run.py "$out/paired.jsonl"
nice -n 12 python -B run.py "$out/refill.jsonl" --revisions "$before" "$refill" --profiles burst mixed
nice -n 12 python -B run.py "$out/recovery.jsonl" --revisions "$recovery" --profiles abandoned persisted cancelled overdue
nice -n 12 python -B backlog.py "$out/backlog.jsonl" "$main" "$before" "$recovery"
nice -n 12 python -B backlog.py "$out/backlog-after.jsonl" "$queue" "$recovery"
nice -n 12 python -B restart.py "$out/restart.jsonl"
nice -n 12 python -B run.py "$out/combined.jsonl" --revisions "$joint"
nice -n 12 python -B restart.py "$out/scratch.jsonl" --scratch
nice -n 12 python -B statements.py "$out/statements.jsonl"
nice -n 12 python -B run.py "$out/burst.jsonl" --revisions "$main" "$joint" --profiles burst
~~~

The first command defaults to `main` and `before`, all four worker settings, all normal and interruption cases, and two rounds in opposing order. The worker setting `2:2` means two processes with a shared two-slot ceiling. Each scheduler retains four I/O threads. The interruption controls always start two workers. Each output path must be unused. The supervisor refuses to reuse files. If a prerequisite is missing, the launcher records unavailability and exits without fabricating an outcome.

The restart script deliberately exits a disposable worker process immediately after its selected commit and waits for the real lease deadline. It runs four trials at the frozen `before` and `recovery` revisions. No process outside the temporary fixture is signaled. On a container without an init process, launch these commands through a child subreaper to collect browser descendants. In this study an outer subreaper recorded resource totals and reaped orphaned children.

The separate `--scratch` diagnostic uses only `joint`. It runs the [intermediate-loss protocol](SCRATCH.md), which includes waiting for the file's configured 60-second lifetime. Cleanup uses the ordinary application function on the test database.

[Statement attribution](STATEMENTS.md) runs a separate request on each of the four specified revisions. It observes the real SQLAlchemy engine while a single claim is acquired and executed. It excludes scheduler maintenance and produces counts by application call site.

The [burst recheck](RECHECK.md) compares the original main and combined candidate in adjacent runs with the same 16 exports. Do not run the separate service or diagnosis suites at the same time.

For the separate Redis profile, use a local Docker engine on `/var/run/docker.sock` with access to the host temporary directory. Have `redis:7.4-alpine` installed in advance. The script resolves the installed image ID and disallows pulling. It creates a disposable, read-only container with networking disabled and a single private directory for the Unix socket. The optional backend path adds the skipped counter test and an in-memory Chromium isolation test after the timed trials. The script closes that server and checks its removal after the comparison.

~~~sh
git worktree add --detach "$out/probes" "$queue"
nice -n 12 python -B redis_queue.py "$out/redis.jsonl" "$refill" --verify-backend "$out/probes/backend"
git worktree add --detach "$out/idle-check" "$idle"
nice -n 12 python -B redis_queue.py "$out/redis-after.jsonl" "$idle" --verify-backend "$out/idle-check/backend"
~~~

## Inspect and replay the measurements

The starter block runs before the release barrier. Each fixture uses a temporary SQLite schema initialized by the selected revision, private artifacts and fresh worker processes. Setup submits browser jobs through the API and seeds offline exports from existing records. A new process imports the worker before release and starts `worker.main` after the barrier. It uses the unmodified queue management, policy, domain and slot leases, control polling, I/O pool, browser outflow and publication paths.

`meter.py` counts SQL statements by operation, process CPU and peak RSS without retaining SQL parameters or text. The test parent samples summed worker RSS every 100 ms, which omits Chromium and can double-count shared pages. The reaped child maximum is a separate high-water mark. CPU includes the workers and accounted descendants through teardown after the initial import barrier. The API fixture, grader, Redis server and host services are excluded. Redis costs are separate. `elapsed_s` includes data preparation, process startup and readback, while `costs.drain_s` begins at the release barrier and ends at the first observation that every job is terminal. The polling interval is 15 ms plus measurement and scheduling overhead. Timestamps are seconds relative to release. A negative start belongs to the abandoned delivery.

`probe.py` converts rows, downloaded files, claim links, durable events and public evidence into counts and flags before exiting. It never stores job or lease identifiers, API keys, access headers, file names or host ports. The deterministic fixture is public. This is a systems regression check, without an independent process sandbox for hostile candidate code. The grader receives projected output in a separate process. Set `directory` to the archived results or a fresh output folder.

~~~sh
directory="$out"
for profile in paired refill recovery combined burst
do
  python -B traces.py "$directory/$profile.jsonl" > "$out/$profile.summary.json"
done
python -B audit.py "$directory/paired.jsonl"
python -B audit.py "$directory/refill.jsonl"
python -B audit.py "$directory/combined.jsonl"
python -B controls.py queue "$directory/backlog.jsonl"
python -B controls.py queue "$directory/backlog-after.jsonl"
python -B controls.py redis "$directory/redis.jsonl" > "$out/redis.summary.json"
python -B controls.py redis "$directory/redis-after.jsonl" > "$out/redis-after.summary.json"
python -B - "$directory/restart.jsonl" <<'PY'
import json, sys
from restart import checks
with open(sys.argv[1]) as source:
    for sample in map(json.loads, source):
        assert checks(sample) == sample["checks"]
        print(sample["sha"], sample["profile"], sample["checks"])
PY
python -B validate.py "$directory"
~~~

`validate.py` checks exact revision order, application trees for the five SQL worker comparisons, presence of both rounds, the separate control sequences and reproduction of the archived summaries. Use `python -B validate.py` without arguments to check the committed recordings directly. This command requires the measured Git objects locally. An intact recording can document a failed check. The earlier pilot predates the final instrumentation and is excluded.

`grade.py` preserves the original decisions and metrics. `traces.py` adds a supplementary accounting of observed spare capacity on clean traces. At each event it takes the lesser of remaining slots and distinct waiting domains with satisfied dependencies and no current holder, and multiplies by the interval to the next event. This excludes time before the first delivery. These intervals include legitimate SQL, lease and scheduling overhead and cannot all be reclaimed. In one-slot trials it also measures the interval from completion to the next start. The archived outputs allow evaluating schedules and multiple owners without observing any customer's job. `audit.py` mutates representative projected records and verifies that deficient evidence loses credit.

## Recover the exact diagnosis comparison

The joint performance revision predates the later, separate lease diagnosis correction. To see the original failures, use the final tests on a fresh checkout of each runtime. The original tests and dataset for the throughput measurements remain unchanged.

~~~sh
diagnosis=dff419792a101472e1704063a869b6ec333e3da1
git worktree add --detach "$out/diagnosis-before" "$joint"
git worktree add --detach "$out/diagnosis-after" "$diagnosis"
test_file=tests/test_lease_outcomes.py
cp "$out/diagnosis-after/backend/$test_file" "$out/diagnosis-before/backend/$test_file"
(cd "$out/diagnosis-before/backend" && nice -n 12 python -B -m pytest -q --tb=no --junitxml="$out/before.xml" "$test_file")
(cd "$out/diagnosis-after/backend" && nice -n 12 python -B -m pytest -q --tb=no --junitxml="$out/after.xml" "$test_file")
~~~

The first run should report assertion failures. Run the second command independently if the shell stops at the first nonzero status. Only the job and recovery logic under test comes from each respective runtime. The comparison recorded in this study used Git archives of `backend/app`, `backend/pyproject.toml`, `backend/tests/conftest.py` and `backend/tests/test_stage4_lease_coordination.py` with the identical test file on both. All dependencies and test inputs are local.
