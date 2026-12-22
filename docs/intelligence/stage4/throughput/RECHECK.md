# Matched burst recheck

The separate full runs showed reduced throughput for the four-slot burst and the two-worker burst on `6a1165556c9dbbd5d5c7d657c803e6ec2157e358` relative to `ff02191853056399a96a5e8b033ed2bd6a4c2821`. The two snapshots ran at different times on a busy host. This follow-up tests whether the signal recurs when they run adjacent to one another.

Use the original [load protocol](PROTOCOL.md), its unchanged runtime archives, job inputs, limits, grading and both rounds. Include all four burst settings, with main first in the first round and the combined candidate first in the second. Run one batch at a time and omit all other throughput, service and unit tests in this workstream until the recheck finishes. Other work on the shared machine can continue.

Keep all measurements. Report aggregate throughput, latency, CPU, SQL and both individual drain durations. A slowdown in both orders is stronger evidence of a local concern than a difference that reverses direction, but two rounds cannot determine a population effect. Retain the original measurements regardless of this result. Do not select a new production concurrency limit or delete any correctness check based on this comparison.
