# Independent installed candidate, worker 1

This is a private, single-attempt component evaluation. The original development protocol, references, annotations, threshold, scorer and projection are unchanged. No private item was supplied to application code during preparation. The only preparation examples come from canary.json and a fixed synthetic pair embedded in the worker. No service credentials or external model calls are needed.

## Provenance

The immutable candidate revision is 36ca649ea54fe175e8b8c36fbed31fa9fb7c8954. Its backend/app Git tree is 4935ab45dd8e8b102588680962251a2d71fe8421. The staging utility materializes exactly the committed application, checking blob identities. The three-model installation is membership-v1-f7a8bc7dd0922b01. All three ONNX graphs and three tokenizers are copied independently and checked for file type, size and SHA-256 against the application manifest before and after copying. The installed marker is empty. No Git directory or neighboring checkout is mounted.

Run the current policy membership-v11 and review policy paired-v22. The worker uses a locally installed, pinned Linux x86-64 image identified in worker.lock.json, without retrieving images or dependencies. The runtime is Python 3.12.14 with numpy 2.2.6, tokenizers 0.22.2 and onnxruntime 1.22.1. The host verifies the lock and all underlying files before and after the worker. Preserve the externally communicated SHA-256 of the lock.

## Boundary

The application sees only the contents of payload, the one adapter script and the installed model directory, each mounted read-only, in addition to the image itself and a private temporary filesystem. No evaluator, records file, grading key, host home directory, source repository, previous output or Docker socket is mounted. The image starts Python in isolated mode with its inherited environment discarded. A one-use random startup placeholder is generated inside the container and removed from the environment after settings validation. The generator, fallback and memory embedding providers must all be disabled. The local semantic setting must be installed.

The container runs as 1000:1000 with no capabilities, new privileges blocked, read-only root, no shared IPC and network disabled. Only private loopback is permitted. The guest checks these conditions, uses one logical CPU, limits each process to 2 GiB of virtual address space and 1190 CPU seconds, sets a 64-process user limit and disables core dumps. The host limits wall time to 1200 seconds. The host and guest run at niceness 12. An exclusive host lock limits this worker to one container at a time. No aggregate cgroup guarantee is claimed. Runtime and first-load overhead depend on machine load.

## Method

Only the host loads the frozen grading panel. It checks the manifest commitment and the exact digest of the answer-free projection before invoking a trial. The worker reads this array from standard input in the existing opaque order. No partial assessment, test-time optimization, rerun, prewarming on study data or additional model call outside the fixed policy is permitted in the trial. A synthetic preflight is a separate process that exits before the trial.

The adapter passes up to 64 rows to membership.evaluate per call, once each. It supplies a new LocalInference(512, 180) per batch to retain usage accounting, matching the installed default. The policy limits an item to eight pair probes including cache hits. The built-in character, token, conditional and timing limits apply unchanged. Measurement covers eight batches of sizes 64, 64, 64, 64, 64, 64, 64 and 62. Record unavailable, unknown and failed results as encountered. No assertion is made that every row needs or can use model probes.

The host retains the raw response, evidence, timings and usage in a private receipt. Only id and prediction enter grade.py. The frozen gate is semantic objective-balanced macro F1 at least 0.90 before rounding. Exact operations remain separate. Report all diagnostics, whether or not the primary succeeds. A trial directory is created once before invocation and cannot be reused. Validation or execution failure still counts.

## Reproduction after release

The retained release can omit the application and third-party weights. Recover them separately from an authorized checkout at the pinned revision and the matching local bundle. In a new private copy of the runner, place the authorized frozen evaluator files in the parent directory. Create a private receipts directory, then call stage.py with --repo and --models pointing to the checkout and installed revision directory. The lock records the required filenames and digests. A locally available copy of the exact runtime image and local Docker socket are required. Commands use only the local image with --pull=never.

Use Python with -IB. The verify command checks the existing worker commitment. The canary command takes that same digest and runs only synthetic inputs in an isolated fresh worker. The trial command takes the same digest and is reserved for a separately authorized run. Never represent a disclosed panel as new evidence to anyone who has already seen its contents or tuned to its results.
