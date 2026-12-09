"""Compact snapshots of the store's little-endian float32 memory vectors."""

import sys
from array import array
from collections.abc import Sequence
from typing import cast

import aiosqlite

type VectorRows = dict[str, Sequence[float]]


def compact_vector(blob: bytes) -> Sequence[float]:
    """A read-only view over four bytes per component, not a tuple of Python floats."""
    if sys.byteorder == "little":
        # The type of a memoryview's items depends on its format; here 'f' makes them floats.
        return cast(Sequence[float], memoryview(blob).cast("f"))
    values = array("f")
    values.frombytes(blob)
    values.byteswap()
    return cast(Sequence[float], memoryview(values).toreadonly())


def compact_vectors(rows: Sequence[aiosqlite.Row]) -> VectorRows:
    return {str(row["id"]): compact_vector(bytes(row["vec"])) for row in rows}
