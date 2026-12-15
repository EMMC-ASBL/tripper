"""Simple patterns for validating cell values in documentation tables.

A pattern is a user-friendly alternative to a regular expression.  The
whole value must match the pattern.  The following characters are special:

- `#` matches one digit (0-9)
- `@` matches one letter (a-z, A-Z)
- `?` matches any single character
- `*` matches any sequence of characters, including none
- `[...]` matches one character in the set, e.g. `[0-9X]`.  A hyphen
  between two characters gives a range.  `[!...]` matches one
  character *not* in the set.  To include `]` in the set, put it
  first, e.g. `[]x]`.  Other special characters are literal inside
  a set.
- `(...)` groups part of a pattern, typically to give alternatives for
  that part, e.g. `*.(csv|xlsx)`.  Groups may be nested.  An empty
  alternative makes the group optional, e.g. `(+|)##`.
- `|` separates alternatives.  Inside parentheses it applies to the
  group, otherwise to the whole value.

All other characters match themselves.  Put a backslash in front of a
special character to match it literally (e.g. `\\#` or `\\(`).  Matching
is case-sensitive and spaces are significant.

Example:

```python
>>> match_pattern("####-##-##", "2026-11-28")
True
>>> match_pattern("*.(csv|xlsx)", "data.json")
False
>>> match_pattern("(+|)##", "+42")
True
>>> match_pattern("####-####-####-###[0-9X]", "0000-0002-1825-009X")
True

```
"""

import re
from functools import lru_cache

from tripper.datadoc.errors import PatternError

_SPECIAL = {
    "#": "[0-9]",
    "@": "[a-zA-Z]",
    "?": ".",
    "*": ".*",
    "|": "|",
}


@lru_cache(maxsize=256)
def pattern_to_regex(pattern: str) -> str:
    """Translate `pattern` to an equivalent regular expression.

    The returned regular expression is intended to be used with
    `re.fullmatch()`.

    Arguments:
        pattern: The pattern to translate.

    Returns:
        A regular expression string.

    Raises:
        PatternError: If `pattern` ends with an unescaped backslash,
            has an unclosed `[`, an invalid range in a set or unbalanced
            parentheses.

    Example:

    ```python
    >>> pattern_to_regex("##-@?")
    '(?:[0-9][0-9]\\\\-[a-zA-Z].)'

    ```
    """
    parts = []
    depth = 0  # nesting level of groups
    i, n = 0, len(pattern)
    while i < n:
        c = pattern[i]
        if c == "\\":
            if i + 1 >= n:
                raise PatternError(
                    f"pattern ends with an unescaped backslash: {pattern!r}"
                )
            parts.append(re.escape(pattern[i + 1]))
            i += 2
        elif c == "[":
            regex, i = _parse_set(pattern, i)
            parts.append(regex)
        elif c == "(":
            parts.append("(?:")
            depth += 1
            i += 1
        elif c == ")":
            if not depth:
                raise PatternError(f"unmatched ')' in pattern: {pattern!r}")
            parts.append(")")
            depth -= 1
            i += 1
        else:
            parts.append(_SPECIAL.get(c, re.escape(c)))
            i += 1
    if depth:
        raise PatternError(f"unclosed '(' in pattern: {pattern!r}")
    return f"(?:{''.join(parts)})"


def _parse_set(pattern: str, start: int) -> "tuple[str, int]":
    """Translate the set starting with `[` at index `start` in `pattern`.

    Returns:
        A tuple with the regex character class and the index after
        the closing `]`.
    """
    i, n = start + 1, len(pattern)
    negate = i < n and pattern[i] == "!"
    if negate:
        i += 1
    chars: list = []  # items are single characters or "-" for a range
    first = True
    while i < n and (first or pattern[i] != "]"):
        c = pattern[i]
        if c == "\\" and i + 1 < n:
            chars.append(re.escape(pattern[i + 1]))
            i += 2
        else:
            # A hyphen between two characters denotes a range
            is_range = (
                c == "-" and chars and i + 1 < n and pattern[i + 1] != "]"
            )
            chars.append("-" if is_range else re.escape(c))
            i += 1
        first = False
    if i >= n:
        raise PatternError(f"unclosed '[' in pattern: {pattern!r}")
    regex = f"[{'^' if negate else ''}{''.join(chars)}]"
    try:
        re.compile(regex)
    except re.error as exc:
        raise PatternError(
            f"invalid set {pattern[start : i + 1]!r} in pattern "
            f"{pattern!r}: {exc}"
        ) from exc
    return regex, i + 1


@lru_cache(maxsize=256)
def _compile(pattern: str) -> "re.Pattern":
    """Return a compiled regular expression for `pattern`."""
    return re.compile(pattern_to_regex(pattern), re.DOTALL)


def match_pattern(pattern: str, value: str) -> bool:
    """Return whether the whole of `value` matches `pattern`.

    Arguments:
        pattern: The pattern to match against.
        value: The value to check.

    Returns:
        True if `value` matches `pattern`, otherwise false.

    Raises:
        PatternError: If `pattern` is invalid.
    """
    return bool(_compile(pattern).fullmatch(value))
