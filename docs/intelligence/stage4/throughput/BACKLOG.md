# Queue contention diagnostic

The existing `test_blocked_domain_backlog_does_not_hide_eligible_work` checks that an independent job wins when 55 earlier jobs target an occupied domain. The number of SQL operations and time under the queue policy lock are unknown. This diagnostic extends that control to 0, 55, 250 and 900 blocked jobs, each below the default backlog cap. It is independent of the paired worker load trials.

Use fresh synthetic queue states on SQLite for each case. Seed a live holder with the real claim function before adding the backlog. Measure one real second claim. Count SQL statements, wall and process CPU seconds for that call only. Include the cost of checking dependencies, policy, assignments and cleanup. Never run the synthetic jobs or access any origin. Also report retained leases, queue and delivery counts, selected eligibility, and a subsequent heartbeat of the existing holder.

1. Occupied domain. All preceding jobs require the same leased site or a wildcard covering it.
2. Multi-domain. Preceding jobs need an additional free domain and the same occupied suffix. Any provisional free-domain lease must roll back.
3. Agent cap. An existing agent owns the only agent slot. The blocked jobs are agents. A crawl is still eligible.
4. Browser cap. The current job occupies the only browser slot. Nothing should be admitted.

The last queued job has a distinct eligible origin in every case. It must be selected when a browser slot remains. No partial slot or domain allocation may survive. Run main and the integrated revision with identical controls. This is a single-process diagnostic. The number of round trips and the total query time can indicate contention but do not measure PostgreSQL production latency. A change is worthwhile only if the same eligibility and leak checks pass and excess SQL decreases across large queues. Any cache of observed contention must remain local to a single claim, avoid granting permission, and defer to the original atomic lease checks for all admissions.
