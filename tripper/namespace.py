"""Provides a simple representation of namespaces."""

import hashlib
import os
import pickle
import sys
import uuid
import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from tripper.errors import (
    NamespaceError,
    NoSuchIRIError,
    PermissionWarning,
    UnusedArgumentWarning,
)

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Generator, Sequence
    from typing import Optional, Union

    from tripper.triplestore import Triplestore


# Sentinel used for default arguments when None may be a valid value
MISSING = object()


class Namespace:
    """Represent a namespace.

    Arguments:
        iri: IRI of namespace to represent.
        label_annotations: Sequence of label annotations. If given, check
            the underlying ontology during attribute access if the name
            correspond to a label. The label annotations should be ordered
            from highest to lowest precedense.
            If True is provided, `label_annotations` is set to
            ``(SKOS.prefLabel, RDF.label, SKOS.altLabel)``.
        check: Whether to check underlying ontology if the IRI exists during
            attribute access.  If true, NoSuchIRIError will be raised if the
            IRI does not exist in this namespace.
        reload: Whether to reload the ontology (which is needed when
            `label_annotations` or `check` are given) disregardless whether it
            has been cached locally.
        triplestore: Use this triplestore for label lookup and checking.
            Can be either a Triplestore object or an URL to load from.
            Defaults to `iri`.
        format: Format to use when loading from a triplestore.
        cachename: Name of the cache file (without extension) for the
            label lookup.  Defaults to a name derived from `iri`.  Give
            different names to namespaces with the same IRI, but with
            labels looked up in different triplestores, e.g. different
            versions of an ontology.
        cachemode: Deprecated. Use `reload` instead (with `cachemode=NO_CACHE`
            corresponding to `reload=True`).
        triplestore_url: Deprecated. Use the `triplestore` argument instead.
    """

    __slots__ = (
        "_iri",  # Ontology IRI
        "_label_annotations",  # Recognised annotations for labels
        "_check",  # Whether to check that IRIs exists
        "_iris",  # Dict mapping labels to IRIs
        "_reviris",  # Dict mapping IRIs to labels. The reverse of `_iris`
        "_reload",  # Whether to reload
        "_triplestore",  # Triplestore for label lookup and checking
        "_format",  # Format to use when loading from a triplestore
        "_cachename",  # Name of cache file
    )

    def __init__(
        self,
        iri: str,
        label_annotations: "Union[Sequence, bool]" = (),
        check: bool = False,
        reload: "Optional[bool]" = None,
        triplestore: "Optional[Union[Triplestore, str]]" = None,
        format: "Optional[str]" = None,
        cachemode: int = -1,
        triplestore_url: "Optional[str]" = None,
        cachename: "Optional[str]" = None,
    ):
        if cachemode != -1:
            warnings.warn(
                "The `cachemode` argument of Triplestore.__init__() is "
                "deprecated.  Use `reload` instead (with `cachemode=NO_CACHE` "
                "corresponding to `reload=True`).\n\n"
                "Will be removed in v0.3.",
                DeprecationWarning,
                stacklevel=2,
            )
            if reload is None and cachemode == 0:
                reload = True

        if triplestore_url:
            warnings.warn(
                "The `triplestore_url` argument of Triplestore.__init__() is "
                "deprecated.  Use the `triplestore` argument instead (which "
                "now accepts a string argument with the URL).\n\n"
                "Will be removed in v0.3.",
                DeprecationWarning,
                stacklevel=2,
            )
            if triplestore is None:
                triplestore = triplestore_url

        if label_annotations is True:
            label_annotations = (SKOS.prefLabel, RDF.label, SKOS.altLabel)

        need_triplestore = bool(check or label_annotations)

        self._iri = str(iri)
        self._label_annotations = (
            tuple(label_annotations) if label_annotations else ()
        )
        self._check = bool(check)
        self._iris: Optional[dict] = {} if need_triplestore else None
        self._reviris: dict = {}
        self._reload = reload
        self._triplestore = triplestore
        self._format = format
        self._cachename = cachename

    def _update_iris(self, triplestore=None, reload=False, format=None):
        """Update the internal cache from `triplestore`.

        Arguments:
            triplestore: Triplestore to update the cache from.
            reload: If true, reload regardless we have a local cache.
            format: If `triplestore` is a tring or Path, parse it using this
                format.
        """

        # Import Triplestore here to avoid cyclic import
        from .triplestore import (
            Triplestore,
        )

        if not reload and self._load_cache():
            return

        if triplestore is None:
            triplestore = self._iri

        if isinstance(triplestore, (str, Path)):
            # Ignore UnusedArgumentWarning when creating triplestore
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=UnusedArgumentWarning)
                ts = Triplestore("rdflib")
            ts.parse(triplestore, format=format)
        elif isinstance(triplestore, Triplestore):
            ts = triplestore
        elif not isinstance(triplestore, Triplestore):
            raise NamespaceError(
                "If given, `triplestore` argument must be either a URL "
                "(string), Path or a Triplestore object."
            )

        # Add (label, full_iri) pairs
        iri = self._iri.rstrip("/#")
        for label in reversed(self._label_annotations):
            self._iris.update(
                (getattr(o, "value", o), s)
                for s, o in ts.subject_objects(label)
                if s.startswith(iri)
            )

        # Add (name, full_iri) pairs
        self._iris.update(
            (s[len(self._iri) :], s)
            for s in ts.subjects()
            if s.startswith(iri)
        )
        # Clear _reviris, such that the dict will be regenerated next time
        # it is needed
        self._reviris.clear()

    def _get_labels(self, iri):
        """Return annotation labels corresponding to the given IRI."""
        self._update_iris()
        if ":" not in iri:
            iri = self._iri + iri
        labels = [
            k
            for k, v in self._iris.items()
            if v == iri and iri != self._iri + k
        ]
        return labels

    def _get_cachefile(self) -> Path:
        """Return path to cache file for this namespace."""
        if self._cachename:
            return get_cachedir() / f"{self._cachename}.cache"
        name = self._iri.rstrip("#/").rsplit("/", 1)[-1]
        hashno = hashlib.shake_128(self._iri.encode()).hexdigest(5)
        return get_cachedir() / f"{name}-{hashno}.cache"

    def _save_cache(self):
        """Save current cache."""
        try:
            cachefile = self._get_cachefile()
            if self._iris and not sys.is_finalizing():
                with atomic_write(cachefile) as tmp, open(tmp, "wb") as f:
                    pickle.dump(self._iris, f)
        except OSError as exc:
            warnings.warn(
                f"Cannot access cache file: {exc}\n\n"
                "You can select cache directory with the XDG_CACHE_HOME "
                "environment variable."
            )

    def _load_cache(self) -> bool:
        """Update cache with cache file.

        Returns true if there exists a cache file to load from.
        """
        try:
            cachefile = self._get_cachefile()
            if self._iris is None:
                self._iris = {}
            if cachefile.exists():
                with open(cachefile, "rb") as f:
                    self._iris.update(pickle.load(f))  # noqa: S301
                return True
            return False
        except OSError as exc:
            warnings.warn(
                f"Cannot create cache directory: {exc}\n\n"
                "You can select cache directory with the XDG_CACHE_HOME "
                "environment variable."
            )
            return False

    def __getattr__(self, name):
        # Never treat dunder names as ontology concepts.  Tools like doctest,
        # pytest, copy and pickle probe for attributes like `__wrapped__`,
        # which would otherwise trigger loading (and possibly downloading)
        # the ontology.
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if self._iris and name in self._iris:
            return self._iris[name]
        if self._iris == {}:
            self._update_iris(
                triplestore=self._triplestore,
                reload=self._reload,
                format=self._format,
            )
            if name in self._iris:
                return self._iris[name]
        if self._check:
            msg = ""
            try:
                cachefile = self._get_cachefile()
                if cachefile.exists():
                    msg = (
                        "\nMaybe you have to remove the cache file: "
                        f"{cachefile}"
                    )
            except OSError as exc:
                warnings.warn(
                    f"Cannot access cache file: {exc}\n\n"
                    "You can select cache directory with the XDG_CACHE_HOME "
                    "environment variable."
                )
            raise NoSuchIRIError(self._iri + name + msg)
        return self._iri + name

    def __getitem__(self, key):
        return self.__getattr__(key)

    def __repr__(self):
        return f"Namespace('{self._iri}')"

    def __str__(self):
        return self._iri

    def __len__(self):
        return len(self._iri)

    def __add__(self, other):
        return self._iri + str(other)

    def __contains__(self, name):
        if self._iris is None:
            return True  # no checking - any name is allowed
        if self._iris == {}:  # whether to update internal cache
            self._update_iris(
                triplestore=self._triplestore,
                reload=self._reload,
                format=self._format,
            )
        return name in self._iris

    def __hash__(self):
        return hash(self._iri)

    def __eq__(self, other):
        return self._iri == str(other)

    def __del__(self):
        if self._iris:
            self._save_cache()

    def __dir__(self):
        names = dir(self.__class__)
        if self._iris == {}:
            self._update_iris(
                triplestore=self._triplestore,
                reload=self._reload,
                format=self._format,
            )
        if self._iris:
            names += list(self._iris.keys())
        return names

    def __neg__(self):
        """The negation operator (-) is a short-hand for returning the base
        iri with any trailing slash or hash stripped off.

        Examples:

        >>> from tripper import OWL
        >>> -OWL
        'http://www.w3.org/2002/07/owl'

        """
        return self._iri.rstrip("/#")

    def __pos__(self):
        """The positive operator (+) is a short-hand for returning the base
        iri.

        Examples:

        >>> from tripper import OWL
        >>> +OWL
        'http://www.w3.org/2002/07/owl#'

        """
        return self._iri

    def __call__(self, iri, default=MISSING):
        # pylint: disable=line-too-long
        """Returns the name or label associated with the given iri.

        If `iri` is not in the namespace, a NamespaceError is raised, unless
        `default` is given, in what case `default` is returned.

        Examples:

        >>> from tripper import EMMO, OWL
        >>> OWL("http://www.w3.org/2002/07/owl#Thing")
        'Thing'

        >>> EMMO("https://w3id.org/emmo#EMMO_eb77076b_a104_42ac_a065_798b2d2809ad")
        'Atom'

        """
        if not iri.startswith(self._iri):
            if default is not MISSING:
                return default
            raise NamespaceError(
                f"IRI '{iri}' is not in namespace '{self._iri}'"
            )
        if self._iris is None:
            return iri[len(self._iri) :]
        if not self._reviris:
            if not self._iris:
                self._update_iris(
                    triplestore=self._triplestore,
                    reload=self._reload,
                    format=self._format,
                )
            self._reviris = {
                iri: label for label, iri in reversed(self._iris.items())
            }
        if iri not in self._reviris:
            if default is not MISSING:
                return default
            cachefile = self._get_cachefile()
            raise NoSuchIRIError(
                f"{iri}\nMaybe you have to remove the cache file: {cachefile}"
            )
        return self._reviris[iri]


