import asyncio
import json
from typing import Any

import aiohttp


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

    async def get_groups(self) -> list[dict[str, Any]]:
        payload = await self._get_json("/api/mobile/groups")
        if not isinstance(payload, list):
            raise EtuApiError("LETI API returned an invalid group list")
        return payload

    async def get_schedule(self, group_id: int) -> dict[str, Any]:
        payload = await self._get_json(
            "/api/mobile/schedule",
            params=[("groups", str(group_id))],
        )
        if not isinstance(payload, dict):
            raise EtuApiError("LETI API returned an invalid schedule")
        return payload
