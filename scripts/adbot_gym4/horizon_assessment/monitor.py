"""Preserve the Gym4 watchdog while handling a procfs exit during a sample."""

from functools import partial
import sys


def retry_exit_race(sample):
    # A child can disappear after opening /proc/<pid>/status, before
    # read(2). Re-measure the entire namespace in that case. Never replace
    # a missed reading with zero or bypass any cap.
    for _ in range(2):
        try:
            return sample()
        except ProcessLookupError:
            continue
    return sample()


if __name__ == "__main__":
    sys.path.insert(0, "/submission")
    import bounded_supervisor

    bounded_supervisor.sample = partial(retry_exit_race, bounded_supervisor.sample)
    bounded_supervisor.main()
