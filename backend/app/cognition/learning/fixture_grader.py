"""Deterministic grader of synthetic, recorded answer artifacts.

No agent execution, model access, network, filesystem access or policy evaluation.
Only the evaluation operator sees the rubric. Never send it to a candidate.
"""
import json
from hashlib import sha256

MAX_BYTES = 262144
MAX_CLAIMS = 100


def checksum(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                            separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _claims(value):
    if type(value) is not list or len(value) > MAX_CLAIMS:
        raise ValueError("Invalid claims")
    result = set()
    ids = set()
    for claim in value:
        if type(claim) is not dict or set(claim) != {"id", "answer", "source"}:
            raise ValueError("Invalid claim")
        fields = (claim["id"], claim["answer"], claim["source"])
        if any(type(x) is not str or not x.strip() or len(x) > 2048 for x in fields):
            raise ValueError("Invalid claim fields")
        if fields[0] in ids:
            raise ValueError("Duplicate claim ID")
        ids.add(fields[0])
        result.add(fields)
    return result


def grade(rubric, answer, *, rubric_digest):
    if len(json.dumps([rubric, answer], ensure_ascii=True)) > MAX_BYTES:
        raise ValueError("Artifact size limit")
    if checksum(rubric) != rubric_digest:
        raise ValueError("Rubric integrity failure")
    expected = _claims(rubric)
    actual = _claims(answer)
    if not expected:
        raise ValueError("Empty rubric")
    correct = actual & expected
    expected_answers = {(i, a) for i, a, _ in expected}
    grounded = sum((i, a) in expected_answers for i, a, _ in actual)
    return {"passed": actual == expected,
            "completeness": len(correct) / len(expected),
            "groundedness": grounded / max(len(actual), 1),
            "citation_accuracy": len(correct) / max(len(actual), 1)}


def main():
    import sys
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Input limit")
    data = json.loads(raw)
    if type(data) is not dict or set(data) != {"rubric", "answer", "rubric_digest"}:
        raise ValueError("Invalid request")
    print(json.dumps(grade(**data), allow_nan=False))


if __name__ == "__main__":
    main()
