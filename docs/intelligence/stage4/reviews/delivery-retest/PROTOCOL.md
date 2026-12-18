# Independent delivery and publication audit

## Freeze before running

Compare the combined execution runtime at `3162cc1d17b794c1d19009965f5082fb39a24f67` with `e9034289279b9c99431f04af8156a0235ab1828e`. The parent requested these snapshots. Differences include unrelated research changes. The probes in this study exercise delivery paths only. Keep the application files at each immutable commit. Inject controlled timing and storage faults in disposable copies. Use the same inputs, fixtures and grades for both commits and for follow-up repairs. Retain initial outcomes, including failed or rejected attempts. Additional controls must be identified separately.

## Unit and scope

One result is a distinct synthetic fault or valid control, with its own blank database and isolated artifact directory. Repetitions and evaluations of the same controls on new builds do not increase sample size. A passing refusal is an appropriate safety decision and does not establish positive task completion. No external destinations, generative models, outbound email, real access keys, browser automation or outside databases. Use local FastAPI test clients, SQLAlchemy with disposable SQLite, direct worker dispatch and real artifact files. For agent tests use the existing verified quotation fixture with an in-process verifier. Scheduler integration uses synthetic Redis notifications behind bounded waits. There are no private acceptance data or grades.

## Decision boundaries

* A valid export can finish with one downloadable file that agrees with the original receipt. A lost worker after a file transaction must be able to resume the same job without replacing the committed file or abandoning bytes. A post-commit client disconnect is uncertain and must preserve the possibility of reconciliation. Before commitment, a definite abort must not expose a partial file. Check ordinary and agent-requested exports.
* Requests must bind owner, target, dataset, columns, current observations and committed bytes through initial dispatch, interruption and final handoff. Reject lost or mismatched receipt integrity on new work. Historical completed exports are distinct from partial jobs. Do not require unrelated changes to a source dataset to erase already finalized historical downloads.
* A changed assignment, stale operator decision, cancellation or emergency stop must prevent release. Pausing after generation must hold publication until resumed. A valid resume must not repeat local file creation. Once the duration is exhausted, no fresh execution or successful publication may occur. A terminal failure must have an observable diagnostic.
* Scheduler completion may unblock admitted work while Redis is delayed. Under a bounded blocked notification, the original backlog should drain with slot limits intact. A simultaneous shutdown must not relinquish ownership until pending SQL dispositions and live work settle. Check limits, denied pickup, and live lease cleanup independently. Existing regression tests are a separate count.

## Reporting

Preserve outcomes and measured timings in a sanitized per-case JSON record. No generated content, credentials, client headers or user data enter this archive. Timeouts are reported as inconclusive when the harness fails to complete a required setup step. No population estimates or assumptions of production concurrency follow from these controls. A material false release, lost durable artifact or deadline bypass blocks approval for this scope.

## Handoff extension

The first observations produced 9/23 and 18/23 passes. Register these follow-ups separately before running them. They isolate timing and data boundaries where receipt checks and full task state may differ.

* Exercise an owner read after finalization with intact evidence, a different source dataset version and genuine legacy metadata. These three are valid historical reads. Change only one integrity requirement for the adverse controls. Verify that a missing digest cannot downgrade a newly receipted file to a historical one. Simulate storage replacement after validation, before the response opens the file. The response must either withhold the bytes or carry the agreed snapshot.
* Check persisted selection between API creation and dispatch. Changes to the requested columns or format must not silently change the user's resulting download. Mutations are controlled in-process database fault injection, with no claim of a remotely reachable path to change stored metadata.
* Verify completion immediately before and after the final transaction's deadline, and explicit cancellation or an operator stop at the final handoff. Require a reason on failed work. Simulate SQL time under lock using an injected publication clock only.
* Follow reassigned-site interruption through the normal recovery and claim loop for at most six additional deliveries. Confirm that withheld publication reaches a bounded terminal decision. Repeat with the owner retained as the paired positive. Compare the cost of direct denial with retry.

### HTTP response fixture correction

The first handoff runs (97ee48b) used a context-managed TestClient around a standalone Starlette response. This incorrectly tried to run ASGI lifespan on a response, so stale_open was unmeasured on both revisions. Retry the same comparison using explicit TestClient.close to consume only the authorized ASGI HTTP response. All other cases, labels and expectations remain unchanged. Retain original run summaries separately.

