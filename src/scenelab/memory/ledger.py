"""Hash-chained, append-only Stage 3.1 experience ledger and freeze manifest."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, TextIO

from scenelab.contracts.common import hash_json, loads_strict, sha256_hex
from scenelab.memory.records import (
    GateVerdict,
    MemoryRecordV1,
    recompute_matches,
    validate_ingestible,
)

LEDGER_SCHEMA: Final = "scenelab.stage31.memory-ledger/v1"
FREEZE_SCHEMA: Final = "scenelab.stage31.memory-freeze/v1"
_HEADER_KEYS: Final = frozenset(
    {
        "type",
        "schema",
        "ledger_id",
        "created_at",
        "policy_sha256",
        "root_sha256",
        "line_sha256",
    }
)
_ENTRY_KEYS: Final = frozenset({"type", "previous_sha256", "record", "line_sha256"})
_FREEZE_KEYS: Final = frozenset(
    {
        "schema",
        "frozen_at",
        "ledger_sha256",
        "last_sha256",
        "records",
        "line_sha256",
    }
)


class LedgerError(ValueError):
    """The ledger is malformed, its hash chain is broken, or it is frozen."""


Recompute = Callable[[MemoryRecordV1], tuple[tuple[GateVerdict, ...], tuple[GateVerdict, ...]]]


@dataclass(frozen=True)
class LedgerAudit:
    valid: bool
    records: int
    ledger_sha256: str
    last_sha256: str
    frozen: bool
    freeze_sha256: str | None
    problems: tuple[str, ...] = ()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _lock(handle: TextIO) -> None:
    if os.name == "nt":
        import msvcrt

        nt_module: Any = msvcrt
        handle.seek(0)
        nt_module.locking(handle.fileno(), nt_module.LK_LOCK, 1)
    else:
        import fcntl

        posix_module: Any = fcntl
        posix_module.flock(handle.fileno(), posix_module.LOCK_EX)


def _unlock(handle: TextIO) -> None:
    if os.name == "nt":
        import msvcrt

        nt_module: Any = msvcrt
        handle.seek(0)
        nt_module.locking(handle.fileno(), nt_module.LK_UNLCK, 1)
    else:
        import fcntl

        posix_module: Any = fcntl
        posix_module.flock(handle.fileno(), posix_module.LOCK_UN)


def _sha256(value: object, name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise LedgerError(f"{name} must be a lowercase sha256")
    return value


def _timestamp(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise LedgerError(f"{name} must be a non-empty ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise LedgerError(f"{name} must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise LedgerError(f"{name} must include a timezone")
    return value


class MemoryLedger:
    """One canonical JSON object per line: a header, then back-linked records."""

    def __init__(self, path: Path, header: dict[str, Any], records: tuple[MemoryRecordV1, ...]):
        self.path = path
        self.header = header
        self.records = records

    @property
    def freeze_path(self) -> Path:
        return self.path.with_suffix(self.path.suffix + ".freeze.json")

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        ledger_id: str,
        policy_sha256: str,
        root_sha256: str,
    ) -> MemoryLedger:
        if path.exists():
            return cls.load(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        header = {
            "type": "header",
            "schema": LEDGER_SCHEMA,
            "ledger_id": ledger_id,
            "created_at": _now(),
            "policy_sha256": policy_sha256,
            "root_sha256": root_sha256,
        }
        header["line_sha256"] = hash_json(header)
        try:
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(header, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError:
            return cls.load(path)
        return cls(path, header, ())

    @classmethod
    def load(cls, path: Path) -> MemoryLedger:
        if not path.is_file():
            raise LedgerError(f"{path}: ledger does not exist")
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not lines:
            raise LedgerError(f"{path}: ledger is empty")
        try:
            wrapper = loads_strict(lines[0])
        except (ValueError, json.JSONDecodeError) as exc:
            raise LedgerError(f"{path}: malformed header: {exc}") from exc
        if not isinstance(wrapper, dict) or wrapper.get("type") != "header":
            raise LedgerError(f"{path}: first line is not a header")
        if set(wrapper) != _HEADER_KEYS:
            raise LedgerError(f"{path}: header keys differ from the ledger schema")
        if wrapper.get("schema") != LEDGER_SCHEMA:
            raise LedgerError(f"{path}: header schema differs")
        ledger_id = wrapper.get("ledger_id")
        if not isinstance(ledger_id, str) or not ledger_id:
            raise LedgerError(f"{path}: ledger_id must be a non-empty string")
        _timestamp(wrapper.get("created_at"), "created_at")
        _sha256(wrapper.get("policy_sha256"), "policy_sha256")
        _sha256(wrapper.get("root_sha256"), "root_sha256")
        _sha256(wrapper.get("line_sha256"), "header line_sha256")
        header = dict(wrapper)
        claimed = header.pop("line_sha256", None)
        if claimed != hash_json(header):
            raise LedgerError(f"{path}: header hash mismatch")
        header["line_sha256"] = claimed
        previous = claimed
        records: list[MemoryRecordV1] = []
        record_ids: set[str] = set()
        for number, raw in enumerate(lines[1:], start=2):
            try:
                entry = loads_strict(raw)
            except (ValueError, json.JSONDecodeError) as exc:
                raise LedgerError(f"{path}:{number}: malformed JSON: {exc}") from exc
            if not isinstance(entry, dict) or entry.get("type") != "record":
                raise LedgerError(f"{path}:{number}: expected a record entry")
            if set(entry) != _ENTRY_KEYS:
                raise LedgerError(f"{path}:{number}: record entry keys differ from the schema")
            body = {key: value for key, value in entry.items() if key != "line_sha256"}
            if entry.get("line_sha256") != hash_json(body):
                raise LedgerError(f"{path}:{number}: line hash mismatch")
            if entry.get("previous_sha256") != previous:
                raise LedgerError(f"{path}:{number}: previous hash mismatch")
            try:
                record = MemoryRecordV1.model_validate(entry["record"])
            except (KeyError, ValueError) as exc:
                raise LedgerError(f"{path}:{number}: invalid record: {exc}") from exc
            validate_ingestible(record)
            if record.record_id in record_ids:
                raise LedgerError(f"{path}:{number}: duplicate record_id {record.record_id!r}")
            record_ids.add(record.record_id)
            records.append(record)
            previous = entry["line_sha256"]
        return cls(path, header, tuple(records))

    @property
    def last_sha256(self) -> str:
        if self.records:
            return self._chain[-1]
        return str(self.header["line_sha256"])

    @property
    def _chain(self) -> tuple[str, ...]:
        # The public accessor delegates to a fresh validated read so an external tamper is visible.
        return tuple(_ChainEntry.parse(self.path))

    def _frozen_manifest(self) -> dict[str, Any] | None:
        if not self.freeze_path.is_file():
            return None
        try:
            doc = loads_strict(self.freeze_path.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError) as exc:
            raise LedgerError(f"{self.freeze_path}: malformed freeze manifest: {exc}") from exc
        if not isinstance(doc, dict) or doc.get("schema") != FREEZE_SCHEMA:
            raise LedgerError(f"{self.freeze_path}: not a memory freeze manifest")
        if set(doc) != _FREEZE_KEYS:
            raise LedgerError(f"{self.freeze_path}: freeze manifest keys differ from the schema")
        _timestamp(doc.get("frozen_at"), "frozen_at")
        _sha256(doc.get("ledger_sha256"), "ledger_sha256")
        _sha256(doc.get("last_sha256"), "last_sha256")
        _sha256(doc.get("line_sha256"), "freeze line_sha256")
        records = doc.get("records")
        if not isinstance(records, int) or isinstance(records, bool) or records < 0:
            raise LedgerError(f"{self.freeze_path}: records must be a non-negative integer")
        return doc

    def append(
        self,
        record: MemoryRecordV1,
        *,
        recompute: Recompute | None = None,
    ) -> dict[str, Any]:
        record = MemoryRecordV1.model_validate(record.model_dump(mode="python"))
        validate_ingestible(record)
        if recompute is None:
            raise LedgerError("a record is ingested only after its gates are recomputed")
        before, after = recompute(record)
        if not recompute_matches(record.gates_before, record.gates_after, before, after):
            raise LedgerError("recorded gate verdicts do not match the independent recompute")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+", encoding="utf-8", newline="\n") as handle:
            _lock(handle)
            try:
                if self._frozen_manifest() is not None:
                    raise LedgerError(f"{self.path}: memory is frozen and read-only")
                live = self.load(self.path)
                if any(r.sha256() == record.sha256() for r in live.records):
                    raise LedgerError(f"{record.record_id}: identical record already ingested")
                previous = live.last_sha256
                entry = {
                    "type": "record",
                    "previous_sha256": previous,
                    "record": record.model_dump(mode="json"),
                }
                entry["line_sha256"] = hash_json(entry)
                handle.seek(0, os.SEEK_END)
                handle.write(json.dumps(entry, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
                return entry
            finally:
                _unlock(handle)

    def freeze(self) -> dict[str, Any]:
        if self.freeze_path.exists():
            raise LedgerError(f"{self.freeze_path}: memory is already frozen")
        live = self.load(self.path)
        manifest = {
            "schema": FREEZE_SCHEMA,
            "frozen_at": _now(),
            "ledger_sha256": sha256_hex(self.path.read_bytes()),
            "last_sha256": live.last_sha256,
            "records": len(live.records),
        }
        manifest["line_sha256"] = hash_json(manifest)
        try:
            with self.freeze_path.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(manifest, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError as exc:
            raise LedgerError(f"{self.freeze_path}: memory is already frozen") from exc
        return manifest

    def audit(self) -> LedgerAudit:
        problems: list[str] = []
        try:
            live = self.load(self.path)
        except LedgerError as exc:
            return LedgerAudit(
                False, 0, sha256_hex(self.path.read_bytes()), "", False, None, (str(exc),)
            )
        manifest = self._frozen_manifest()
        if manifest is None:
            return LedgerAudit(
                False,
                len(live.records),
                sha256_hex(self.path.read_bytes()),
                live.last_sha256,
                False,
                None,
                ("memory is not frozen",),
            )
        ledger_hash = sha256_hex(self.path.read_bytes())
        if manifest.get("ledger_sha256") != ledger_hash:
            problems.append("ledger bytes differ from the freeze manifest")
        if manifest.get("last_sha256") != live.last_sha256:
            problems.append("last hash differs from the freeze manifest")
        if manifest.get("records") != len(live.records):
            problems.append("record count differs from the freeze manifest")
        body = {key: value for key, value in manifest.items() if key != "line_sha256"}
        if manifest.get("line_sha256") != hash_json(body):
            problems.append("freeze manifest hash mismatch")
        return LedgerAudit(
            not problems,
            len(live.records),
            ledger_hash,
            live.last_sha256,
            True,
            manifest["line_sha256"],
            tuple(problems),
        )


class _ChainEntry:
    """Read only the line hashes from a validated ledger file."""

    @staticmethod
    def parse(path: Path) -> Iterator[str]:
        live = MemoryLedger.load(path)
        previous = live.header["line_sha256"]
        yield previous
        for raw in path.read_text(encoding="utf-8").splitlines()[1:]:
            if raw.strip():
                entry = loads_strict(raw)
                previous = entry["line_sha256"]
                yield previous
