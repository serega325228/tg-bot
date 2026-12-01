import asyncio
import json
from typing import Any

import aiohttp
from aiocache import cached
from aiocache.backends.memory import SimpleMemoryCache


GROUPS_CACHE_TTL = 60 * 60
SCHEDULE_CACHE_TTL = 5 * 60
SEMESTER_CACHE_TTL = 60 * 60
EXAM_CACHE_TTL = 5 * 60


class EtuApiError(RuntimeError):
    """The LETI schedule API could not return a usable response."""


class EtuScheduleApi:
    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _get_json(
        self,
        path: str,
        *,
        params: list[tuple[str, str]] | None = None,
    ) -> Any:
        try:
            async with self._session.get(path, params=params) as response:
                response.raise_for_status()
                return await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
            raise EtuApiError("LETI schedule API request failed") from exc

    @cached(ttl=GROUPS_CACHE_TTL, cache=SimpleMemoryCache, namespace="etu-groups")
    async def get_groups(self) -> list[dict[str, Any]]:
        payload = await self._get_json("/api/mobile/groups")
        if not isinstance(payload, list):
            raise EtuApiError("LETI API returned an invalid group list")
        return payload

    @cached(ttl=SCHEDULE_CACHE_TTL, cache=SimpleMemoryCache, namespace="etu-schedule")
    async def get_schedule(self, group_id: int) -> dict[str, Any]:
        payload = await self._get_json(
            "/api/mobile/schedule",
            params=[("groups", str(group_id))],
        )
        if not isinstance(payload, dict):
            raise EtuApiError("LETI API returned an invalid schedule")
        return payload

    @cached(ttl=SEMESTER_CACHE_TTL, cache=SimpleMemoryCache, namespace="etu-semester")
    async def get_semester(self) -> dict[str, Any]:
        payload = await self._get_json("/api/mobile/semester")
        if not isinstance(payload, dict):
            raise EtuApiError("LETI API returned invalid semester data")
        return payload

    @cached(ttl=EXAM_CACHE_TTL, cache=SimpleMemoryCache, namespace="etu-exams")
    async def get_exams(self, group_id: int) -> dict[str, Any]:
        payload = await self._get_json(
            "/api/mobile/exam",
            params=[("groups", str(group_id))],
        )
        if not isinstance(payload, dict):
            raise EtuApiError("LETI API returned an invalid exam schedule")
        return payload
