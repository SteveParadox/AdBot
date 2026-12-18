"""Bind short, explicit measurement predicates without borrowing an entity or condition."""
from decimal import Decimal, localcontext
import re
from typing import NamedTuple

from .integrity import FIELD_RATE, MONEY, NUMBER, _FREQUENCY, _RATE, currency_label
from .requirements import join_initials


class Frame(NamedTuple):
    subject: str
    attribute: str
    past: bool
    scope: str

    @property
    def dimension(self):
        """Only a current, unqualified physical measurement fills a dimension on its own."""
        if not self.past:
            return self.physical

    @property
    def physical(self):
        if not self.scope and self.attribute in _PHYSICAL:
            return self.attribute


_LENGTH = {"km", "m", "cm", "mm", "mile", "ft", "inch", "yard"}
_MASS = {"g", "mg", "kg", "tonne", "ton"}
_DIMENSIONS = {"tall": "height", "high": "height", "long": "length", "wide": "width", "deep": "depth"}
_PHYSICAL = frozenset(_DIMENSIONS.values()) | {"weight", "mass", "altitude", "elevation"}
_SCALARS = {
    **dict.fromkeys((_PHYSICAL - {"weight", "mass"}) | {"thickness", "diameter", "radius", "distance"}, _LENGTH),
    **dict.fromkeys(("weight", "mass"), _MASS),
    **dict.fromkeys(("duration", "latency", "runtime"), {"ms", "second", "minute", "hour", "day", "week", "month", "year"}),
    "power": {"mW", "w", "kw", "mw"},
    "energy": {"mWh", "kwh", "mwh"},
    "frequency": {"mHz", "hz", "khz", "mhz", "ghz"},
    "volume": {"litre"},
}


def scalar_units(label):
    """Only explicit scalar properties have a dimension check here.

    Use the full qualified label for subject binding and disputes. Checking
    a measurement family alone cannot establish *which* part was measured.
    """
    head = re.sub(r" (?:rating|input|output|gain|loss|difference|change|variation)$", "", label).rpartition(" ")[-1]
    return _SCALARS.get(head)


_ALIASES = {"cost": "price", "costs": "price", "weighs": "weight", "weighed": "weight"}
_NOUN = r"(?:price|cost|weight|mass|height|width|depth|length|elevation|altitude)"
_FIELD = re.compile(rf"(?:(\w+) )?({_NOUN})(?: \(({FIELD_RATE})\))?")
_NAME = r"[\w'.+#&()/,-]+(?: [\w'.+#&()/,-]+){0,11}"
POSSESSION = re.compile(rf"(?P<owner>{_NAME}) (?P<verb>has|have|had) (?:an? )?"
                        r"(?P<label>[\w-]+(?: [\w-]+){0,3}) of")
_OF = re.compile(rf"(?:(\w+) )?({_NOUN}) of ({_NAME}) (is|was)")
_NAMED = re.compile(rf"({_NAME}?)(?:'s)? (?:({'|'.join(_FREQUENCY)}|current) )?({_NOUN}) (is|was)")
_PRICED = re.compile(rf"({_NAME}) (is|was) priced at")
_DIRECT = re.compile(rf"({_NAME}) ([a-z]+)")
_ARTICLE = re.compile(r"^(?:the|an?) ")
_CORRECTION = re.compile(r"^(?:correction|erratum|update):\s*")
_ADVERB = re.compile(r"\b(?:currently|now) (?=(?:costs|weighs|is|priced at|has|have)\b)")


def normalized(text):
    return " ".join(text.replace("’", "'").casefold().split())


def denied_frame(prefix, suffix, unit):
    """A denied amount opposes that exact value only."""
    if len(prefix) > 180:
        return None
    lead = normalized(prefix)
    positive = re.sub(r"\bdoes not (cost|weigh)$", r"\1s", lead)
    positive = re.sub(r"\b(?:does|do) not have (?=(?:an? )?(?:[\w-]+ ){1,4}of$)", "has ", positive)
    positive = re.sub(r"\b(is|was|are|were) not(?= priced at$|$)", r"\1", positive)
    if positive != lead:
        return frame(positive, suffix, unit)


def name(text):
    return _ARTICLE.sub("", join_initials(normalized(text)))


def numbered_amount(markers, owner):
    """Every earlier numeric token must belong to the identified actor."""
    return (len(markers) > 1
            and bool(markers[-1]["symbol"] or markers[-1]["currency"] or markers[-1]["unit"])
            and not any(m["symbol"] or m["currency"] or m["unit"] or m["per"] for m in markers[:-1])
            and [m.groups("") for m in markers[:-1]] == NUMBER.findall(owner))


def _label(noun, modifier, interval):
    if modifier and modifier != "current" and _FREQUENCY.get(modifier) != interval:
        return None
    return _ALIASES.get(noun, noun)


def field_measurement(owner, label, amount):
    """Bind a whole numeric field to a property, without inventing a sentence.

    Only a named owner and an unqualified property in comparable units
    can contradict prose. A rate must agree with any explicit denominator.
    """
    if not owner or len(owner) > 160 or not re.fullmatch(_NAME, name(owner)):
        return None
    unit, value = canonical_quantity(*amount)
    base, _, interval = unit.partition("/")
    if base in MONEY:
        label = currency_label(label.upper(), base)
    match = _FIELD.fullmatch(normalized(label))
    if not match or (match[1] and match[3]):
        return None
    modifier = match[1] or match[3]
    if modifier and modifier != "current":
        stated = modifier[4:] if modifier.startswith("per ") else _FREQUENCY.get(modifier)
        if not stated or (interval and stated != interval):
            return None
        unit = f"{base}/{stated}"
    attribute = _ALIASES.get(match[2], match[2])
    compatible_units = MONEY if attribute == "price" else _MASS if attribute in {"mass", "weight"} else _LENGTH
    if base in compatible_units:
        return Frame(name(owner), attribute, False, ""), unit, value


