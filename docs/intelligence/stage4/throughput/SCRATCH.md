# Interrupted export before the final receipt

This is a single additional diagnostic on `6a1165556c9dbbd5d5c7d657c803e6ec2157e358`. It measures the disk cost of an interruption **during** writing. The separate [process-loss controls](PROCESS.md) interrupt immediately after the job claim or after an entire artifact and receipt are committed.

Use the same private archive, original 120-second export budget, two workspaces, 30-second lease and 100 synthetic rows. Submit the JSON format so the write exceeds the normal output buffer. Use the operator's minimum 60-second export lifetime for this trial. Arm the exiting worker at the first outer commit of positive intermediate row and byte counts with no recorded artifact filename. Allow the operating system to close the interrupted writer. Do not edit any files, clocks, leases or job state.

* Record the committed progress, real file length and allocated blocks. An incomplete file may survive without an API reference. Require HTTP 409 for the requester and 404 for the other workspace before recovery.
* Start a fresh worker, let the lease expire naturally and require one recovery and one completion. Check that all 100 rows are present exactly once in a complete JSON document. The other workspace must still get 404. The final file must be distinct and intact. Check lease and assignment release.
* Observe the original scratch file and disk usage. Invoke the application's ordinary export cleanup on this isolated database immediately after recovery and once more after the scratch file's measured age exceeds 60 seconds. The first pass should retain the scratch file. The second should remove it. Require that the new, younger download remains available with unchanged bytes and ownership checks.

Report any extra internal file as such even if unservable. Describe this as a single observation. Calling cleanup directly does not verify deployment cleanup scheduling. No browser, Redis or model should be needed.
