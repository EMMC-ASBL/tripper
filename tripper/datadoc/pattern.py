"""Simple patterns for validating cell values in documentation tables.

A pattern is a user-friendly alternative to a regular expression.  The
whole value must match the pattern.  The following characters are special:

- `#` matches one digit (0-9)
- `@` matches one letter (a-z, A-Z)
- `?` matches any single character
- `*` matches any sequence of characters, including none
- `|` separates alternative patterns

All other characters match themselves.  Put a backslash in front of a
special character to match it literally (e.g. `\\#`).  Matching is
case-sensitive and spaces are significant.

Example:

```python
>>> match_pattern("####-##-##", "2026-11-28")
True
>>> match_pattern("*.csv|*.xlsx", "data.json")
False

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
        PatternError: If `pattern` ends with an unescaped backslash.

    Example:

    ```python
    >>> pattern_to_regex("##-@?")
    '(?:[0-9][0-9]\\\\-[a-zA-Z].)'

    ```
    """
    parts = []
    escaped = False
    for c in pattern:
        if escaped:
            parts.append(re.escape(c))
            escaped = False
        elif c == "\\":
            escaped = True
        elif c in _SPECIAL:
            parts.append(_SPECIAL[c])
        else:
            parts.append(re.escape(c))
    if escaped:
        raise PatternError(
            f"pattern ends with an unescaped backslash: {pattern!r}"
        )
    return f"(?:{''.join(parts)})"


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
