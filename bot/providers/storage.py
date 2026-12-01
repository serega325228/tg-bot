import asyncio
import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from aiogram.exceptions import DataNotDictLikeError
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey


class JsonStorage(BaseStorage):
    """Persist aiogram FSM states and user data in a JSON file."""

    def __init__(self, path: str | Path = "bot_state.json") -> None:
        self._path = Path(path)
        self._records: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._loaded = False

    async def load(self) -> None:
        async with self._lock:
            await self._ensure_loaded()

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        resolved_state = state.state if isinstance(state, State) else state
        serialized_key = self._serialize_key(key)
        async with self._lock:
            await self._ensure_loaded()
            current = self._records.get(serialized_key)
            if current is None and resolved_state is None:
                return
            data = dict(current["data"]) if current else {}
            record = self._make_record(resolved_state, data)
            await self._store_record(serialized_key, record)

    async def get_state(self, key: StorageKey) -> str | None:
        async with self._lock:
            await self._ensure_loaded()
            record = self._records.get(self._serialize_key(key))
            return record["state"] if record else None

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        if not isinstance(data, Mapping):
            raise DataNotDictLikeError(
                f"Data must be a dict or dict-like object, got {type(data).__name__}"
            )
        serialized_key = self._serialize_key(key)
        async with self._lock:
            await self._ensure_loaded()
            current = self._records.get(serialized_key)
            state = current["state"] if current else None
            record = self._make_record(state, dict(data))
            await self._store_record(serialized_key, record)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        async with self._lock:
            await self._ensure_loaded()
            record = self._records.get(self._serialize_key(key))
            return dict(record["data"]) if record else {}

    async def update_data(
        self,
        key: StorageKey,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(data, Mapping):
            raise DataNotDictLikeError(
                f"Data must be a dict or dict-like object, got {type(data).__name__}"
            )
        serialized_key = self._serialize_key(key)
        async with self._lock:
            await self._ensure_loaded()
            current = self._records.get(serialized_key)
            updated_data = dict(current["data"]) if current else {}
            updated_data.update(data)
            state = current["state"] if current else None
            record = self._make_record(state, updated_data)
            await self._store_record(serialized_key, record)
            return updated_data.copy()

    async def close(self) -> None:
        pass

    async def _ensure_loaded(self) -> None:
        if not self._loaded:
            self._records = await asyncio.to_thread(self._read_records)
            self._loaded = True

    async def _store_record(
        self,
        key: str,
        record: dict[str, Any] | None,
    ) -> None:
        previous = self._records.get(key)
        if previous == record:
            return
        if record is None:
            self._records.pop(key, None)
        else:
            self._records[key] = record

        try:
            await asyncio.to_thread(self._write_records, self._records)
        except Exception:
            if previous is None:
                self._records.pop(key, None)
            else:
                self._records[key] = previous
            raise

    @staticmethod
    def _make_record(
        state: str | None,
        data: dict[str, Any],
    ) -> dict[str, Any] | None:
        if state is None and not data:
            return None
        return {"state": state, "data": data}

    @staticmethod
    def _serialize_key(key: StorageKey) -> str:
        return json.dumps(asdict(key), sort_keys=True, separators=(",", ":"))

    def _read_records(self) -> dict[str, dict[str, Any]]:
        if not self._path.exists():
            return {}
        with self._path.open(encoding="utf-8") as file:
            payload = json.load(file)
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise ValueError(f"Unsupported JSON FSM storage format in {self._path}")

        records = payload.get("records")
        if not isinstance(records, dict):
            raise ValueError(f"Invalid JSON FSM storage records in {self._path}")
        for record in records.values():
            if (
                not isinstance(record, dict)
                or (record.get("state") is not None and not isinstance(record.get("state"), str))
                or not isinstance(record.get("data"), dict)
            ):
                raise ValueError(f"Invalid JSON FSM storage record in {self._path}")
        return records

    def _write_records(self, records: dict[str, dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._path.parent,
                prefix=f".{self._path.name}.",
                suffix=".tmp",
                delete=False,
            ) as file:
                temporary_path = Path(file.name)
                json.dump(
                    {"version": 1, "records": records},
                    file,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, self._path)
        except BaseException:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise
