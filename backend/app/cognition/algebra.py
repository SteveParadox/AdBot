"""Bounded rational arithmetic and affine constraints. There is no executable expression syntax."""

from fractions import Fraction
from operator import ge, gt, le, lt
import re

from .calculation import NUMBER, bounded

_TOKEN = re.compile(NUMBER + r"|[xyz()+*/-]")
_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}
_OPERATORS = {"<": lt, ">": gt, "<=": le, ">=": ge}
_REVERSE = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}


def _expression(text, variables):
    """Parse a list of coefficients followed by the constant term."""
    if variables:
        # 1/2x has two common readings. Explicit 1/2*x and 1/(2*x)
        # are unambiguous, but the latter is outside the affine grammar.
        if re.search(r"/(?:\s*[+-])*\s*[0-9.]+[xyz]", text):
            raise ValueError
        text = re.sub(r"(?<=[0-9])(?=[xyz]\b)", "*", text)
    tokens = _TOKEN.findall(text)
    if not 1 <= len(tokens) <= 64 or "".join(tokens) != "".join(text.split()):
        raise ValueError
    index = 0
    undefined = False

    def peek():
        return tokens[index] if index < len(tokens) else ""

    def parse(minimum=0, depth=0):
        nonlocal index, undefined
        if depth > 12:
            raise ValueError
        token = peek()
        index += 1
        if token in {"+", "-"}:
            row = parse(3, depth + 1)
            if token == "-":
                row = tuple(-v for v in row)
        elif token == "(":
            row = parse(0, depth + 1)
            if peek() != ")":
                raise ValueError
            index += 1
        elif token in variables:
            row = (*[Fraction(int(v == token)) for v in variables], Fraction(0))
        elif re.fullmatch(NUMBER, token):
            row = (Fraction(0),) * len(variables) + (Fraction(token),)
        else:
            raise ValueError
        while (power := _PRECEDENCE.get(peek(), -1)) >= minimum:
            op = peek()
            index += 1
            other = parse(power + 1, depth + 1)
            if op in {"+", "-"}:
                row = bounded((a + b if op == "+" else a - b) for a, b in zip(row, other, strict=True))
            elif op == "*":
                if any(other[:-1]):
                    if any(row[:-1]):
                        raise ValueError
                    row, other = other, row
                row = bounded(v * other[-1] for v in row)
            elif any(other[:-1]):
                raise ValueError
            elif other[-1]:
                row = bounded(v / other[-1] for v in row)
            else:
                # Only report division by zero if all input is well formed.
                undefined = True
        return row

    result = parse()
    if index != len(tokens):
        raise ValueError
    return result, undefined


def arithmetic(expression):
    row, undefined = _expression(expression, ())
    if undefined:
        raise ZeroDivisionError
    return row[0]


def _inequality(row, variable, operator):
    coefficient, rhs = row
    if not coefficient:
        return "All real numbers are solutions." if _OPERATORS[operator](0, rhs) else "No solution."
    point, = bounded([rhs / coefficient])
    chosen = operator if coefficient > 0 else _REVERSE[operator]
    # Check the boundary and both sides against the original inequality.
    for x in (point - 1, point, point + 1):
        if _OPERATORS[chosen](x, point) != _OPERATORS[operator](coefficient * x, rhs):
            raise ValueError
    return f"{variable} {chosen} {point}"


def _system(rows, variables):
    """Reduce up to four simultaneous affine equations in at most three unknowns."""
    matrix = list(rows)
    rank = 0
    for column in range(len(variables)):
        pivot = next((i for i in range(rank, len(matrix)) if matrix[i][column]), None)
        if pivot is None:
            continue
        matrix[rank], matrix[pivot] = matrix[pivot], matrix[rank]
        divisor = matrix[rank][column]
        matrix[rank] = bounded(v / divisor for v in matrix[rank])
        for i, row in enumerate(matrix):
            if i != rank and row[column]:
                matrix[i] = bounded(a - row[column] * b for a, b in zip(row, matrix[rank], strict=True))
        rank += 1
    if any(not any(row[:-1]) and row[-1] for row in matrix):
        return "No solution."
    if rank < len(variables):
        return "All real numbers are solutions." if len(variables) == 1 else "Infinitely many solutions."
    values = [row[-1] for row in matrix[:rank]]
    for row in rows:
        if sum(a * x for a, x in zip(row[:-1], values, strict=True)) != row[-1]:
            raise ValueError
    return ", ".join(f"{name} = {value}" for name, value in zip(variables, values, strict=True))


def constraints(text):
    # Preserve uppercase spellings in existing inputs without silently merging
    # symbols like x and X when both are present.
    if any(symbol in text and symbol.upper() in text for symbol in "xyz"):
        raise ValueError
    match = re.fullmatch(r"solve(?: for ([xyz](?:, ?[xyz])?(?: and [xyz])?)[: ]+| )(.+)", text.lower())
    if not match:
        return None
    declared, body = match.groups()
    clauses = re.split(r"\s+and\s+|;", body.replace("≤", "<=").replace("≥", ">="))
    variables = sorted(set(re.findall("[xyz]", body)))
    if not variables or len(clauses) > 4 or (len(clauses) == 1 and len(variables) > 1):
        raise ValueError
    if declared and sorted(re.findall("[xyz]", declared)) != variables:
        raise ValueError
    undefined = False
    rows = []
    for clause in clauses:
        sides = re.fullmatch(r"([^<>=]+)(<=|>=|=|<|>)([^<>=]+)", clause)
        if not sides or (sides[2] != "=" and len(clauses) > 1):
            raise ValueError
        left, lhs_undefined = _expression(sides[1], variables)
        right, rhs_undefined = _expression(sides[3], variables)
        undefined |= lhs_undefined or rhs_undefined
        coefficients = [a - b for a, b in zip(left[:-1], right[:-1], strict=True)]
        rows.append(bounded([*coefficients, right[-1] - left[-1]]))
    if undefined:
        raise ZeroDivisionError
    if sides[2] != "=":
        return "linear_inequality", _inequality(rows[0], variables[0], sides[2])
    method = "linear_equation" if len(rows) == 1 else "linear_system"
    return method, _system(rows, variables)