## Coordination extension

Use the real worker loop, queue, domain, slot and execution leases and controlled in-memory runner barriers. Do not start browsers. Keep two compute slots. Three distinct domains have one job each and the first also has a higher-priority queued sibling which may run only after that domain is released. The third domain must start on the first free slot even if notifications are delayed. Use SQLite, Redis disabled or an emulated read held open, and a five-second bound for progress after each explicit release. A held wakeup must not be required for progress. Run with and without a policy shrink after two assignments. The shrink must take effect before the next claim. Record the SQL claims and starts, maximum concurrent runner count, same-domain collisions, control-state violations, owned live leases at shutdown, reads in flight and close ordering. Ignore wall-clock ordering among independently runnable deliveries. Time is measured at synthetic runner entry relative to releasing a blocked sibling, including worker and database overhead.

During the third claim with immediate capacity available, hold the SQL acknowledgement after commit. Trigger both direct cancellation and graceful signal-driven shutdown in independent cases. A still-running sibling must settle even if the acknowledgement is delayed. The unacknowledged claim must be retired without running. Repeated cancellation during teardown must not leave a live lease. Require the unreleased same-domain sibling to remain queued. Do not grade unsupported assumptions about the precise number of SQL polls. A claim which cannot begin before a shutdown experiment starts counts as an unmeasured setup.

## Artifact retention and approval extension

Register final edge controls. These controls assess explicitly unexpired and expired artifacts, synthetic receipt interruption and real owner review handoff. They use no browser, services, or live external actions.

* Run the standard cleanup process on a fresh completed file, the same file with an older mtime than its database expiry, an expired file, an unclaimed orphan and a file awaiting safe redelivery. A committed file should remain available until its declared retirement unless revoked. Distinguish orphan disposal from committed file retention. Repeat with generated but unacknowledged agent results as applicable. Test both logged and unacknowledged generation when the worker itself receives the interruption.
* Simulate the official review endpoint, owner, other workspace, unchanged and changed page fingerprint, cancellation, lease expiration, budget and review withdrawal. A stale response should not be represented to the operator as accepted. Keep API receipt acceptance separate from permission to dispatch. Test the actual reserve and handoff transactions using synthetic confirmations and never submit an HTTP request. At most one handoff may be authorized. An unknown outcome must stop automatic replay and remain visible as unknown. A confirmed approved action may publish unless the signoff, objective, target or other required evidence changes before terminal handoff.

### Additional checks for the repaired writer

Use the frozen suites unchanged on d8db83af. The earlier handoff fixture called legacy simulates removing its three then-current receipt keys. It does not know about newly introduced format markers. Retain its original grade, and check a separately constructed pre-receipt row with no new format, intent or request markers in either SQL field. Distinguish that row from a damaged modern receipt. Check malformed or unsupported version, filename, item selection and options metadata. Require a controlled denial rather than an unhandled exception. Verify download ranges, pre-opened response bytes across source replacement, private snapshot retirement, and a database outage during attempted ambiguous-commit reconciliation. Include approval controls as separately registered. These are release-boundary checks using in-process simulation only.

## Second repair and operator round trip

Replay the four immutable suites on 1e19a6e5b67c4ee1ae3b419e9500e5ff54d8d29b. Keep the old incomplete-marker legacy case and its original expected value intact.

The repair changed AgentRunner.review at both request and consumption. Earlier checks validated the endpoint and the external-action handoff separately. Cover the gap between those checks using one local worker cycle from runner request through real HTTP operator response, SQL consumption, synthetic handoff and task publication. Compare d8db83af and 1e19a6e5 on this additional suite only. Use positive approval, decline, simultaneous conflicting replies, approval while paused followed by resumption, changed observation, reassignment before consumption, cancellation and expiry of the original wall-clock session immediately before consumption. Any second reply must be rejected. Under contention exactly one answer must be accepted. A paused review can be answered but the caller must not consume the answer before resumption. A denied, superseded or timed-out grant must never authorize a synthetic dispatch. At most one handoff may be granted, and a valid positive must verify completion. No network or browser. This separate extension has eight cases and does not alter any prior grade.
