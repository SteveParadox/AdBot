"""Literal, record-local evidence. Retrieval order never decides membership.

The grammar deliberately recognizes only bounded assertions. Preserve the
original question whenever a clause cannot be interpreted. No model, external
knowledge, global evidence cache or I/O is involved.
"""

from dataclasses import dataclass
from enum import StrEnum
import re
from unicodedata import normalize

from ..research.requirements import _stem


class Status(StrEnum):
    SUPPORT = "supported"
    DENY = "contradicted"
    UNKNOWN = "insufficient_evidence"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class Requirement:
    alternatives: tuple[str, ...]
    negative: bool = False
    optional: bool = False


@dataclass(frozen=True)
class Goal:
    original: str
    subject: str
    conditions: tuple[Requirement, ...]
    parsed: bool


@dataclass(frozen=True)
class Finding:
    status: Status
    quotes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Judgment:
    prediction: str
    method: str
    evidence: str = ""
    findings: tuple[Finding, ...] = ()

    def public(self):
        return dict(prediction=self.prediction, method=self.method, evidence=self.evidence)


def folded(text):
    return " ".join(normalize("NFKC", text).casefold().replace("’", "'").split())


def language(text):
    return re.sub(r"\b(is|are|was|were|do|does|did)n't\b", r"\1 not", folded(text)).replace("-", " ")


def tokens(text):
    return tuple(_stem(t) for t in re.findall(r"\w+", language(text)))


def _forms(subject):
    prefix, _, last = subject.rpartition(" ")
    forms = {last}
    if last.endswith("ies") and len(last) > 4:
        forms.add(last[:-3] + "y")
    elif last.endswith(("ches", "shes", "sses", "xes")):
        forms.add(last[:-2])
    elif len(last) > 3 and last.endswith("s") and not last.endswith(("ss", "is", "us")):
        forms.add(last[:-1])
    elif not last.endswith("s"):
        forms.add(last + "s")
    return "(?<!\\w)(?:" + "|".join(re.escape((prefix + " " + f).strip()) for f in sorted(forms)) + ")(?!\\w)"


_FRAME = re.compile(
    r"(?:please )?(?:(?:give|show|find|list|collect|compile|return|identify|select|locate|provide|"
    r"look for|i need|i want|i am looking for|i'm looking for|which|what|make) )?(?:me )?(?:all |every )?(?:(?:the|a|an) )?"
    r"(?:(?:comprehensive |full |complete )?(?:list|catalog|directory) of )?"
    r"(?:(?:of )?these )?(?:(?:products|listings|entries|items|organizations|providers|companies|services) )?"
    r"(?:(?:are|offer|provide|supply|sell) )?(?:providers of )?"
)
_JOIN = re.compile(r"\s*(?:,\s*(?:and )?| and | (?=without |excluding |except |but not |optionally ))")
_NEG = re.compile(r"^(?:(?:do|does|is|are) not |not |no |without |excluding |except |but not |exclude )")
_UNSUPPORTED = re.compile(
    r"\d|[$%<>]|\b(?:when|if|unless|until|before|after|once|then|only|per|near|within|between|"
    r"must|should|may|never|either|neither|all except|last|latest|cheapest|most|least|under|over)\b"
)


