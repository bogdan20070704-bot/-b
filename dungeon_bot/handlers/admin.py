"""
Админ команды
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.utils.markdown import hbold

from database.models import db
from config.settings import settings
from utils.helpers import generate_random_item, generate_item_name
import random

router = Router()


def is_admin(user_id: int) -> bool:
    """Проверить, является ли пользователь админом"""
    return user_id in settings.ADMIN_IDS


@router.message(Command("additem"))
async def cmd_additem(message: Message):
    """Добавить предмет игроку (админ)"""
    if not is_admin(message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Использование: /additem [user_id] [item_type] [rarity]")
        return
    
    try:
        target_id = int(args[1])
        item_type = args[2]
        rarity = args[3] if len(args) > 3 else 'rare'
    except (ValueError, IndexError):
        await message.answer("Неверные аргументы!")
        return
    
    # Получаем уровень цели
    target_data = await db.get_user(target_id)
    if not target_data:
        await message.answer("Игрок не найден!")
        return
    
    # Создаём предмет
    item = generate_random_item(item_type, rarity, target_data.get('level', 1))
    item['name'] = generate_item_name(item_type, rarity)
    
    # 👇 ФИКС: Добавляем описание для базы данных
    item['description'] = 'Создано админом 👑'
    
    item['item_id'] = f"admin_{item_type}_{target_id}_{random.randint(1000, 9999)}"
    
    await db.create_item(**item)
    await db.add_item_to_inventory(target_id, item['item_id'])
    
    await message.answer(
        f"✅ Предмет добавлен!\n\n"
        f"Игроку: {target_id}\n"
        f"Предмет: {item['name']}\n"
        f"Тип: {item_type}\n"
        f"Редкость: {rarity}"
    )


@router.message(Command("addcoins"))
async def cmd_addcoins(message: Message):
    """Добавить монеты игроку (админ)"""
    if not is_admin(message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Использование: /addcoins [user_id] [amount]")
        return
    
    try:
        target_id = int(args[1])
        amount = int(args[2])
    except ValueError:
        await message.answer("Неверные аргументы!")
        return
    
    await db.add_coins(target_id, amount)
    
    await message.answer(f"✅ Добавлено {amount} монет игроку {target_id}")


@router.message(Command("addexp"))
async def cmd_addexp(message: Message):
    """Добавить опыт игроку (админ)"""
    if not is_admin(message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 3:
        await message.answer("Использование: /addexp [user_id] [amount]")
        return
    
    try:
        target_id = int(args[1])
        amount = int(args[2])
    except ValueError:
        await message.answer("Неверные аргументы!")
        return
    
    new_level, leveled_up = await db.add_exp(target_id, amount)
    
    # 👇 ФИКС: Безопасно получаем результат
    result = await db.add_exp(target_id, amount)
    
    if result[0] is None:
        await message.answer("❌ Игрок не найден в базе!")
        return
        
    new_level, leveled_up = result
    
    msg_text = f"✅ Добавлено {amount} опыта игроку {target_id}"
    if leveled_up:
        msg_text += f"\n🎉 Новый уровень: {new_level}"
    
    await message.answer(msg_text)


@router.message(Command("resetuser"))
async def cmd_resetuser(message: Message):
    """Сбросить игрока (админ)"""
    if not is_admin(message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("Использование: /resetuser [user_id]")
        return
    
    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer("Неверный ID!")
        return
    
    # Сбрасываем пользователя
    await db.update_user(
        target_id,
        level=1,
        exp=0,
        exp_to_next=200,
        coins=0,
        base_hp=20,
        base_speed=10,
        base_attack=4,
        base_defense=10,
        class_points=0,
        dungeons_cleared=0,
        towers_cleared=0,
        pvp_wins=0,
        pvp_losses=0,
        is_dead=0,
        difficulty='easy',
        # 👇 ФИКС: Сбрасываем все активные статусы, чтобы вытащить игрока из зависания
        in_dungeon=0,
        in_tower=0,
        in_battle=0
    )
    
    # Очищаем инвентарь
    await db.connection.execute(
        "DELETE FROM inventory WHERE user_id = ?",
        (target_id,)
    )
    await db.connection.commit()
    
    await message.answer(f"✅ Игрок {target_id} сброшен!")


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    """Статистика бота (админ)"""
    if not is_admin(message.from_user.id):
        return
    
    # Получаем статистику
    async with db.connection.execute("SELECT COUNT(*) as count FROM users") as cursor:
        total_users = (await cursor.fetchone())['count']
    
    async with db.connection.execute("SELECT COUNT(*) as count FROM users WHERE is_dead = 1") as cursor:
        dead_users = (await cursor.fetchone())['count']
    
    async with db.connection.execute("SELECT COUNT(*) as count FROM inventory") as cursor:
        total_items = (await cursor.fetchone())['count']
    
    async with db.connection.execute(
        "SELECT COUNT(*) as count FROM dungeons WHERE is_active = 1"
    ) as cursor:
        active_dungeons = (await cursor.fetchone())['count']
    
    await message.answer(
        f"📊 {hbold('Статистика бота')}\n\n"
        f"👥 Всего игроков: {total_users}\n"
        f"💀 Мёртвых: {dead_users}\n"
        f"📦 Всего предметов: {total_items}\n"
        f"🏰 Активных подземелий: {active_dungeons}"
    )
