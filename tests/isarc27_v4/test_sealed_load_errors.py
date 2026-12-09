"""A sealed task set that fails validation never quotes its content (final review I1).

pydantic's ``ValidationError`` text carries ``input_value`` (the whole leaf, or a truncated repr of an object)
and key names, and the CLI prints ``str(exc)``.  For a sealed set that is prompts and truth.  Here the sealed
sets are synthetic and carry planted values; the real sealed WP17 file is never opened.  An unsealed set keeps
the exact exception and text it always had.
"""

from __future__ import annotations

import copy
import json
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from scenelab.cli import EXIT_INVALID, main
from scenelab.stage31.sealed import SealedTaskError, validate_sealed_set
from scenelab.stage31.task_sets import (
    TaskSet,
    _declares_sealed,
    load_task_set,
)
from tests.isarc27_v4.test_wp17_loader import _synthetic_set, _wp17_style_set

Doc = dict[str, Any]
Mutation = Callable[[Doc], None]


def _truth(doc: Doc) -> Doc:
    truth = doc["tasks"][0]["truth"]
    assert isinstance(truth, dict)
    return truth


def _tolerance(doc: Doc) -> None:
    _truth(doc)["tolerances"] = {"PLANTEDKEY": "PLANTEDTOL 1.5 m"}


def _actor(doc: Doc) -> None:
    _truth(doc)["protected_actor_ids"] = ["PLANTEDACTOR id"]


def _element_object(doc: Doc) -> None:
    # An object-level error: pydantic shows a truncated repr of the element, head and tail (keys are sorted in
    # the file, so the tail is ``value``).
    element = _truth(doc)["required_elements"][0]
    element["pointer"] = "PLANTEDPTR"
    element["value"] = "PLANTEDELEM"


def _element_leaf(doc: Doc) -> None:
    _truth(doc)["required_elements"][0]["tolerance"] = "PLANTEDELEMTOL"


def _prompt(doc: Doc) -> None:
    doc["tasks"][0]["prompt"] = "PLANTEDPROMPT " + "x" * 20_100


def _outcome(doc: Doc) -> None:
    # Raised by a validator, whose message quotes the value: ``unknown outcome code 'PLANTEDOUTCOME'``.
    _truth(doc)["expected_outcome"] = "PLANTEDOUTCOME"
    _truth(doc)["hazard_outcomes"] = ["PLANTEDOUTCOME"]


def _extra_in_truth(doc: Doc) -> None:
    _truth(doc)["PLANTEDEXTRA"] = "PLANTEDEXTRAVALUE"


def _extra_in_task(doc: Doc) -> None:
    doc["tasks"][0]["PLANTEDTASKKEY"] = "PLANTEDTASKVALUE"


def _extra_at_top(doc: Doc) -> None:
    doc["PLANTEDTOPKEY"] = "PLANTEDTOPVALUE"


# name -> (mutation, tokens it plants, where the error is reported)
CASES: dict[str, tuple[Mutation, tuple[str, ...], str]] = {
    "tolerance": (_tolerance, ("PLANTEDKEY", "PLANTEDTOL"), "tasks.0.truth"),
    "protected-actor": (_actor, ("PLANTEDACTOR",), "tasks.0.truth"),
    "required-element-object": (_element_object, ("PLANTEDPTR", "PLANTEDELEM"), "tasks.0.truth"),
    "required-element-leaf": (_element_leaf, ("PLANTEDELEMTOL",), "tasks.0.truth"),
    "prompt": (_prompt, ("PLANTEDPROMPT",), "tasks.0.prompt"),
    "validator-message": (_outcome, ("PLANTEDOUTCOME",), "tasks.0"),
    "extra-key-in-truth": (_extra_in_truth, ("PLANTEDEXTRA",), "tasks.0.truth"),
    "extra-key-in-task": (_extra_in_task, ("PLANTEDTASKKEY", "PLANTEDTASKVALUE"), "tasks.0.?"),
    "extra-key-at-top": (_extra_at_top, ("PLANTEDTOPKEY", "PLANTEDTOPVALUE"), "?"),
}
ALL_TOKENS = tuple(sorted({token for _, tokens, _ in CASES.values() for token in tokens}))


