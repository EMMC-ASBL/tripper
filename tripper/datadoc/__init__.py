"""Tripper subpackage for documenting datasets."""

from .context import Context, get_context
from .dataaccess import load, save
from .dataset import (  # deprecated
    acquire,
    delete,
    delete_iri,
    get_jsonld_context,
    get_partial_pipeline,
    get_prefixes,
    load_dict,
    read_datadoc,
    save_datadoc,
    save_dict,
    search,
    search_iris,
    store,
    told,
    validate,
)
from .keywords import Keywords, get_keywords
from .prefixes import load_prefixes, save_prefixes
from .profile import Profile
from .tabledoc import TableDoc