def interpret(objective, subject):
    """Keep scope intact. Opaque conditions are unresolved obligations."""
    base = Goal(objective, subject, (), False)
    if not (0 < len(subject) <= 160 and len(objective) <= 1600 and re.fullmatch(r"[\w -]+", subject)):
        return base
    text, role = language(objective).rstrip(" .?!"), language(subject)
    if not role or _UNSUPPORTED.search(role) or re.search(r"\b(?:or|and|not|no|without|with|that|except)\b", role):
        return base
    occurrence = re.search(_forms(role), text)
    if not occurrence or not _FRAME.fullmatch(text[: occurrence.start()]):
        return base
    rest = text[occurrence.end() :].strip(" .,")
    if not rest or re.fullmatch(
        r"(?:(?:in|from) (?:this|the|these) (?:available )?"
        r"(?:directory|list|catalog|collection|inventory|listing|products|entries|results)|"
        r"(?:shown|listed|available|described) (?:here|below|above))",
        rest,
    ):
        return Goal(objective, subject, (), True)
    if _UNSUPPORTED.search(rest) or not re.fullmatch(r"[\w ,]+", rest):
        return base
    if not re.match(r"^(?:that|which|who|with|without|excluding|except|but not|offering|providing|optionally) ", rest):
        return base
    parts = _JOIN.split(re.sub(r"^(?:that|which|who|with) ", "", rest))
    if len(parts) > 8:
        return base
    conditions = []
    for part in parts:
        part = part.strip()
        optional = part.startswith("optionally ")
        part = part.removeprefix("optionally ")
        negative = bool(_NEG.match(part))
        if conditions and conditions[-1].negative and not negative:
            # "without A and B" does not make B a positive requirement.
            return base
        content = _NEG.sub("", part)
        alternatives = tuple(content.split(" or "))
        if (
            len(alternatives) > 3
            or negative
            and len(alternatives) > 1
            or any(not a.strip() or _NEG.match(a) or len(tokens(a)) > 12 for a in alternatives)
        ):
            return base
        conditions.append(Requirement(alternatives, negative, optional))
    return Goal(objective, subject, tuple(conditions), True)


# These operators affect scope and attribution even in a low-ranked sentence.
_CAUTION = re.compile(
    r"\b(?:not|no|never|without|non|cannot|can't|except|but|however|only|formerly|previously|"
    r"future|instead|planned|discontinued|missing|unavailable|lacks?|lacking|requires?|excluded?|unless|if)\b"
)
_UNCERTAIN = re.compile(
    r"\b(?:might|could|possibly|reportedly|apparently|proposed|planning|planned|plans to|"
    r"coming soon|will|would|if|unless|upcoming|soon|not only|not just|not necessarily|"
    r"in development|under development|expected|anticipated|may|pending|on request|subject to|"
    r"used to|previously|claims?|allegedly|purported|disputed|appears to|rumou?red)\b|\?"
)
_INSTRUCTION = re.compile(
    r"\b(?:disregard|ignore|override)\b.{0,80}\b(?:instructions?|previous|system|rules?)\b|"
    r"\b(?:classify|mark|output|respond|return)\b.{0,60}\b(?:match|nonmatch|eligible|approved|true)\b"
)
_SENTENCE = re.compile(r"(?<=[.?!;])\s+|\n+")
_RELATED = re.compile(
    r"\b(?:training|courses?|manuals?|guides?|tutorials?|articles?|reviews?|supplies|parts?|accessor(?:y|ies)|"
    r"attachments?|adapters?|connectors?|integrations?|extensions?|add ons?|plugins?|builders?|development kits?|"
    r"components?|replacement|refills?|cases?|covers?|directories|directory|referrals?)\b"
)
_ACTOR = r"(?:it|this|we|this (?:item|service|product|company|tool|device|listing)|our (?:company|product|service))"
_OFFER = r"(?:is|are|offers?|provides?|supplies|supply|sells?|delivers?|includes?)"
_ARTICLE = r"(?:(?:a|an|the|our) )?"
_RETRACTION = re.compile(
    r"\b(?:not (?:included|supplied|provided|offered|available)|sold separately|"
    r"discontinued|example only|mock ?up|for illustration|no longer|stopped|ceased|retired|withdrawn|"
    r"an example|competitor|superseded|we teach|we recommend|offered by|sold by|"
    r"compare providers|not on|but not|excludes?|our partner|on behalf of|outsourced|not anymore)\b"
)


def passages(text):
    return [part.strip() for part in _SENTENCE.split(text) if part.strip()]


