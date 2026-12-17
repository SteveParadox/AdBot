"""Exact, bounded direct answers. Only whole questions in the grammar qualify."""

import re
from datetime import date, datetime, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_NUMBER = r"(?:[0-9]{1,24}(?:\.[0-9]{1,18})?|\.[0-9]{1,18})"
_TOKEN = re.compile(_NUMBER + r"|[x()+*/-]")
_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_ZONE = r"(?:UTC|[A-Za-z_]+(?:/[A-Za-z_+-]+){1,2})"


def _expression(text, *, allow_x=False):
    """Return a*x+b exactly. No evaluation of general Python expressions."""
    tokens = _TOKEN.findall(text)
    if not 1 <= len(tokens) <= 64 or "".join(tokens) != "".join(text.split()):
        raise ValueError
    # Whitespace cannot merge tokens or create implicit multiplication.
    pos = 0
    undefined = False

    def peek():
        return tokens[pos] if pos < len(tokens) else ""

    def parse(minimum=0, depth=0):
        nonlocal pos, undefined
        if depth > 12:
            raise ValueError
        token = peek()
        pos += 1
        if token in {"+", "-"}:
            a, b = parse(3, depth + 1)
            if token == "-":
                a, b = -a, -b
        elif token == "(":
            a, b = parse(0, depth + 1)
            if peek() != ")":
                raise ValueError
            pos += 1
        elif token == "x" and allow_x:
            a, b = Fraction(1), Fraction(0)
        elif re.fullmatch(_NUMBER, token):
            a, b = Fraction(0), Fraction(token)
        else:
            raise ValueError
        precedence = {"+": 1, "-": 1, "*": 2, "/": 2}
        while (power := precedence.get(peek(), -1)) >= minimum:
            op = peek()
            pos += 1
            c, d = parse(power + 1, depth + 1)
            if op == "+":
                a, b = a + c, b + d
            elif op == "-":
                a, b = a - c, b - d
            elif op == "*":
                if a and c:
                    raise ValueError
                a, b = a * d + b * c, b * d
            else:
                if c:
                    raise ValueError
                if d:
                    a, b = a / d, b / d
                else:
                    # Finish checking the grammar before declaring a domain error.
                    undefined = True
            if any(max(v.numerator.bit_length(), v.denominator.bit_length()) > 512 for v in (a, b)):
                raise ValueError
        return a, b

    result = parse()
    if pos != len(tokens):
        raise ValueError
    if undefined:
        raise ZeroDivisionError
    return result


def _result(method, answer, *, resolved=True):
    return {"method": method, "version": 1, "answer": str(answer),
            "status": "computed" if resolved else "unresolved"}


def solve(question: str):
    """No external facts or current-time assumptions. Abstain outside the supported grammar."""
    text = question.strip().removesuffix("?").strip()
    if len(text) > 256:
        return None
    try:
        if match := re.fullmatch(rf"(?:how many )?days between ({_DAY}) and ({_DAY})", text, re.I):
            start, end = map(date.fromisoformat, match.groups())
            return _result("elapsed_days", f"{abs((end - start).days)} days (elapsed calendar days).")
        if match := re.fullmatch(rf"(?i:convert) ({_DAY} [0-9]{{2}}:[0-9]{{2}}) ({_ZONE}) to ({_ZONE})", text):
            local = datetime.fromisoformat(match[1])
            source, target = ZoneInfo(match[2]), ZoneInfo(match[3])
            instants = {local.replace(tzinfo=source, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
            valid = [t for t in instants if t.astimezone(source).replace(tzinfo=None) == local]
            if len(valid) != 1:
                return _result("zone_conversion", "Local time is missing or ambiguous. Specify a UTC instant.",
                               resolved=False)
            return _result("zone_conversion", valid[0].astimezone(target).isoformat() + " " + target.key)
        lower = text.lower()
        if match := re.fullmatch(r"solve(?: for x[: ]+| )([^=]+)=([^=]+)", lower):
            if "x" not in match[1] + match[2] or re.search(r"/\s*[+-]?[0-9.]+x", lower):
                return None
            lhs, rhs = (re.sub(r"(?<=[0-9])x\b", "*x", side) for side in match.groups())
            a, b = _expression(lhs, allow_x=True)
            c, d = _expression(rhs, allow_x=True)
            if a == c:
                return _result("linear_equation", "No solution." if b != d else "All real numbers are solutions.")
            x = (d - b) / (a - c)
            if a * x + b != c * x + d:
                return None
            return _result("linear_equation", f"x = {x}")
        if match := re.fullmatch(rf"(?:what is |calculate )?({_NUMBER})% of ({_NUMBER})", lower):
            return _result("percentage", Fraction(match[1]) * Fraction(match[2]) / 100)
        if match := re.fullmatch(rf"what if ({_NUMBER}) (increases|decreases) by ({_NUMBER})%", lower):
            direction = 1 if match[2] == "increases" else -1
            return _result("percentage_scenario", Fraction(match[1]) * (1 + direction * Fraction(match[3]) / 100))
        if match := re.fullmatch(r"(?:calculate|what is|compute) (.+)", lower):
            return _result("rational_arithmetic", _expression(match[1])[1])
    except ZeroDivisionError:
        return _result("undefined", "Division by zero is undefined.", resolved=False)
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        pass
    return None
