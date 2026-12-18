"""Keep short, literal fields bound to an observed entity throughout recall.

An objective can restrict which observation is relevant. It cannot supply a
missing subject, or turn a document title into evidence for an arbitrary claim.
"""
import re

from ...extraction.privacy import private_text
from ...public_urls import credential_name

UNDATED = "Undated finding, recheck before use: "
_FIELD = re.compile(r"^([^:\r\n]{1,80}):\s+(\S[^\r\n]*)$")
_LEAD = re.compile(
    r"^(?:please )?(?:(?:what(?: is| are|'s)|which|show(?: me)?|tell me|find|look up|get) )?(?:the )?"
)


def _words(text):
    return " ".join(text.casefold().split()) if isinstance(text, str) else ""


def _requested(query, subject, label):
    """One explicit relationship. Preserve modifiers, name order and suffixes."""
    request = _words(query).replace("’", "'").rstrip(" ?!.")
    core = _LEAD.sub("", request, count=1)
    subject = subject.replace("’", "'")
    label = label.replace("’", "'")
    return core in {
        f"{label} of {subject}", f"{label} for {subject}",
        f"{subject} {label}", f"{subject}'s {label}", f"{subject}: {label}",
    }


def _subject(source):
    if (source.get("extraction_method") != "rendered_dom"
            or source.get("verification_status") != "verified"
            or type(source.get("step_id")) is not int or source["step_id"] < 1):
        return ""
    heading = _words(source.get("heading"))
    # The observer supplies record_subject only for the first description
    # in its enclosing card. For an ordinary page require both a matching
    # heading and title. A retained heading from a past card is insufficient.
    owner = source.get("record_subject", source.get("source_title"))
    if not heading or len(heading) > 160 or heading != _words(owner):
        return ""
    return heading


def attribute(content, sources, objective, *, confirmed):
    """Return graph fields, an empty mapping for prose, or abstain on ambiguity."""
    field = _FIELD.fullmatch(content)
    if not field and not any(s.get("row") or _FIELD.fullmatch(s.get("quote") or "") for s in sources):
        return {}
    if (not confirmed or not field or not sources
            or any(s.get("quote") != content for s in sources)):
        return None
    subjects = {_subject(s) for s in sources}
    if len(subjects) != 1:
        return None
    subject, label, value = subjects.pop(), _words(field[1]), field[2]
    if (not subject or not label or len(label) > 80 or len(value) > 400 or private_text(subject)
            or private_text(content) or credential_name(label.replace(" ", "_"))
            or not _requested(objective, subject, label)):
        return None
    return {"subject": subject, "predicate": label, "object": value}


def relevant(row, query):
    """Exclude detached or mismatched literals, including pre-upgrade backups."""
    if row["kind"] != "research" or row["category"] != "semantic":
        return True
    field = _FIELD.fullmatch(row["content"].removeprefix(UNDATED))
    if not field:
        return True
    subject = row.get("subject")
    label = _words(field[1])
    return bool(isinstance(subject, str) and subject and label and row.get("predicate") == label
                and row.get("object") == field[2] and _requested(query, subject, label))
