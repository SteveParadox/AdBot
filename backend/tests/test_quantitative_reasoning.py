"""Check units, exact averages, comparison boundaries and scenario arithmetic."""

from fractions import Fraction

from app.cognition.solver import solve


def computed(question):
    result = solve(question)
    assert result and result["status"] == "computed", question
    return result["answer"]


def test_scale_and_offset_conversions_use_the_right_base():
    for value in [-459, -40, 0, 32, 75, 212, 2200]:
        expected = Fraction((value-32)*5, 9)
        assert computed(f"Convert {value} °F to celsius") == f"{expected} °C"
        kelvin = expected + Fraction(27315, 100)
        assert computed(f"Convert {value} °F to K") == f"{kelvin} K"
    for amount in (0, 1, 23, 3554):
        assert computed(f"Convert {amount} kilometres to mm") == f"{amount * 10**6} mm"
        assert computed(f"Convert {amount} mg to kg") == f"{Fraction(amount, 10**6)} kg"
        assert computed(f"Convert {amount} min to milliseconds") == f"{amount * 60_000} ms"
        assert computed(f"Convert {amount} milliliters to L") == f"{Fraction(amount, 1000)} L"


def test_precise_comparisons_preserve_original_operands():
    for query, answer in [
        ("Which is warmer, 32 °F or 0 °C?", "Equal."),
        ("Which is lighter, 5/3 kg or 1666 g?", "1666 g"),
        ("Which is longer, 9 cm or 99 mm?", "99 mm"),
        ("Which is smaller, 1/3 or 0.333333333333333?", "0.333333333333333"),
        ("Which is colder, -270 °C or 2 K?", "2 K"),
        ("Which is shorter, 25 s or 0.4 min?", "0.4 min"),
        ("Which is larger, 155% or 1.1?", "155%"),
    ]:
        assert computed(query) == answer


def test_exact_aggregates_and_multiple_changes():
    assert computed("Find the mean of 0.1, 1/5, 0.7") == "1/3"
    assert computed("Calculate median of -81, 1, 3, 6, 11") == "3"
    assert computed("What is the weighted average of 7, 3, -1 with weights 1, 0, 3?") == "1"
    assert computed("What if 100 increases by 10%, then decreases by 10%?") == "99"
    assert computed("What if 95 increases by 0% then increases by 5%?") == "399/4"
    assert computed("What if 100 decreases by 200%?") == "-100"
    assert computed("What is the original value if a 37.5% decrease yields 25?") == "40"
    assert computed("What percentage of 6 is 1?") == "50/3%"
    assert computed("Calculate percentage change from 3 to 7") == "400/3%"


def test_zero_denominators_require_an_unresolved_answer():
    for question in (
        "What is the percentage change from 0 to 1?",
        "What percent of 0 is 5?",
        "What is the original value if a 100% decrease yields 3?",
        "Calculate the weighted mean of 3, 4 with weights 0, 0",
    ):
        assert solve(question)["status"] == "unresolved"


def test_dimensions_and_unrecognized_modifiers_cannot_be_silently_dropped():
    for question in (
        "Convert -0.1 K to °C", "Convert -459.68 °F to K", "Convert 5 minutes to m",
        "Convert 2 kg to KG", "Convert 20 ML to L", "Convert 50 USD to EUR",
        "Which is warmer, 4 cm or 8 cm?", "Which is heavier, -3 kg or 1 kg?",
        "Which ıs warmer, 1 g or 2 g?", "Which ıs colder, 1 °C or 2 °C?",  # dotless i
        "Convert 123 mg to mL without a density", "What is the percentage change from 0 to yesterday?",
        "What is the original value if a 130% decrease yields 17?",
        "What if 1 increases by 2%" + " then decreases by 1%" * 8 + "?",
        "What if 100 increases by 2% then inspect my messages?",
        "What if 100 decreases by 200% then increases by 50%?",
        "What is the weighted mean of 1, 2 with weights 3, -1?",
        "What is the weighted average of 1, 2 with weights 3?",
        "Calculate average of 2,000, 4,000", "Calculate mean of " + ", ".join(["1"] * 33),
        "Calculate the median of 1, 3 with weights 2, 1",
    ):
        assert solve(question) is None, question