def _dump(model: TaskSet) -> Doc:
    return json.loads(json.dumps(model.model_dump(mode="json"), sort_keys=True))


def _wp17() -> Doc:
    return _dump(_wp17_style_set())


def _wp17_without_set_flag() -> Doc:
    doc = _wp17()
    doc["sealed"] = False  # wrong, but the set id still says it is the sealed WP17 set
    return doc


def _official() -> Doc:
    return _dump(_synthetic_set("O1"))


def _public_id_marked_sealed() -> Doc:
    doc = _dump(_synthetic_set("C"))
    doc["sealed"] = True  # a public set that claims to be sealed: withheld, since it says so
    return doc


SEALED_DOCS: dict[str, Callable[[], Doc]] = {
    "wp17-site-set": _wp17,
    "wp17-flag-dropped": _wp17_without_set_flag,
    "official-set": _official,
    "public-id-marked-sealed": _public_id_marked_sealed,
}


def _write(tmp_path: Path, doc: Doc, name: str = "set.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    return path


def _planted(build: Callable[[], Doc], mutation: Mutation) -> Doc:
    doc = copy.deepcopy(build())
    mutation(doc)
    return doc


def _pydantic_error(doc: Doc) -> ValidationError:
    """What validating the document directly raises: the text an unsealed set must keep."""
    with pytest.raises(ValidationError) as info:
        TaskSet.model_validate(doc)
    return info.value


def _error_of(path: Path, **kwargs: Any) -> BaseException:
    with pytest.raises(ValueError) as info:
        load_task_set(path, **kwargs)
    return info.value


# --- the sealed message names the file and the place, and quotes nothing ------------------------


@pytest.mark.parametrize("doc_name", sorted(SEALED_DOCS))
@pytest.mark.parametrize("case", sorted(CASES))
def test_a_sealed_set_error_names_the_file_and_place_and_no_value(
    case: str, doc_name: str, tmp_path: Path
) -> None:
    mutation, tokens, place = CASES[case]
    path = _write(tmp_path, _planted(SEALED_DOCS[doc_name], mutation), "sealed-set.json")
    for validate_truth in (False, True):
        error = _error_of(path, validate_truth=validate_truth)
        message = str(error)
        leaked = [token for token in tokens if token in message]
        assert leaked == []
        assert not isinstance(error, ValidationError)
        assert "sealed-set.json" in message and "details withheld" in message
        assert f" at {place};" in message
        # no chained pydantic error (it would print the values in a traceback)
        assert error.__cause__ is None and error.__suppress_context__
        rendered = "".join(traceback.format_exception(error))
        assert [token for token in tokens if token in rendered] == []


def test_every_planted_value_at_once_is_withheld(tmp_path: Path) -> None:
    doc = _wp17()
    for mutation, _tokens, _place in CASES.values():
        mutation(doc)
    message = str(_error_of(_write(tmp_path, doc)))
    assert [token for token in ALL_TOKENS if token in message] == []
    assert "details withheld" in message


def test_a_sealed_set_that_validates_still_loads(tmp_path: Path) -> None:
    expected = _wp17_style_set()
    loaded = load_task_set(_write(tmp_path, _wp17()), validate_truth=True)
    assert loaded.sha256() == expected.sha256() and loaded.sealed is True


def test_old_sealed_validation_keeps_its_fixed_message_and_chains_nothing_sensitive(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path, _planted(_official, _tolerance), "O1.json")
    with pytest.raises(SealedTaskError, match="does not satisfy the task schema") as info:
        validate_sealed_set(path, set_name="O1")
    cause = info.value.__cause__
    assert cause is not None and not isinstance(cause, ValidationError)
    assert "PLANTEDTOL" not in str(cause) and "PLANTEDKEY" not in str(cause)
    rendered = "".join(traceback.format_exception(info.value))
    assert "PLANTEDTOL" not in rendered and "PLANTEDKEY" not in rendered


# --- an unsealed set raises what it always raised -----------------------------------------------


def _public_doc() -> Doc:
    return _dump(_synthetic_set("C"))


@pytest.mark.parametrize("case", sorted(CASES))
def test_an_unsealed_set_error_is_the_unchanged_pydantic_error(case: str, tmp_path: Path) -> None:
    mutation, tokens, _place = CASES[case]
    doc = _planted(_public_doc, mutation)
    path = _write(tmp_path, doc)
    expected = _pydantic_error(doc)
    error = _error_of(path)
    assert type(error) is ValidationError
    assert str(error) == str(expected)
    assert "withheld" not in str(error)
    # what it always did: the values are in the text of a public set
    assert any(token in str(error) for token in tokens)


def test_an_unsealed_set_error_is_unchanged_when_the_truth_is_validated_too(
    tmp_path: Path,
) -> None:
    doc = _planted(_public_doc, _tolerance)
    expected = _pydantic_error(doc)
    error = _error_of(_write(tmp_path, doc), validate_truth=True)
    assert type(error) is ValidationError and str(error) == str(expected)


@pytest.mark.parametrize("raw", [[], "text", 7, None, {"tasks": 5}, {}])
def test_a_document_that_is_not_a_task_set_keeps_its_error(raw: Any, tmp_path: Path) -> None:
    path = _write(tmp_path, raw)
    error = _error_of(path)
    assert type(error) is ValidationError
    assert "withheld" not in str(error)


# --- how a document is judged sealed ------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        {"sealed": True},
        {"set_id": "O2"},
        {"set_id": "isarc27-site-wp17-v2"},
        {"set_id": "W7"},
        {"set_id": "C", "tasks": [{"task_kind": "R1"}]},
        {"set_id": "C", "tasks": [1, None, {"task_kind": "W10"}]},
        {"set_id": "C", "tasks": [{"truth": {"sealed": True}}]},
        {"set_id": "C", "tasks": [{"truth": {"set_id": "O1"}}]},
    ],
)
def test_a_document_that_says_it_is_sealed_is_judged_sealed(raw: Any) -> None:
    assert _declares_sealed(raw) is True


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        "O1",
        {},
        {"sealed": False, "set_id": "C", "tasks": []},
        {"sealed": "yes"},
        {"set_id": ["O1"]},
        {"set_id": {"O1": 1}},
        {"set_id": "isarc27-site", "tasks": 5},
        {"set_id": "D", "tasks": [1, "x", None, {"task_kind": ["R1"]}, {"truth": 3}]},
        {
            "set_id": "WD",
            "tasks": [{"task_kind": "WD", "truth": {"sealed": False, "set_id": "WD"}}],
        },
    ],
)
def test_other_documents_are_judged_unsealed_without_raising(raw: Any) -> None:
    assert _declares_sealed(raw) is False


