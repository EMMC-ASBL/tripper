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
        ("a+[b]", "a+b", True),
        ("a+b", "aab", False),
        (r"\(a\)+\[b]", "(a)+[b]", True),
        ("^$", "^$", True),
        # Groups
        ("(a)+[b]", "a+b", True),
        ("(a)+[b]", "(a)+b", False),
        ("*.(csv|xlsx)", "data.csv", True),
        ("*.(csv|xlsx)", "data.xlsx", True),
        ("*.(csv|xlsx)", "data.json", False),
        ("*.(csv|xlsx)", "csv", False),
        ("(+|)##", "+42", True),
        ("(+|)##", "42", True),
        ("(+|)##", "-42", False),
        ("()a", "a", True),
        ("a((b|c)d|e)", "abd", True),
        ("a((b|c)d|e)", "ae", True),
        ("a((b|c)d|e)", "ab", False),
        ("[(]a[)]", "(a)", True),
        ("[|]", "|", True),
        # Sets
        ("[abc]", "b", True),
        ("[abc]", "d", False),
        ("[a-c]", "b", True),
        ("[a-c]", "-", False),
        ("[0-9X]", "X", True),
        ("[0-9X]", "Y", False),
        ("[!0-9]", "a", True),
        ("[!0-9]", "5", False),
        ("[]x]", "]", True),
        ("[]x]", "x", True),
        ("[a-]", "-", True),
        ("[-a]", "-", True),
        ("[#@?*|]", "#", True),
        ("[#@?*|]", "1", False),
        ("[!]]", "]", False),
        ("[!]]", "a", True),
        (r"[\]]", "]", True),
        ("[ab][0-9]", "a1", True),
        ("[ab][0-9]", "a", False),
        (r"\[ab]", "[ab]", True),
        ("a]", "a]", True),
        # Examples from the issue
        (r"*\@*.*", "me@example.com", True),
        (r"*\@*.*", "example.com", False),
        ("*.(csv|xlsx)", "table.xlsx", True),
        (
            "(https://orcid.org/|orcid:)####-####-####-###[0-9X]",
            "https://orcid.org/0000-0002-1825-009X",
            True,
        ),
        (
            "(https://orcid.org/|orcid:)####-####-####-###[0-9X]",
            "orcid:0000-0002-1825-0097",
            True,
        ),
        (
            "(https://orcid.org/|orcid:)####-####-####-###[0-9X]",
            "0000-0002-1825-0097",
            False,
        ),
        (
            "https://orcid.org/####-####-####-###[0-9X]",
            "https://orcid.org/0000-0002-1825-009Y",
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
    assert pattern_to_regex("[!0-9X]") == "(?:[^0-9X])"
    assert pattern_to_regex("[a-]") == r"(?:[a\-])"
    assert pattern_to_regex("*.(a|b)") == r"(?:.*\.(?:a|b))"
    assert pattern_to_regex(r"\(") == r"(?:\()"


def test_invalid_pattern():
    """Test invalid patterns."""
    with pytest.raises(PatternError):
        pattern_to_regex("abc\\")
    with pytest.raises(PatternError):
        match_pattern("abc\\", "abc")
    with pytest.raises(PatternError, match="unclosed"):
        pattern_to_regex("[abc")
    with pytest.raises(PatternError, match="unclosed"):
        pattern_to_regex("[]")
    with pytest.raises(PatternError, match="invalid set"):
        pattern_to_regex("[z-a]")
    with pytest.raises(PatternError, match="unclosed '\\('"):
        pattern_to_regex("(a|b")
    with pytest.raises(PatternError, match="unclosed '\\('"):
        pattern_to_regex("((a)")
    with pytest.raises(PatternError, match="unmatched '\\)'"):
        pattern_to_regex("a)")
    with pytest.raises(PatternError, match="unmatched '\\)'"):
        pattern_to_regex("(a))(")
