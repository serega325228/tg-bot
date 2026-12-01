import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str
    etu_api_base_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        bot_token = os.getenv("BOT_TOKEN")
        if not bot_token:
            raise RuntimeError("BOT_TOKEN environment variable is required")

        return cls(
            bot_token=bot_token,
            etu_api_base_url=os.getenv("ETU_API_BASE_URL", "https://digital.etu.ru").rstrip("/"),
        )
