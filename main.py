from os import getenv
import asyncio
from aiogram import Bot, Dispatcher
from dotenv import load_dotenv
from handlers.routes import router,on_startup, init_db
load_dotenv()
TOKEN=getenv("BOT_TOKEN")


dp=Dispatcher()

dp.include_router(router)



async def main():
    bot=Bot(token=TOKEN)
    await init_db()
    dp.startup.register(on_startup)

    print("Start..")

    await dp.start_polling(bot)


if __name__=="__main__":
    asyncio.run(main())