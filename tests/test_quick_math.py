"""Lumi's calculator (modules/quick_math.py), its router rule and the calculate agent tool."""
import pytest

from modules import agent_tools, quick_math, router
from modules.quick_math import MathError, evaluate, solve


@pytest.mark.parametrize("text, expr, value", [
    ("Hey what is 9^9?", "9^9", "387,420,489"),
    ("SteveJaman: Hey what is 9^9?", "9^9", "387,420,489"),
    ("what's 17*23", "17*23", "391"),
    ("Lumi what is 7 divided by 3", "7 divided by 3", "2.3333333333"),
    ("what is the square root of 144", "square root of 144", "12"),
    ("20% of 350?", "20% of 350", "70"),
    ("what is 10!?", "10!", "3,628,800"),
    ("what is 2+2!", "2+2", "4"),
    ("what is 1,000 / 8", "1,000 / 8", "125"),
    ("How much is 12.5 times 4?", "12.5 times 4", "50"),
    ("what is 3 x 4", "3 x 4", "12"),
])
def test_solves_arithmetic_questions(text, expr, value):
    assert solve(text) == quick_math.MathAnswer(expr, value)


@pytest.mark.parametrize("text", [
    "hi lumi", "what is love", "what year is it", "what is 2+2 and why",
    "what is 10/0", "9^99999", "what is __import__('os')", "open('x').read()", "",
])
def test_leaves_everything_else_alone(text):
    assert solve(text) is None


def test_big_numbers_are_exact_or_refused():
    assert evaluate("2**200").endswith("(61 digits)")
    assert evaluate("2**64") == "18,446,744,073,709,551,616"
    with pytest.raises(MathError):
        evaluate("10**5000")
    with pytest.raises(MathError):
        evaluate("factorial(100000)")


def test_never_runs_code():
    for bad in ("__import__('os').system('x')", "(1).__class__", "[1,2]", "lambda: 1", "a.b"):
        with pytest.raises(MathError):
            evaluate(bad)


def test_block_tells_the_model_the_answer():
    block = solve("what is 9^9").block()
    assert "9^9 = 387,420,489" in block and "EXACT MATH" in block


def test_router_sends_math_to_casual_without_the_classifier():
    assert router.by_pattern("Hey what is 9^9?") == "CASUAL"


def test_calculate_tool():
    names = [s["function"]["name"] for s in agent_tools.TOOL_SCHEMAS]
    assert "calculate" in names
    assert "calculate" not in agent_tools.CONFIRM_REQUIRED_TOOLS
    assert agent_tools.execute_tool("calculate", {"expression": "9^9"}) == "9^9 = 387,420,489"
    assert agent_tools.execute_tool("calculate", {"expression": "rm -rf /"}).startswith("Error:")


def test_sums_the_way_people_say_them():
    from modules import quick_math, router
    for said, value in (("Okay, well, tell me, what's 5 plus 5?", "10"), ("Yeah, and what's five factorial?", "120"), ("Lux, what's ten minus three?", "7")):
        assert quick_math.solve(said).value == value and router.by_pattern(said) == "CASUAL"
    for said in ("what's one more thing you like?", "one of my friends plus two others came", "I have two cats and one dog"):
        assert quick_math.solve(said) is None
