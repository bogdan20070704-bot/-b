"""
Обработчик профиля и персонажа
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from models.player import Player
from keyboards.inline import (
    profile_keyboard, class_point_spending_keyboard,
    gamemode_change_keyboard, main_menu_keyboard
)
from utils.helpers import get_rank_name, get_next_rank_level

router = Router()


@router.message(Command("profile"))
async def cmd_profile(message: Message, custom_user_id: int = None):
    """Команда профиля"""
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    player = Player.from_db(user_data)
    
    rank_name = get_rank_name(player.level)
    next_rank = get_next_rank_level(player.level)
    
    profile_text = f"""
╔══════════════════════════════════════╗
║ 👤 {hbold(player.first_name or player.username or 'Игрок')}
╠══════════════════════════════════════╣
║ 🏆 Уровень: {hbold(player.level)}
║ ⭐ Опыт: {player.exp}/{player.exp_to_next}
║ 💰 Монеты: {hbold(player.coins)}
║ 🎮 Режим: {hbold(user_data.get('difficulty', 'easy'))}
╠══════════════════════════════════════╣
║ 🏅 Ранг: {hbold(rank_name)}
"""
    
    if next_rank:
        profile_text += f"║ ⬆️ Следующий ранг: {hbold(f'Lv.{next_rank}')}\n"
    
    stats = player.get_total_stats()
    profile_text += f"""╠══════════════════════════════════════╣
║ 📊 Характеристики:
║ ❤️ HP: {stats.hp}/{stats.max_hp}
║ ⚡ Скорость: {stats.speed}
║ ⚔️ Атака: {stats.attack}
║ 🛡️ Защита: {stats.defense}
╠══════════════════════════════════════╣
║ 📈 Статистика:
║ 🏰 Подземелий: {player.dungeons_cleared}
║ 🗼 Башен: {player.towers_cleared}
║ ⚔️ PvP: {player.pvp_wins}W/{player.pvp_losses}L
║ 🎯 Класс. очков: {player.class_points}
║ 💬 Сообщений: {user_data.get('total_messages', 0)}
"""
    
    if player.pet:
        profile_text += f"╠══════════════════════════════════════╣\n"
        profile_text += f"║ 🐾 Питомец: {player.pet.name} (Lv.{player.pet.level})\n"
    
    profile_text += "╚══════════════════════════════════════╝"
    
    await message.answer(profile_text, reply_markup=profile_keyboard())


@router.callback_query(F.data == "menu:profile")
async def profile_callback(callback: CallbackQuery):
    """Профиль из меню"""
    await cmd_profile(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "profile:stats")
async def profile_stats(callback: CallbackQuery):
    """Детальная статистика"""
    user_id = callback.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    stats_text = f"""
{hbold('📊 Детальная статистика:')}

{hbold('📈 Прогресс:')}
• Уровень: {user_data.get('level', 1)}
• Опыт: {user_data.get('exp', 0)}/{user_data.get('exp_to_next', 200)}
• Всего сообщений: {user_data.get('total_messages', 0)}

{hbold('⚔️ Бои:')}
• Подземелий пройдено: {user_data.get('dungeons_cleared', 0)}
• Башен пройдено: {user_data.get('towers_cleared', 0)}
• PvP побед: {user_data.get('pvp_wins', 0)}
• PvP поражений: {user_data.get('pvp_losses', 0)}
• Боссов убито: {user_data.get('bosses_killed', 0)}

{hbold('💰 Экономика:')}
• Монет: {user_data.get('coins', 0)}
• Классовых очков: {user_data.get('class_points', 0)}
• Потрачено очков: {user_data.get('class_points_spent', 0)}
"""
    
    await callback.message.edit_text(stats_text, reply_markup=profile_keyboard())
    await callback.answer()


@router.callback_query(F.data == "profile:deck")
async def profile_deck(callback: CallbackQuery):
    """Показать колоду"""
    user_id = callback.from_user.id
    equipment = await db.get_equipment(user_id)
    inventory = await db.get_inventory(user_id)
    
    deck_text = f"{hbold('🃏 Ваша колода:')}\n\n"
    
    slots = [
        ('weapon', '⚔️ Оружие'),
        ('armor', '🛡️ Броня'),
        ('artifact', '💎 Артефакт'),
        ('active_skill', '🔥 Активная способность'),
        ('passive_skill', '✨ Пассивная способность')
    ]
    
    for slot_key, slot_name in slots:
        item_id = equipment.get(f"{slot_key}_id")
        if item_id:
            # Находим предмет в инвентаре
            item = next((i for i in inventory if i['item_id'] == item_id), None)
            if item:
                deck_text += f"{slot_name}:\n{item['name']} ({item['rarity']})\n\n"
            else:
                deck_text += f"{slot_name}: ❌\n\n"
        else:
            deck_text += f"{slot_name}: ❌ (пусто)\n\n"
    
    await callback.message.edit_text(deck_text, reply_markup=profile_keyboard())
    await callback.answer()


@router.callback_query(F.data == "profile:pet")
async def profile_pet(callback: CallbackQuery):
    """Информация о питомце"""
    user_id = callback.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    pet_level = user_data.get('pet_level', 0)
    
    if pet_level == 0:
        pet_text = f"""
{hbold('🐾 Питомец')}

У вас пока нет питомца!

