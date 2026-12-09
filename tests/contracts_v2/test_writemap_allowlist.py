"""The pointer allowlist the roles are told (03 §7.4) agrees with what the write maps enforce."""

from __future__ import annotations

from scenelab.contracts.v2.writemap import (
    ALLOWLIST,
    WRITE_MAPS,
    WriteClass,
    classify_pointer,
    pointer_allowlist,
)


def test_every_listed_prefix_is_written_by_its_own_class() -> None:
    assert set(ALLOWLIST) == set(WriteClass)
    for cls, prefixes in ALLOWLIST.items():
        for prefix in prefixes:
            tokens = ["x_01" if t == "{id}" else t for t in prefix.strip("/").split("/")]
            assert cls in classify_pointer(tokens), prefix


def test_study_1_roles_hold_every_class_and_get_every_prefix() -> None:
    held = WRITE_MAPS["all"].roles["all"]
    listed = pointer_allowlist(held)
    assert set(held) == set(WriteClass)
    assert listed == [p for cls in WriteClass for p in ALLOWLIST[cls]]
    assert pointer_allowlist([WriteClass.CAMERA]) == ["/presentation_camera"]