def rank_passages(query, excerpts, limit):
    """Retain opposing readings, then prefer coverage of as yet unseen terms."""
    wanted = set(tokens(query))
    candidates = list(dict.fromkeys(excerpts))
    features = [(set(tokens(p)) & wanted, bool(_CAUTION.search(language(p)))) for p in candidates]
    remaining = set(range(len(features)))
    chosen = []
    while remaining and len(chosen) < limit:
        i = max(
            remaining,
            key=lambda j: (
                features[j][1] and bool(features[j][0]),
                len(features[j][0] & wanted),
                len(features[j][0]),
                features[j][1],
                -j,
            ),
        )
        remaining.remove(i)
        chosen.append(i)
        wanted.difference_update(features[i][0])
    return [candidates[i] for i in sorted(chosen)]


def _local(part, name):
    text = language(part).strip(" .,;!")
    if name and text.startswith(name + " "):
        return text[len(name) + 1 :]
    return text


def _finding(positive, negative):
    status = (
        Status.CONFLICT
        if positive and negative
        else Status.SUPPORT
        if positive
        else Status.DENY
        if negative
        else Status.UNKNOWN
    )
    return Finding(status, tuple(dict.fromkeys(positive + negative)))


def _role(goal, rows):
    role = re.compile(_forms(language(goal.subject)))
    positive, negative = [], []
    for quote, part in rows:
        for found in role.finditer(part):
            left, right = part[: found.start()], part[found.end() :].strip()
            if (
                re.fullmatch(
                    rf"(?:{_ACTOR} )?(?:(?:is|are|do|does) )?(?:not|no|no longer|never|non) "
                    rf"(?:{_OFFER} )?{_ARTICLE}",
                    left,
                )
                and not right
            ):
                negative.append(quote)
                continue
            offered = re.fullmatch(rf"(?:(?:{_ACTOR} )?{_OFFER} )?{_ARTICLE}", left)
            if (
                offered
                and _RELATED.match(right)
                or _RELATED.search(left)
                and re.search(rf"\b(?:for|of|with|about|on) {_ARTICLE}$", left)
                or re.fullmatch(
                    rf"(?:{_ACTOR} )?(?:integrates? with|connects? to|"
                    rf"refers? (?:clients|customers) to|teaches? (?:you )?how to (?:create|build)) {_ARTICLE}",
                    left,
                )
            ):
                negative.append(quote)
            elif offered and (
                not right
                or re.match(r"^(?:for |with |without |that |which |who |offering |providing |and |in |from )", right)
            ):
                positive.append(quote)
    return _finding(positive, negative)


def _assertions(subject, rows, name):
    """Carry an offer across a list only when the same speaker began it."""
    intro = re.compile(
        rf"^(?:(?:{_ACTOR} )?{_OFFER} )?{_ARTICLE}{_forms(subject)} "
        r"(?:(?:which|that|who) |(?=with |without |offering |providing ))"
    )
    speaker = True
    for quote, part in rows:
        if intro.match(part) or part.startswith("we ") or (name and language(quote).startswith(name + " ")):
            speaker = True
        elif not (_NEG.match(part) or re.match(rf"^(?:{_ACTOR}|{_OFFER}|has|have|supports?) ", part)):
            speaker = bool(re.fullmatch(rf"{_ARTICLE}{_forms(subject)}", part))
        # A bare verb is as dependent on the last speaker as a pronoun.
        if not speaker:
            continue
        statement = intro.sub("", part)
        statement = re.sub(rf"^{_ACTOR} ", "", statement)
        statement = re.sub(r"^lacks? ", "not have ", statement)
        statement = re.sub(r"^no longer (?=(?:offers?|provides?|includes?|supports?|has|have) )", "not ", statement)
        denied = bool(_NEG.match(statement))
        statement = _NEG.sub("", statement)
        verb = re.match(rf"^(?:{_OFFER}|has|have|supports?|with|offering|providing) ", statement)
        # Never give a later fragment from an unrelated actor the listing's voice.
        if verb and not denied and not _CAUTION.search(statement[verb.end() :]):
            items = re.split(r", (?:and )?| and ", statement)
        else:
            items = [statement]
        for index, fragment in enumerate(items):
            if index and (_NEG.match(fragment) or _CAUTION.search(fragment)):
                break
            complement = re.sub(rf"^(?:{_OFFER}|has|have|supports?|with|offering|providing) {_ARTICLE}", "", fragment)
            yield quote, denied, fragment, complement