{hbold('Как получить:')}
Победите Монарха Магии (уровень 50)
и получите питомца в награду!

{hbold('Что даёт питомец:')}
• Бонусы к HP и Атаке
• Может ходить в /petburrow
• Помогает в боях
"""
    else:
        pet_text = f"""
{hbold('🐾 Ваш питомец')}

Имя: {user_data.get('pet_name', 'Питомец')}
Уровень: {pet_level}
❤️ HP бонус: +{user_data.get('pet_hp', 0)}
⚔️ Атака бонус: +{user_data.get('pet_attack', 0)}

{hbold('Команды:')}
/petburrow - Отправить в нору
"""
    
    await callback.message.edit_text(pet_text, reply_markup=profile_keyboard())
    await callback.answer()


@router.callback_query(F.data == "profile:settings")
async def profile_settings(callback: CallbackQuery):
    """Настройки профиля"""
    user_id = callback.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    settings_text = f"""
{hbold('⚙️ Настройки')}

Текущий режим: {user_data.get('difficulty', 'easy')}

{hbold('Доступные действия:')}
"""
    
    keyboard = [
        [
            {"text": "🎮 Сменить режим", "callback_data": "gamemode:change"}
        ],
        [
            {"text": "🎯 Потратить класс. очки", "callback_data": "classpoint:menu"}
        ],
        [
            {"text": "🔙 Назад", "callback_data": "menu:profile"}
        ]
    ]
    
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    
    inline_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎮 Сменить режим", callback_data="gamemode:change")],
        [InlineKeyboardButton(text="🎯 Потратить класс. очки", callback_data="classpoint:menu")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:profile")]
    ])
    
    await callback.message.edit_text(settings_text, reply_markup=inline_kb)
    await callback.answer()


@router.callback_query(F.data == "gamemode:change")
async def gamemode_change(callback: CallbackQuery):
    """Смена режима"""
    user_id = callback.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    current_diff = user_data.get('difficulty', 'easy')
    
    # Проверяем, можно ли менять режим
    if current_diff == 'realistic':
        await callback.answer("❌ В реалистичном режиме нельзя менять сложность!", show_alert=True)
        return
    
    await callback.message.edit_text(
        f"{hbold('🎮 Смена режима')}\n\n"
        f"Текущий: {current_diff}\n\n"
        f"Выберите новый режим:",
        reply_markup=gamemode_change_keyboard(current_diff)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("gamemode:"))
async def gamemode_selected(callback: CallbackQuery):
    """Выбран новый режим"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 2 or data[1] == 'change':
        return
    
    new_difficulty = data[1]
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    current_diff = user_data.get('difficulty', 'easy')
    
    # Проверяем ограничения
    if current_diff == 'realistic':
        await callback.answer("❌ Нельзя менять режим с реалистичного!", show_alert=True)
        return
    
    if new_difficulty == 'realistic':
        await callback.answer("❌ Нельзя перейти на реалистичный режим!", show_alert=True)
        return
    
    # Меняем режим
    await db.update_user(user_id, difficulty=new_difficulty)
    
    await callback.message.edit_text(
        f"✅ {hbold('Режим изменён!')}\n\n"
        f"Новый режим: {new_difficulty}\n\n"
        f"Используйте /profile для просмотра",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer(f"Режим изменён на: {new_difficulty}")


@router.callback_query(F.data == "classpoint:menu")
async def classpoint_menu(callback: CallbackQuery):
    """Меню траты классовых очков"""
    user_id = callback.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    class_points = user_data.get('class_points', 0)
    
    if class_points <= 0:
        await callback.answer("❌ У вас нет классовых очков!", show_alert=True)
        return
    
    await callback.message.edit_text(
        f"{hbold('🎯 Классовые очки')}\n\n"
        f"Доступно: {hbold(str(class_points))}\n\n"
        f"Выберите характеристику для улучшения (+50%):",
        reply_markup=class_point_spending_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("classpoint:"))
async def classpoint_spent(callback: CallbackQuery):
    """Трата классового очка"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 2 or data[1] == 'menu':
        return
    
    stat = data[1]
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    class_points = user_data.get('class_points', 0)
    
    if class_points <= 0:
        await callback.answer("❌ Недостаточно очков!", show_alert=True)
        return
    
    # Улучшаем характеристику на 50%
    stat_mapping = {
        'hp': 'base_hp',
        'speed': 'base_speed',
        'attack': 'base_attack',
        'defense': 'base_defense'
    }
    
    db_field = stat_mapping.get(stat)
    if not db_field:
        await callback.answer("Ошибка!")
        return
    
    current_value = user_data.get(db_field, 0)
    new_value = int(current_value * 1.5)
    
    await db.update_user(
        user_id,
        class_points=class_points - 1,
        class_points_spent=user_data.get('class_points_spent', 0) + 1,
        **{db_field: new_value}
    )
    
    stat_names = {
        'hp': '❤️ Здоровье',
        'speed': '⚡ Скорость',
        'attack': '⚔️ Атака',
        'defense': '🛡️ Защита'
    }
    
    await callback.message.edit_text(
        f"✅ {hbold('Улучшено!')}\n\n"
        f"{stat_names.get(stat, stat)}: {current_value} → {new_value}\n\n"
        f"Осталось очков: {class_points - 1}",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer("Характеристика улучшена!")