def frame(prefix, suffix, unit):
    """Retain full ordered subjects and qualifiers outside a normalized rate.

    A clause must identify its own actor. Unknown verbs remain distinct even
    when both values have identical units. A number preceded by "saves" can
    never be treated as the purchase price.
    """
    if len(prefix) > 180 or len(suffix) > 100:
        return None
    base, _, interval = (unit or "").partition("/")
    lead = _ADVERB.sub("", _CORRECTION.sub("", normalized(prefix)))
    scope = normalized(suffix.strip(" .!;"))
    if interval and (rate := _RATE.match(scope)):
        scope = scope[rate.end():].strip()
    if match := _PRICED.fullmatch(lead):
        who, attribute, past = match[1], "price", match[2] == "was"
    elif match := POSSESSION.fullmatch(lead):
        # A property must be stated explicitly. A discount, delivery fee
        # or unrelated attribute cannot establish the purchase price.
        if not (field := _FIELD.fullmatch(match["label"])):
            return None
        who = match["owner"]
        attribute, past = _label(field[2], field[1], interval), match["verb"] == "had"
    elif match := _OF.fullmatch(_ARTICLE.sub("", lead)):
        who, attribute, past = match[3], _label(match[2], match[1], interval), match[4] == "was"
    elif match := _NAMED.fullmatch(lead):
        who, attribute, past = match[1].removesuffix("'s"), _label(match[3], match[2], interval), match[4] == "was"
    elif match := _DIRECT.fullmatch(lead):
        who, verb = match.groups()
        past = verb in {"was", "were", "weighed", "cost"}
        attribute = _ALIASES.get(verb, verb)
        if verb in {"is", "was", "are", "were"}:
            adjective, _, rest = scope.partition(" ")
            if adjective in _DIMENSIONS:
                attribute, scope = _DIMENSIONS[adjective], rest
            else:
                attribute = "value"
    else:
        return None
    if not attribute or not who:
        return None
    if unit and ((attribute == "price" and base not in MONEY)
            or (attribute in _PHYSICAL and base not in (_MASS if attribute in {"weight", "mass"} else _LENGTH))):
        return None
    return Frame(name(who), attribute, past, scope)


def compatible(request, observed, unit):
    if not request or request.past != observed.past:
        return False
    if request.attribute != "value":
        return request.attribute == observed.attribute
    base = unit.partition("/")[0]
    # A higher linear measurement is not evidence of greater height
    # when the observations only establish width or length.
    if base in _LENGTH:
        return observed.attribute in {"height", "altitude", "elevation"}
    if base in _MASS:
        return observed.attribute in {"mass", "weight", "value"}
    if base in MONEY:
        return observed.attribute == "price"
    return observed.attribute in {"value", "has", "had"}


def subject(label, subjects):
    """A declared subject can be shortened only when its identity remains unique."""
    if not subjects or label in subjects:
        return label
    chosen = [item for item in subjects if item.endswith(" " + label) or item.startswith(label + " ")]
    if len(chosen) == 1:
        return chosen[0]


def observed_heading(row, subjects):
    """Only a rendered heading exactly naming a declared actor can expand a label."""
    if row.get("extraction_method") != "rendered_dom" or "table_header" in row or "table_owner" in row:
        return ""
    heading = row.get("heading")
    if type(heading) is str and 0 < len(heading) <= 160:
        owner = name(heading)
        if owner in subjects:
            return owner
    return ""


def observed_subject(label, heading):
    if heading and (heading.endswith(" " + label) or heading.startswith(label + " ")):
        return heading
    return label


def price_label(frame):
    """Align a named price and its seller without sorting product names."""
    if "price" not in frame or frame.count("#") != 1 or set(frame) & {"and", "by", "than", "from", "to", "between"}:
        return None
    marker = frame.index("#")
    head, tail = frame[:marker], frame[marker:]
    if "charges" in head and "price" in head and head.index("charges") < head.index("price"):
        # "X charges a Y price of ..." and "the Y price of X is ...".
        pivot = head.index("charges")
        head = head[pivot + 1:] + head[:pivot]
    labels = tuple(w for w in head if w not in {"the", "a", "is", "of"})
    if len(labels) >= 2 and "price" in labels:
        if labels[-1] == "price":
            labels = ("price", *labels[:-1])
        return labels + tail


_METRIC = {"mg": ("g", -3), "kg": ("g", 3), "tonne": ("g", 6),
           "mm": ("m", -3), "cm": ("m", -2), "km": ("m", 3)}
_METRES = {"ft": Decimal("0.3048"), "inch": Decimal("0.0254"),
           "yard": Decimal("0.9144"), "mile": Decimal("1609.344")}


def canonical_quantity(unit, value):
    """Compare exactly defined scales without changing citation support or rounding."""
    numerator, separator, denominator = unit.partition("/")
    if numerator in _METRES:
        scale = _METRES[numerator]
        with localcontext() as ctx:
            ctx.prec = len(value.as_tuple().digits) + len(scale.as_tuple().digits)
            return "m" + separator + denominator, value * scale
    if numerator not in _METRIC:
        return unit, value
    base, power = _METRIC[numerator]
    sign, digits, exponent = value.as_tuple()
    return base + separator + denominator, Decimal((sign, digits, exponent + power))
