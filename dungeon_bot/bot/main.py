"""
Главный файл бота
"""
import asyncio
import logging
import sys
import os

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold
from aiogram.client.default import DefaultBotProperties
from aiogram.types import ReplyParameters
from aiogram import Bot, Dispatcher, F, Router # 👈 Проверь, что Router есть тут

# Добавляем главную папку проекта в пути поиска Python
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config.settings import settings
from database.models import db
from handlers import (
    start, profile, profile_edit, dungeon, tower, pvp, 
    inventory, shop, marketplace, top, admin, 
    guilds, referrals, daily, tournaments, quests, 
    titles, promocodes, share
)


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# --- НАЧАЛО БЛОКА ОТЛАДКИ ---
print("\n" + "="*30)
env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '.env'))
print(f"1. Ищу .env файл тут: {env_path}")
print(f"2. Файл существует? : {os.path.exists(env_path)}")
print(f"3. Токен в памяти  : '{settings.BOT_TOKEN}'")
print("="*30 + "\n")
# --- КОНЕЦ БЛОКА ОТЛАДКИ ---

# ✅ Инициализация бота и диспетчера (только ОДНА правильная строчка)
bot = Bot(token=settings.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# 👇 ФИКС 1: Создаем отдельный роутер для главного файла
main_router = Router()

# Регистрация роутеров
# 👇 ИСПРАВЛЕНИЕ: Ставим регистрацию и админку в приоритет
dp.include_router(admin.router)  # Чтобы админ всегда мог починить бота
dp.include_router(start.router)  # Чтобы регистрация срабатывала ПЕРВОЙ
# ... остальные роутеры (profile, inventory и т.д.)
dp.include_router(profile.router)
dp.include_router(profile_edit.router)
dp.include_router(dungeon.router)
dp.include_router(tower.router)
dp.include_router(pvp.router)
dp.include_router(inventory.router)
dp.include_router(shop.router)
dp.include_router(marketplace.router)
dp.include_router(top.router)
dp.include_router(guilds.router)
dp.include_router(referrals.router)
dp.include_router(daily.router)
dp.include_router(tournaments.router)
dp.include_router(quests.router)
dp.include_router(titles.router)
dp.include_router(promocodes.router)
dp.include_router(share.router)
# 👇 ФИКС 2: Ставим общий роутер строго В КОНЦЕ списка!
# Теперь он будет ловить только обычный текст для опыта.
dp.include_router(main_router)

@main_router.message(Command("help"))
async def help_command(message: Message):
    """Команда помощи"""
    help_text = f"""
{hbold('📜 Справка по командам:')}

{hbold('🎮 Основные:')}
/start - Начать игру / выбрать режим
/profile - Ваш профиль
/myprofile - Профиль с фото
/profile_edit - Редактировать профиль
/inventory - Инвентарь
/deck - Ваша колода (5 слотов)

{hbold('⚔️ Бои:')}
/dungeon - Подземелье (10 комнат)
/tower - Башня (100 этажей)
/battle - PvP вызов

{hbold('🏰 Гильдии:')}
/guild - Ваша гильдия
/guild_create [название] [тег] - Создать гильдию
/guild_search [название] - Найти гильдию
/guild_top - Топ гильдий
/guild_list - Список гильдий

{hbold('🏪 Рынок и Обмен:')}
/market - Рынок карт
/market_list - Карты на продажу
/market_sell - Продать карту
/market_my - Мои объявления
/trade - Обмен с игроком
/trade_list - Активные обмены

{hbold('🎁 Бонусы и Промокоды:')}
/daily - Ежедневный бонус
/daily_info - Информация о бонусах
/claim [код] - Активировать промокод
/promo_list - Список промокодов

{hbold('👥 Реферальная система:')}
/ref - Ваша реферальная ссылка
/myrefs - Ваши рефералы

{hbold('🏆 Турниры:')}
/tournament - Меню турниров
/tournament_list - Список турниров
/tournament_create - Создать турнир
/my_tournaments - Мои турниры

{hbold('📜 Квесты:')}
/quests - Ваши задания
/quest_progress - Прогресс квестов

{hbold('🏆 Титулы:')}
/titles - Ваши титулы
/title_all - Все титулы
/title_equip [ID] - Экипировать титул

{hbold('📤 Поделиться:')}
/share - Поделиться прогрессом
/share_profile - Профиль
/share_level - Достижение уровня
/share_dungeon - Подземелья
/share_pvp - PvP статистика
/top_share - Позиция в топе

{hbold('🛒 Экономика:')}
/shop - Магазин
/upgrade - Улучшить предметы

{hbold('📊 Рейтинги:')}
/top - Все рейтинги
/toplvl - Топ по уровню
/topcoin - Топ по монетам
/toppvp - Топ по PvP

{hbold('⚙️ Другое:')}
/gamemode - Сменить режим сложности
/pet - Ваш питомец
/achieve - Достижения
/view_profile @[username] - Профиль игрока

{hbold('❗ Важно:')}
• Опыт даётся за сообщения в чате
• В реалистичном режиме 1 жизнь!
• Карточки можно экипировать в /deck
• Продавайте и обменивайте карты на рынке!
• Заходите каждый день за бонусами!
"""
    await message.answer(help_text)


# 👇 ФИКС 4: Мощный фильтр! Ловит текст (F.text), но НЕ ловит слэши (~F.text.startswith('/'))
@main_router.message(F.text & ~F.text.startswith('/'))
async def message_handler(message: Message):
    """Обработчик всех сообщений для начисления опыта"""
    if not message.from_user:
        return
    
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    
    if user and not user.get('is_dead'):
        # Начисляем опыт за сообщение
        diff_settings = settings.DIFFICULTY_SETTINGS.get(user.get('difficulty', 'easy'), {})
        exp_gain = int(settings.EXP_PER_MESSAGE * diff_settings.get('exp_multiplier', 1.0))
        
        # Проверяем бонус от титула
        equipped_title = await db.get_equipped_title(user_id)
        if equipped_title and equipped_title.get('bonus_exp_percent'):
            exp_gain = int(exp_gain * (1 + equipped_title['bonus_exp_percent'] / 100))
        
        new_level, leveled_up = await db.add_exp(user_id, exp_gain)
        
        # Обновляем счётчик сообщений
        await db.update_user(
            user_id,
            messages_count=user.get('messages_count', 0) + 1,
            total_messages=user.get('total_messages', 0) + 1
        )
        
        # Обновляем прогресс квеста
        try:
            from handlers.quests import update_quest_progress
            await update_quest_progress(user_id, 'send_messages')
        except:
            pass
        
        # Если повысился уровень - отправляем уведомление
        if leveled_up:
            await message.answer(
                f"🎉 {hbold('Поздравляем!')}\n\n"
                f"Вы достигли {hbold(f'уровня {new_level}')}!\n"
                f"Ваши характеристики улучшены!",
                # 👇 ИСПРАВЛЕНИЕ: Используем новый синтаксис Aiogram 3
                reply_parameters=ReplyParameters(message_id=message.message_id)
            )
            
            # Проверяем классовое очко
            if new_level % 10 == 0:
                await message.answer(
                    f"🎁 {hbold('Бонус!')}\n\n"
                    f"Вы получили {hbold('Классовое очко')}!")
            
            # Проверяем разблокировку титулов
            try:
                from handlers.titles import check_title_unlocks
                await check_title_unlocks(user_id)
            except:
                pass


async def on_startup():
    """Действия при запуске"""
    await db.connect()
    
    # Инициализируем титулы
    try:
        from handlers.titles import init_titles
        await init_titles()
    except Exception as e:
        logger.warning(f"Could not init titles: {e}")

        # 👇 ИСПРАВЛЕНИЕ: Добавляем инициализацию квестов
    try:
        from handlers.quests import init_quests
        await init_quests()
    except Exception as e:
        logger.warning(f"Could not init quests: {e}")
    
    # Инициализируем промокоды
    try:
        from handlers.promocodes import init_promocodes
        await init_promocodes()
    except Exception as e:
        logger.warning(f"Could not init promocodes: {e}")
    
    logger.info("Бот запущен и подключен к базе данных!")


async def on_shutdown():
    """Действия при выключении"""
    await db.close()
    logger.info("Бот выключен!")


async def main():
    """Главная функция"""
    await on_startup()
    
    try:
        await dp.start_polling(bot)
    finally:
        await on_shutdown()


if __name__ == "__main__":
    asyncio.run(main())
