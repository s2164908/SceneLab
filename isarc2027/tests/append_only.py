"""Reproduction tests and append-only registration files (A33, PM).

An exporter that pins an append-only file (a registration's DEVIATIONS) by its prefix records the whole file's sha256 at
export time (``sha256_at_export`` or the like).  That value is a record of the moment of the export: when the file is
appended to later (a new D entry), a re-export of the real cold store gets another value and nothing else changes, so a
test that compares the re-export byte for byte with the committed import fails although the import is right.

The fix is in the test, not in the data: the committed value must be the pinned prefix's sha256 (the file as it was at
export) or the live file's, and it is then taken from the committed file before the remaining bytes are compared, so
every other byte must still reproduce.
"""

from __future__ import annotations


def reproduced_with_recorded_sha(reexport: bytes, committed_at_export: str, live_sha256: str,
                                 pinned_prefix_sha256: str) -> bytes:
    """``reexport`` (a re-export's bytes, which carry ``live_sha256``, the whole live file's sha256) with the value
    the committed import recorded put in its place.

    ``committed_at_export`` must be ``pinned_prefix_sha256`` (the file as it was when the import was made) or
    ``live_sha256`` (the file not appended since); any other value is an edit of the committed import and raises
    ``AssertionError``.  Nothing but that value is changed."""
    assert committed_at_export in {pinned_prefix_sha256, live_sha256}, (
        "the committed sha256 at export is neither the pinned prefix's nor the live file's")
    return reexport.replace(live_sha256.encode(), committed_at_export.encode())
