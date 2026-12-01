import asyncio
import logging
from collections.abc import AsyncIterator

import aiohttp
from aiogram import Bot, Dispatcher
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.aiogram import AiogramProvider, setup_dishka

from bot.config import Settings
from bot.handlers.schedule import router
from bot.providers.etu_api import EtuScheduleApi
from bot.providers.storage import JsonStorage
from bot.services.schedule import ScheduleService


class AppProvider(Provider):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings

    @provide(scope=Scope.APP)
    def provide_settings(self) -> Settings:
        return self._settings

    @provide(scope=Scope.APP)
    async def provide_http_session(
        self,
        settings: Settings,
    ) -> AsyncIterator[aiohttp.ClientSession]:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(
            base_url=settings.etu_api_base_url,
            timeout=timeout,
        ) as session:
            yield session

    @provide(scope=Scope.APP)
    def provide_etu_api(self, session: aiohttp.ClientSession) -> EtuScheduleApi:
        return EtuScheduleApi(session)

    @provide(scope=Scope.APP)
    def provide_schedule_service(self, api: EtuScheduleApi) -> ScheduleService:
        return ScheduleService(api)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    container = make_async_container(AppProvider(settings), AiogramProvider())
    storage = JsonStorage()
    await storage.load()
    dispatcher = Dispatcher(storage=storage)
    dispatcher.include_router(router)
    setup_dishka(container=container, router=dispatcher, auto_inject=True)
    dispatcher.shutdown.register(container.close)

    bot = Bot(token=settings.bot_token)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
