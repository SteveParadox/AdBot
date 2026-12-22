"""Optional Linux pytest plugin for separating test-process and descendant maxima."""
import json
import resource


def pytest_terminal_summary(terminalreporter):
    measurements = {}
    for label, target in (("pytest", resource.RUSAGE_SELF), ("waited_children", resource.RUSAGE_CHILDREN)):
        usage = resource.getrusage(target)
        measurements[label] = {"peak_kib": usage.ru_maxrss,
                               "user_s": round(usage.ru_utime, 3), "system_s": round(usage.ru_stime, 3)}
    terminalreporter.write_line("worker_usage " + json.dumps(measurements))