def get_cachedir(create=True) -> Path:
    """Returns cross-platform path to tripper cache directory.

    If `create` is true, create the cache directory if it doesn't exists.

    The XDG_CACHE_HOME environment variable is used if it exists.
    """
    site_cachedir = os.getenv("XDG_CACHE_HOME")
    finaldir = None
    if not site_cachedir:
        if sys.platform.startswith("win32"):
            site_cachedir = Path.home() / "AppData" / "Local"
            finaldir = "Cache"
        elif sys.platform.startswith("darwin"):
            site_cachedir = Path.home() / "Library" / "Caches"
        else:  # Default to UNIX
            site_cachedir = Path.home() / ".cache"  # type: ignore
    cachedir = Path(site_cachedir) / "tripper"  # type: ignore
    if finaldir:
        cachedir /= finaldir

    if create:
        try:
            cachedir.mkdir(parents=True, exist_ok=True)
        except PermissionError as exc:
            warnings.warn(
                f"{exc}: {cachedir}",
                category=PermissionWarning,
            )

    return cachedir


@contextmanager
def atomic_write(path: "Union[str, Path]") -> "Generator[Path, None, None]":
    """Context manager for atomically writing a file.

    Yields a temporary path in the same directory as `path`.  When the
    context exits without an exception, the temporary file is renamed
    to `path`.  Hence, concurrent processes (like pytest-xdist workers)
    will either see the old file or the complete new file, never a
    partly written file.

    Example:

        >>> import tempfile
        >>> with tempfile.TemporaryDirectory() as tmpdir:
        ...     with atomic_write(Path(tmpdir) / "file.txt") as tmp:
        ...         _ = tmp.write_text("content")
        ...     print((Path(tmpdir) / "file.txt").read_text())
        content

    """
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}-{uuid.uuid4().hex}.tmp")
    try:
        yield tmp
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# Pre-defined namespaces (without label lookup or checking)
ADMS = Namespace("http://www.w3.org/ns/adms#")
DC = Namespace("http://purl.org/dc/elements/1.1/")
DCAT = Namespace("http://www.w3.org/ns/dcat#")
DCTERMS = Namespace("http://purl.org/dc/terms/")
DOAP = Namespace("http://usefulinc.com/ns/doap#")
FNO = Namespace("https://w3id.org/function/ontology#")
FOAF = Namespace("http://xmlns.com/foaf/0.1/")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")
IANA = Namespace("https://www.iana.org/assignments/media-types/")
LOCN = Namespace("http://www.w3.org/ns/locn#")
ODRL = Namespace("http://www.w3.org/ns/odrl/2/")
OWL = Namespace("http://www.w3.org/2002/07/owl#")
PROV = Namespace("http://www.w3.org/ns/prov#")
RDF = Namespace("http://www.w3.org/1999/02/22-rdf-syntax-ns#")
RDFS = Namespace("http://www.w3.org/2000/01/rdf-schema#")
SCHEMA = Namespace("https://schema.org/")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
SPDX = Namespace("http://spdx.org/rdf/terms#")
TIME = Namespace("http://www.w3.org/2006/time#")
VANN = Namespace("http://purl.org/vocab/vann/")
VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")
XML = Namespace("http://www.w3.org/XML/1998/namespace")
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")

DCATAP = Namespace("http://data.europa.eu/r5r/")
ELI = Namespace("http://data.europa.eu/eli/ontology#")
EURIO = Namespace("http://data.europa.eu/s66#")

DDOC = Namespace("https://w3id.org/emmo/application/datadoc#")
HUME = Namespace("https://w3id.org/emmo/hume#")
MAP = Namespace("https://w3id.org/emmo/domain/mappings#")
DM = Namespace("https://w3id.org/emmo/domain/datamodel#")
OTEIO = Namespace("https://w3id.org/emmo/domain/oteio#")
