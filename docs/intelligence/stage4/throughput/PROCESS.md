# Recheck with process loss and a real expired lease

The original four recovery profiles used deliberate lease backdating to isolate control flow. This separate diagnostic asks whether the same observations hold when a worker actually exits before it can release the lease. It is a local failure-injection experiment on disposable jobs. It does not change the baseline or its grader.

Use the integration `1b994f5d1664ab0b63e13d0ddf1c0fbbe75a3816` and its combined deadline, export and scheduler correction `3162cc1d17b794c1d19009965f5082fb39a24f67`. Run two singleton controls in opposing revision order, one trial per condition and revision. Start a real scheduler and one private export job. In the isolated child only, arm a SQLAlchemy observer to exit the process directly after one chosen outer database commit. Do not alter the lease, clock, job status or stored file after submission.

1. Immediately after the claim, lose the worker. Configure the export's original duration to five seconds. Its 30-second lease must expire naturally. Expect a failed job, HTTP 409 and zero files.
2. After the artifact filename is committed, lose the worker before its terminal event. The original duration is 120 seconds. After the 30-second lease expires, expect a single successful job and 100 correct rows. Compare filename, inode, last modification timestamp and bytes to the previously committed file. No additional file may remain.

Observe the live claim and blocked download before restart. Use a fresh worker process on the same SQLite database, allowing it to poll until recovery. Require exactly one recovery after expiry, one eventual terminal event, no outstanding lease or assignment, no cross-owner access and no API exposure before the terminal decision. Keep the old and new measurements independent from the artificial interruption panel. Report any initial fixture failures separately. A passing restart on this specific queue cannot establish general process-failure behavior.
