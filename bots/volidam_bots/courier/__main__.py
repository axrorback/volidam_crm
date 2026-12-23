import asyncio

from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from ..core.api import VolidamApi
from ..core.config import BotConfig
from ..core.runtime import build_bot, build_dispatcher, run
from .handlers import courier_routers
from .live_location import LiveLocations


async def main(config: BotConfig) -> None:
    api = VolidamApi(config.api_url, config.api_secret)
    bot = build_bot(config.token)
    storage = RedisStorage.from_url(config.redis_url, state_ttl=86400, data_ttl=86400)
    live = LiveLocations(api, storage.redis)
    dp = build_dispatcher(api, storage, *courier_routers(config.mini_app_url), live=live)
    await bot.delete_webhook()  # polling gets nothing while an old webhook is set
    await bot.set_my_commands([
        BotCommand(command="start", description="Bosh sahifa"), BotCommand(command="orders", description="Faol buyurtmalar"),
        BotCommand(command="help", description="Yordam"),
    ])
    if config.mini_app_url:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Ilova", web_app=WebAppInfo(url=config.mini_app_url)))
    refresher = asyncio.create_task(live.run())
    try:
        await dp.start_polling(bot)
    finally:
        refresher.cancel()
        await api.close()


if __name__ == "__main__":
    run(main)
