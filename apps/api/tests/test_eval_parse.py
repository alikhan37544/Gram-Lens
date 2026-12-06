"""Gold-eval CSV parsing edge cases."""

from __future__ import annotations

import pytest

from scripts.eval_gold import EvalError, parse_number


def test_decimal_comma_is_not_thousands_separator() -> None:
    assert parse_number("1,5", "grams", 2) == 1.5
    assert parse_number("12,5", "grams", 2) == 12.5
    assert parse_number("1,234", "grams", 2) == 1234
    assert parse_number("1,234.5", "grams", 2) == 1234.5


def test_bad_number_still_fails() -> None:
    with pytest.raises(EvalError):
        parse_number("abc", "grams", 2)
