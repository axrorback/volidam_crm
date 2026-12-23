from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from ..core.api import VolidamApi
from ..core.config import BotConfig
from ..core.runtime import build_bot, build_dispatcher, run
from .handlers import customer_routers


async def main(config: BotConfig) -> None:
    api = VolidamApi(config.api_url, config.api_secret)
    bot = build_bot(config.token)
    dp = build_dispatcher(api, RedisStorage.from_url(config.redis_url, state_ttl=86400, data_ttl=86400), *customer_routers(config.mini_app_url))
    await bot.delete_webhook()  # polling gets nothing while an old webhook is set
    await bot.set_my_commands([
        BotCommand(command="start", description="Bosh sahifa"), BotCommand(command="orders", description="Buyurtmalarim"),
        BotCommand(command="profile", description="Profilim"), BotCommand(command="help", description="Yordam"),
    ])
    if config.mini_app_url:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Buyurtma", web_app=WebAppInfo(url=config.mini_app_url)))
    try:
        await dp.start_polling(bot)
    finally:
        await api.close()


if __name__ == "__main__":
    run(main)
