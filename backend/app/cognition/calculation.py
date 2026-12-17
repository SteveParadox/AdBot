"""Common bounds and the public direct-calculation result contract."""

NUMBER = r"(?:[0-9]{1,24}(?:\.[0-9]{1,18})?|\.[0-9]{1,18})"


def bounded(values):
    row = tuple(values)
    if any(max(v.numerator.bit_length(), v.denominator.bit_length()) > 512 for v in row):
        raise ValueError
    return row


def result(method, answer, *, resolved=True):
    return {"method": method, "version": 1, "answer": str(answer),
            "status": "computed" if resolved else "unresolved"}
