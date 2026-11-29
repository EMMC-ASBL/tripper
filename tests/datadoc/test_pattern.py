"""Test the pattern module."""

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc

from tripper.datadoc.errors import PatternError
from tripper.datadoc.pattern import match_pattern, pattern_to_regex


@pytest.mark.parametrize(
    "pattern,value,expected",
    [
        # Special characters
        ("###", "123", True),
        ("###", "12a", False),
        ("@@", "aZ", True),
        ("@@", "a1", False),
        ("a?c", "abc", True),
        ("a?c", "a\nc", True),
        ("a?c", "ac", False),
        ("a*c", "ac", True),
        ("a*c", "abbbc", True),
        ("a*c", "abd", False),
        # Alternatives
        ("abc|def", "def", True),
        ("abc|def", "abcdef", False),
        ("*.csv|*.xlsx", "data.xlsx", True),
        ("*.csv|*.xlsx", "data.json", False),
        # Spaces around | are significant
        ("abc | def", "def", False),
        ("abc | def", " def", True),
        # The whole value must match
        ("##", "123", False),
        ("##", "x12", False),
        # Case-sensitive
        ("abc", "ABC", False),
        # Escapes
        (r"\#", "#", True),
        (r"\#", "1", False),
        (r"a\*", "a*", True),
        (r"a\*", "ab", False),
        (r"a\|b", "a|b", True),
        (r"a\\b", "a\\b", True),
        # Regex special characters are literal
        ("a.b", "a.b", True),
        ("a.b", "axb", False),
        ("(a)+[b]", "(a)+[b]", True),
        ("^$", "^$", True),
        # Examples from the issue
        (
            "https://orcid.org/####-####-####-###?|orcid:####-####-####-###?",
            "https://orcid.org/0000-0002-1825-009X",
            True,
        ),
        (
            "https://orcid.org/####-####-####-###?|orcid:####-####-####-###?",
            "orcid:0000-0002-1825-0097",
            True,
        ),
        (
            "https://orcid.org/####-####-####-###?|orcid:####-####-####-###?",
            "0000-0002-1825-0097",
            False,
        ),
        ("####-##-##", "2026-11-28", True),
        ("####-##-##", "2026-1-28", False),
        ("10.*/*", "10.1000/xyz123", True),
        ("10.*/*", "11.1000/xyz123", False),
    ],
)
def test_match_pattern(pattern, value, expected):
    """Test match_pattern()."""
    assert match_pattern(pattern, value) is expected


def test_pattern_to_regex():
    """Test pattern_to_regex()."""
    assert pattern_to_regex("#@?*") == "(?:[0-9][a-zA-Z]..*)"
    assert pattern_to_regex("a|b") == "(?:a|b)"
    assert pattern_to_regex(r"\#") == r"(?:\#)"


def test_invalid_pattern():
    """Test that a trailing backslash is an error."""
    with pytest.raises(PatternError):
        pattern_to_regex("abc\\")
    with pytest.raises(PatternError):
        match_pattern("abc\\", "abc")
