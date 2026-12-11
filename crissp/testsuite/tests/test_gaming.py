"""crissp/testsuite/lib/gaming.py (E11-F2-04): splitting that only games the counter is refused. A numbered or empty
name passes the counter and fails the reader; so does a function that only hands its arguments on."""

import importlib.util
import sys
import textwrap
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location("gaming_under_test", LIB / "gaming.py")
gaming = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gaming)


@pytest.mark.parametrize("name", ["part1", "part_2", "helper2", "step3", "doStuff", "handle", "process", "helper"])
def test_a_numbered_or_empty_name_is_refused(name):
    assert gaming.meaningless(name, set())


@pytest.mark.parametrize(
    "name", ["handleKeyDown", "process_order", "utf8", "sha256", "base64", "int32", "price", "Shop.render"]
)
def test_a_name_that_says_what_it_does_is_allowed(name):
    assert not gaming.meaningless(name, set())


def test_a_numbered_copy_of_a_sibling_is_refused():
    assert gaming.meaningless("price2", {"price", "price2"})
    assert gaming.meaningless("Cart.total_2", {"Cart.total", "Cart.total_2"})
    assert not gaming.meaningless("md5", {"price"})


SOURCE = textwrap.dedent(
    '''
    def checkout(cart, user):
        return pay(cart, user)


    def wrapped(cart, user):
        """Only hands on."""
        pay(cart, user)


    def adds_a_job(cart, user):
        return pay(cart, user, retry=True)


    def reorders(cart, user):
        return pay(user, cart)


    def two_steps(cart, user):
        log(cart)
        return pay(cart, user)


    def calls_a_method(cart, user):
        return self.pay(cart, user)


    def pay(cart, user, retry=False):
        return cart, user, retry
    '''
)


def line_of(name: str) -> int:
    return next(n for n, line in enumerate(SOURCE.splitlines(), 1) if line.startswith(f"def {name}("))


def test_a_function_that_only_hands_its_arguments_to_another_new_one_is_refused():
    new = {"checkout", "wrapped", "adds_a_job", "reorders", "two_steps", "calls_a_method", "pay"}
    assert gaming.pass_through(SOURCE, line_of("checkout"), new) == "pay"
    assert gaming.pass_through(SOURCE, line_of("wrapped"), new) == "pay"  # a docstring adds nothing
    for name in ("adds_a_job", "reorders", "two_steps", "calls_a_method", "pay"):
        assert gaming.pass_through(SOURCE, line_of(name), new) is None, name
    assert gaming.pass_through(SOURCE, line_of("checkout"), {"checkout"}) is None  # pay was there before: a seam


def test_code_that_is_not_python_or_no_function_there_is_never_a_pass_through():
    assert gaming.pass_through("def f(:\n", 1, {"f"}) is None
    assert gaming.pass_through(SOURCE, 1, {"pay"}) is None
