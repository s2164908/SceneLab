"""Fixtures for the v2 contract tests: the canonical scenes, goals and development catalogues."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import ValidatedChild, validate_patch
from scenelab.contracts.v2.writemap import WRITE_MAPS

V2 = Path(__file__).resolve().parents[2] / "fixtures" / "v2"
FAMILIES = ("apartment", "street_yard")
CATALOGUE_OF = {"apartment": "apartment_dev", "street_yard": "street_yard_dev"}
PARENT_ID = uuid.UUID("0f1e2d3c-4b5a-4968-8776-655443322110")
ROOT_ID = uuid.UUID("11111111-2222-4333-8444-555555555555")


def load(rel: str) -> Any:
    return loads_strict((V2 / rel).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def apt_raw() -> dict[str, Any]:
    return load("scenes/apartment_canonical.json")


@pytest.fixture(scope="session")
def apt(apt_raw: dict[str, Any]) -> SceneSpec:
    return SceneSpec.model_validate(apt_raw)


@pytest.fixture(scope="session")
def apt_cat() -> Catalogue:
    return Catalogue.model_validate(load("catalogues/apartment_dev.json"))


@pytest.fixture(scope="session")
def apt_goal() -> GoalSpec:
    return GoalSpec.model_validate(load("goals/apartment_canonical.json"))


@pytest.fixture(scope="session")
def yard(yard_raw: dict[str, Any]) -> SceneSpec:
    return SceneSpec.model_validate(yard_raw)


@pytest.fixture(scope="session")
def yard_raw() -> dict[str, Any]:
    return load("scenes/street_yard_canonical.json")


@pytest.fixture(scope="session")
def yard_cat() -> Catalogue:
    return Catalogue.model_validate(load("catalogues/street_yard_dev.json"))


@pytest.fixture(scope="session")
def yard_goal() -> GoalSpec:
    return GoalSpec.model_validate(load("goals/street_yard_canonical.json"))


@pytest.fixture()
def apt_doc(apt_raw: dict[str, Any]) -> dict[str, Any]:
    """A fresh mutable copy of the canonical apartment scene."""
    return copy.deepcopy(apt_raw)


def make_patch(*ops: dict[str, Any], events: list[str] | None = None) -> ScenePatch:
    return ScenePatch.model_validate(
        {"parent_id": str(PARENT_ID), "declared_events": events or [], "ops": list(ops)}
    )


Apply = Callable[..., ValidatedChild]


@pytest.fixture()
def apply_apt(apt: SceneSpec, apt_cat: Catalogue, apt_goal: GoalSpec) -> Apply:
    """Validate ops against the canonical apartment as ``role`` of ``org`` (default: all)."""

    def run(
        *ops: dict[str, Any],
        org: str = "all",
        role: str = "all",
        parent: SceneSpec | None = None,
        goal: GoalSpec | bool | None = True,
        seen: tuple[str, ...] = (),
        object_owners: dict[str, str] | None = None,
    ) -> ValidatedChild:
        return validate_patch(
            parent or apt,
            make_patch(*ops),
            catalogue=apt_cat,
            write_map=WRITE_MAPS[org],
            role=role,
            root_id=ROOT_ID,
            goal=apt_goal if goal is True else (goal or None),
            seen_spec_hashes=seen,
            object_owners=object_owners,
        )

    return run