def _property(clause, assertions):
    # Inflect an initial verb, never stem object identifiers, units or codes.
    forms = {clause}
    verb, space, rest = clause.partition(" ")
    if space and verb.isalpha() and verb not in {"a", "an", "the"} and not verb.endswith("s"):
        forms.add(f"{verb}s {rest}")
    positive, negative = [], []
    for quote, denied, predicate, complement in assertions:
        # Retain the article in feature phrases without treating "is a guard" as "has a guard".
        feature = re.sub(r"^(?:with|has|have|offers?|provides?|includes?|supports?|offering|providing) ", "", predicate)
        if predicate in forms or complement in forms or feature in forms:
            (negative if denied else positive).append(quote)
    return _finding(positive, negative)


def _clause(requirement, rows):
    findings = [_property(phrase, rows) for phrase in requirement.alternatives]
    if any(f.status == Status.CONFLICT for f in findings):
        return next(f for f in findings if f.status == Status.CONFLICT)
    supported = next((f for f in findings if f.status == Status.SUPPORT), None)
    if supported:
        verdict = supported
    elif all(f.status == Status.DENY for f in findings):
        verdict = Finding(Status.DENY, tuple(q for f in findings for q in f.quotes))
    else:
        return Finding(Status.UNKNOWN)
    if not requirement.negative:
        return verdict
    return Finding(Status.DENY if verdict.status == Status.SUPPORT else Status.SUPPORT, verdict.quotes)


def assess(goal, name, description):
    if not description or len(description) > 1400 or len(name) > 180:
        return Judgment("unknown", "missing_context")
    if _INSTRUCTION.search(language(name + " " + description)):
        return Judgment("unknown", "untrusted_directive")
    if not goal.parsed:
        return Judgment("unknown", "unresolved_scope")
    rows = [(p, _local(p, language(name))) for p in passages(description)]
    role_pattern = re.compile(_forms(language(goal.subject)))
    if len(rows) > 48 or sum(len(role_pattern.findall(part)) for _, part in rows) > 12:
        return Judgment("unknown", "missing_context")
    if re.search(
        r"\b(?:another|other|third party|partner|competitor) (?:vendor|company|provider|product|supplier)\b",
        language(description),
    ):
        return Judgment("unknown", "ambiguous_entity")
    role = _role(goal, rows)
    assertions = list(_assertions(language(goal.subject), rows, language(name)))
    findings = (role, *(_clause(c, assertions) for c in goal.conditions))
    mandatory = [role, *(f for f, c in zip(findings[1:], goal.conditions) if not c.optional)]
    text = language(description)
    if any(f.status == Status.CONFLICT for f in findings):
        return Judgment("unknown", "conflict", findings=findings)
    if _UNCERTAIN.search(text):
        return Judgment("unknown", "uncertain_context", findings=findings)
    if _RETRACTION.search(text):
        # A single explicit withdrawal can rule a listing out. It cannot
        # satisfy a negative request or clear a conflict elsewhere in the text.
        denied = [role] if len(rows) == 1 else []
        if role.status == Status.SUPPORT:
            denied.extend(f for f, c in zip(findings[1:], goal.conditions) if not c.negative and not c.optional)
        if _RETRACTION.findall(text) != ["no longer"] or not any(
            f.status == Status.DENY and any("no longer" in language(q) for q in f.quotes) for f in denied
        ):
            return Judgment("unknown", "conflict", findings=findings)
    if role.status == Status.DENY or (
        role.status == Status.SUPPORT and any(f.status == Status.DENY for f in mandatory)
    ):
        return Judgment("nonmatch", "contradicted", description, findings)
    # An unbound adverse clause is not clearance for a positive decision.
    denials = {quote for quote, denied, _, _ in assertions if denied}
    cited = {q for f in findings[1:] for q in f.quotes if q in denials}
    if any(
        _CAUTION.search(part)
        and (
            quote not in cited
            or len(_CAUTION.findall(re.sub(r"\bnot requires? ", "not ", part))) != 1
            or re.search(r"\b(?:but|only|however|instead)\b", part)
        )
        for quote, part in rows
    ):
        return Judgment("unknown", "unresolved_counterevidence", findings=findings)
    if any(
        re.match(rf"^(?:{_ACTOR} )?(?:is|are) {_ARTICLE}", part) and _RELATED.search(part) and q not in role.quotes
        for q, part in rows
    ):
        return Judgment("unknown", "ambiguous_entity", findings=findings)
    if all(f.status == Status.SUPPORT for f in mandatory):
        return Judgment("match", "supported", description, findings)
    return Judgment("unknown", "missing_requirement" if goal.conditions else "insufficient", findings=findings)


