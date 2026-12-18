"""Check the dependencies of derived claims without seeing the proposed answer.

The analyst verifies the proposed arithmetic. An independent pass checks the
two measurements, including when neither number occurs in the conclusion.
Only a contradiction can be inferred here, never affirmative support.
"""

from .comparison import relative_comparison
from .integrity import NUMBER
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
                    found.update(contrary(part, reference=key))
                    if len(found) >= 20:
                        break
            cache[key] = found
        for identifier, reason in cache[key].items():
            if identifier not in references:
                result[identifier] = reason
                if len(result) == 20:
                    return result
    return result
