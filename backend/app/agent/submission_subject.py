"""Narrow named-subject restrictions across intent, rendered form, transport and receipt.

Only a nearby explicit name can add a subject restriction. It grants no
authority. Neither the field key nor the transient form data is persisted.
"""
import re
from urllib.parse import parse_qsl

from ..security import PolicyError


_NAME = r"[^\W\d_]+(?:[-'’][^\W\d_]+)*"
_VALUE = rf"{_NAME}(?:\s+{_NAME}){{0,4}}?"
_FIELD = re.compile(
    rf"\b(?:enter|using|type|put|fill in)\s+[“\"']?({_VALUE})[”\"']?\s+(?:in|into|as|for)\s+"
    r"(?:(?:the|my|their|your)\s+)?(?:full |customer |applicant |contact )?name(?:\s+field)?\b", re.I,
)
_NAMED = re.compile(
    rf"\b(?:registration|enrollment|reservation|booking)\s+(?:for|under the name)\s+[“\"']?({_VALUE})[”\"']?"
    r"(?=$|[.!?,;]|\s+(?:and|then|with|using|before|after|at|on|to|from|by)\b)", re.I,
)
_LABEL = re.compile(r"(?:(?:full|customer|applicant|contact|your|attendee|registrant) )?name[\s*:]*", re.I)
# Browser-local sentinel, never decoded from a model, form value or checkpoint.
_PREFILLED = object()
_FORM_STATE = frozenset({"nonce", "csrf", "csrf_token", "_csrf", "csrfmiddlewaretoken"})


def canonical(text):
    return " ".join(text.casefold().replace("’", "'").split())


def named_subject(objective):
    names = {canonical(match[1]) for pattern in (_FIELD, _NAMED) for match in pattern.finditer(objective)}
    if len(names) > 1:
        raise PolicyError("The named subject of this submission is ambiguous")
    return next(iter(names), None)


async def observe_subject(binding, objective):
    subject = named_subject(objective)
    if not subject:
        return None
    # The user can name a person without directing us to type. A prefilled
    # form can then be checked at the transport boundary. Inspect structure
    # only for this case. Never read hidden values as evidence or authority.
    observed = await binding.evaluate(r"""(el, {expected,allowFixed,metadata}) => {
        const f=el.form;
        if (!f || !f.isConnected || f.elements.length>256) return null;
        const members=[...f.elements].filter(field=>field!==el && !field.matches(':disabled'));
        if (allowFixed && !el.name && f.method.toLowerCase()==='post' &&
            members.every(field=>field.tagName==='INPUT' && field.type==='hidden' &&
              (field.name==='name' || metadata.includes(field.name))) &&
            members.filter(field=>field.name==='name').length===1) return {fixed:true};
        const norm=v=>String(v||'').trim().toLowerCase().replace(/’/g,"'").replace(/\s+/g,' ');
        const fields=members.filter(field =>
            field.tagName==='INPUT' && field.type==='text' && !field.matches(':disabled') &&
            field.name && field.name.length<=128 &&
            field.getClientRects().length && field.checkVisibility({checkOpacity:true, checkVisibilityCSS:true}) &&
            norm(field.value)===expected);
        return fields.length===1 ? {key:fields[0].name} : null;
    }""", {"expected": subject, "allowFixed": not _FIELD.search(objective), "metadata": sorted(_FORM_STATE)})
    if not observed:
        raise PolicyError("The requested name must be visible in one current form field")
    return _PREFILLED if observed.get("fixed") is True else observed["key"]


def verify_subject(objective, elements, form, field_key, content_type, body):
    subject = named_subject(objective)
    if not subject:
        return
    # Require a labeled observation as well as live field identity. A
    # comment, token or unrelated field containing the right text fails.
    fields = [item for item in elements
              if item.get("role") == "textbox" and item.get("form") == form
              and not item.get("sensitive") and not item.get("disabled") and item.get("visible")
              and _LABEL.fullmatch(item.get("name") or "")]
    if (not form or not field_key
            or content_type.partition(";")[0].strip().casefold() != "application/x-www-form-urlencoded"):
        raise PolicyError("The named submission requires a uniquely observed name field")
    pairs = parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=256, errors="strict")
    if field_key is _PREFILLED:
        # No hidden field can stand in for a requested interaction. Only
        # allow the user-specified subject and transport metadata. A second
        # value, unrelated recipient or submit-time edit invalidates it.
        if (_FIELD.search(objective) or fields or form.get("method") != "POST"
                or any(key != "name" and key not in _FORM_STATE for key, _ in pairs)):
            raise PolicyError("The requested submission cannot be bound to one subject")
        field_key = "name"
    elif len(fields) != 1 or canonical(fields[0].get("value") or "") != subject:
        raise PolicyError("The named submission requires a uniquely observed name field")
    if [canonical(value) for key, value in pairs if key == field_key] != [subject]:
        raise PolicyError("Submitted name differs from the requested subject")


def attributed(line, subject):
    """Require the named person on the confirmation statement itself."""
    if not subject:
        return True
    return bool(re.search(rf"\b(?:for|under the name) {re.escape(subject)}(?:[.!]?$|[,;] )", canonical(line)))
