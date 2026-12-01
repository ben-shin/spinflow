"""Experimental NMR processing with explicit scientific contracts."""
from .errors import NMRNextError

__version__ = "0.4.0b2"
__all__ = ["Axis", "Dataset", "NMRNextError"]


def __getattr__(name):
    if name in ("Axis", "Dataset"):
        from .model import Axis, Dataset
        globals().update(Axis=Axis, Dataset=Dataset)
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | {"Axis", "Dataset"})
