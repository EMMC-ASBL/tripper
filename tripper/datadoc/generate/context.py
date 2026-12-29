"""Generate a JSON-LD context for documentation tables from a profile."""

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from tripper.datadoc.profile import Profile


def generate_context(profile: "Profile", indent: int = 2) -> str:
    """Return a JSON-LD context document for `profile`.

    The context has the prefixes of the profile and one term for each
    header with a `mapsTo` field.  See
    [`Profile.get_context()`][tripper.datadoc.profile.Profile.get_context].

    The context is generated from the profile when needed.  It is not
    meant to be published alongside the profile, since the profile is
    the single source of truth.

    Arguments:
        profile: The profile.
        indent: Indentation of the returned JSON.

    Returns:
        A JSON string with a single `@context` key.
    """
    return (
        json.dumps(
            {"@context": profile.get_context()},
            indent=indent,
            ensure_ascii=False,
        )
        + "\n"
    )
