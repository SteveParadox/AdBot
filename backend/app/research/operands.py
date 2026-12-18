"""Check the dependencies of derived claims without seeing the proposed answer.

The analyst verifies the proposed arithmetic. An independent pass checks the
two measurements, including when neither number occurs in the conclusion.
Only a contradiction can be inferred here, never affirmative support.
"""
import re

from .comparison import relative_comparison
from .integrity import MONEY, NUMBER, _FREQUENCY, _RATE
from .statements import statements


def depends_on_operands(text, references, excerpts):
    """Only synthesized two-sided assertions require the extra comparison."""
    return (len(references) == 2 and bool(relative_comparison(text))
            and all(text != excerpts[key] for key in references))


def disputed_inputs(references, excerpts, contrary, cache, checkpoint=None):
    """Resolve just the selected operand statements through the shared index."""
    result = {}
    for key in references:
        if checkpoint:
            checkpoint()
        if key not in cache:
            found = {}
            for part in statements(excerpts[key]):
                if checkpoint:
                    checkpoint()
                if NUMBER.search(part):
                    found.update(contrary(part))
                    if len(found) >= 20:
                        break
            cache[key] = found
        for identifier, reason in cache[key].items():
            if identifier not in references:
                result[identifier] = reason
                if len(result) == 20:
                    return result
    return result


_NAME = r"[\w-]+(?: [\w-]+){0,9}"
_COSTS = re.compile(rf"({_NAME}) costs")
_PRICE = re.compile(rf"({_NAME})(?:'s (?:cost|price) (is|was)| (is|was) priced at)")
_NOMINAL = re.compile(rf"(?:(\w+) )?(?:price|cost) of (?:the )?({_NAME}) (is|was)")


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


def price_identity(prefix, suffix, unit):
    """Align direct price predicates without discarding conditions or product scope.

    The caller already bound currency, denominator, date and exact magnitude.
    Preserve each complete name and tense. An additional modifier at either
    end can change the meaning, so do not guess about unrecognized qualifiers.
    """
    base, _, rate = unit.partition("/")
    if base not in MONEY or len(prefix) > 160 or len(suffix) > 48:
        return None
    tail = suffix.strip(" .!;").casefold()
    if tail and (not rate or not _RATE.fullmatch(tail)):
        return None
    lead = " ".join(prefix.casefold().replace("’", "'").split()).removeprefix("the ")
    if match := _COSTS.fullmatch(lead):
        return match[1], "is"
    if match := _PRICE.fullmatch(lead):
        return match[1], match[2] or match[3]
    if match := _NOMINAL.fullmatch(lead):
        if not match[1] or _FREQUENCY.get(match[1]) == rate:
            return match[2], match[3]
