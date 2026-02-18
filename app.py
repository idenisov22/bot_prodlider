import asyncio
import os

from aiogram import Bot, Dispatcher, types

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

from database.db_middlewares import DataBaseSession
from database.engine import create_db, drop_db, session_maker

from routers.user import user_router
from routers.group import group_router
from routers.admin import admin_router

ALLOWED_UPDATES = ['message', 'edited_message', 'callback_query']
bot = Bot(token=os.getenv('TOKEN'))

bot.admins = []

dp = Dispatcher()

dp.include_routers(user_router)
dp.include_routers(group_router)
dp.include_routers(admin_router)


async def on_startup(bot):
    # await drop_db()
    await create_db()


async def on_shutdown(bot):
    print('Извините, немного передохну и вернусь к Вам с новыми силами!')


async def main():
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    dp.update.middleware(DataBaseSession(session_pool=session_maker))

    await bot.delete_webhook(drop_pending_updates=True)
    # await bot.delete_my_commands(scope=types.BotCommandScopeAllPrivateChats())
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


asyncio.run(main())