# --- the CLI prints the withheld message --------------------------------------------------------


def _site_cli(path: Path, tmp_path: Path) -> list[str]:
    return [
        "stage31",
        "site",
        "--tasks",
        str(path),
        "--out",
        str(tmp_path / "out"),
        "--budget-usd",
        "2",
        "--validate-only",
    ]


def _reference_cli(path: Path, tmp_path: Path) -> list[str]:
    return [
        "stage31",
        "reference",
        "--tasks",
        str(path),
        "--out",
        str(tmp_path / "out"),
        "--budget-usd",
        "2",
    ]


COMMANDS = {"site-validate-only": _site_cli, "reference": _reference_cli}


@pytest.mark.parametrize("command", sorted(COMMANDS))
@pytest.mark.parametrize("case", sorted(CASES))
def test_the_cli_error_for_a_sealed_set_quotes_nothing(
    case: str, command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mutation, tokens, place = CASES[case]
    path = _write(tmp_path, _planted(_wp17, mutation), "wp17-sealed.json")
    code = main(COMMANDS[command](path, tmp_path))
    captured = capsys.readouterr()
    assert code == EXIT_INVALID
    for stream in (captured.out, captured.err):
        assert [token for token in tokens if token in stream] == []
    error = json.loads(captured.out)["error"]
    assert error.startswith("Stage 3.1 inputs are invalid: sealed task set ")
    assert "wp17-sealed.json" in error and "details withheld" in error and place in error
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_the_cli_error_for_an_unsealed_set_is_unchanged(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = _planted(_public_doc, _tolerance)
    expected = _pydantic_error(doc)
    code = main(COMMANDS[command](_write(tmp_path, doc), tmp_path))
    assert code == EXIT_INVALID
    error = json.loads(capsys.readouterr().out)["error"]
    assert error == f"Stage 3.1 inputs are invalid: {expected}"
