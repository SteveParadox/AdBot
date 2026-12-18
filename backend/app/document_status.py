"""Which observed HTTP documents may supply evidence to the browser worker."""


def usable_document(status):
    # In-memory pages and older observations can have no HTTP status. A
    # recorded status, however, must describe a complete representation.
    # A 202 receipt, a range, an intermediate response or an error body
    # cannot establish the requested result, even if its DOM looks plausible.
    return status is None or type(status) is int and status in (200, 201, 203)
