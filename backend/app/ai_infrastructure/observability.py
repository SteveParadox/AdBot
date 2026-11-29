"""Optional OpenTelemetry API bridge; no private payload or exporter required."""
from contextlib import contextmanager


@contextmanager
def span(operation):
    try:
        from opentelemetry import trace
    except ImportError:
        yield
        return
    with trace.get_tracer('adbot.ai-infrastructure', '1').start_as_current_span(
            operation, record_exception=False, set_status_on_exception=False) as current:
        current.set_attribute('adbot.contract.version', 1)
        try:
            yield
        except BaseException:
            from opentelemetry.trace import Status, StatusCode
            current.set_status(Status(StatusCode.ERROR))
            raise


def trace_id(fallback):
    try:
        from opentelemetry import trace
        context = trace.get_current_span().get_span_context()
        return format(context.trace_id, '032x') if context.is_valid else fallback
    except ImportError:
        return fallback