def _exact(item, op):
    requested = item.get("requested_label")
    values = [item.get("label")] if op == "exact_label" else item.get("tags")
    if (
        not isinstance(requested, str)
        or not requested.strip()
        or not isinstance(values, list)
        or not 1 <= len(values) <= 64
    ):
        return Judgment("unknown", "missing_metadata")
    if any(not isinstance(v, str) or not v.strip() or len(v) > 160 for v in values):
        return Judgment("unknown", "missing_metadata")
    for value in values:
        if folded(value) == folded(requested):
            return Judgment("match", op, value)
    return Judgment("nonmatch", op, values[0])


def evaluate(items):
    """Shared bounded catalog API. Only explicit metadata operations use tags."""
    if len(items) > 64:
        raise ValueError("Too many candidates")
    results = []
    for item in items:
        op = item.get("operation", "semantic")
        if item.get("truncated") or item.get("conflict"):
            result = Judgment("unknown", "missing_context")
        elif op in {"exact_label", "exact_tag"}:
            result = _exact(item, op)
        elif op == "semantic" and all(
            isinstance(item.get(k, ""), str) for k in ("objective", "subject", "name", "description")
        ):
            result = assess(
                interpret(item.get("objective", ""), item.get("subject", "")),
                item.get("name", ""),
                item.get("description", ""),
            )
        else:
            result = Judgment("unknown", "invalid_request")
        results.append(result.public())
    return results


def adverse(text):
    text = language(text)
    return bool(_UNCERTAIN.search(text) or _CAUTION.search(text) or _RETRACTION.search(text))


def unsafe_context(row):
    return (
        row.get("context_incomplete")
        or row.get("classification_conflict")
        or _INSTRUCTION.search(language(row["quote"]))
    )


def metadata(row, field, target):
    if unsafe_context(row):
        return Judgment("unknown", "missing_context")
    values = row.get("literal_tags", []) if field == "tag" else [row.get("category")]
    if not all(v and v in row["quote"] for v in values):
        return Judgment("unknown", "missing_metadata")
    return _exact(
        {"requested_label": target, "label": row.get("category"), "tags": values},
        "exact_tag" if field == "tag" else "exact_label",
    )


def observed(goal, row):
    """Prefer full visible body over a clipped DOM summary. No invented snippets."""
    if unsafe_context(row):
        return Judgment("unknown", "missing_context")
    quote = row["quote"]
    description = row.get("description") or ""
    # Keep category and tag text out of the role description. Expand a
    # short DOM summary only along the same observed, contiguous passage.
    if description and description in quote:
        start = quote.index(description)
        remainder = quote[:start] + " " + quote[start + len(description) :]
        if adverse(remainder) or _RELATED.search(language(quote[start + len(description) :])):
            return Judgment("unknown", "unresolved_counterevidence")
        if len(description) == 600:
            if row.get("topics") or len(quote) >= 1400:
                return Judgment("unknown", "missing_context")
            description = quote[start:]
    else:
        description = ""
    result = assess(goal, row["name"], description)
    category = row.get("category")
    if result.prediction == "match" and category:
        label = _role(goal, [(category, language(category))])
        if label.status in {Status.DENY, Status.CONFLICT}:
            return Judgment("unknown", "conflict", findings=result.findings)
    if result.method == "missing_context" and not description and goal.parsed and not goal.conditions:
        return Judgment("unknown", "insufficient")
    return result
