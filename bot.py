# bot.py
import asyncio
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from config import BOT_TOKEN
from database import create_tables, run_migrations
from handlers import start, teacher, student, results, grades

async def main():
    # Создаём таблицы базы, если их ещё нет
    create_tables()
    
    # Выполняем миграции для добавления метрик
    run_migrations()

    # Создаём бота и диспетчер с памятью для FSM
    bot = Bot(token=BOT_TOKEN)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Регистрируем все роутеры
    dp.include_router(start.router)
    dp.include_router(teacher.router)
    dp.include_router(student.router)
    dp.include_router(results.router)
    dp.include_router(grades.router)

    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
