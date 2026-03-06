"""
Обработчик подземелий
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold
import random
import time
from database.models import db
from models.player import Player
from models.enemy import Enemy
from game.dungeon import DungeonSystem, DungeonRoomType
from game.battle_system import BattleSystem, BattleResult
from keyboards.inline import dungeon_action_keyboard, main_menu_keyboard
from utils.helpers import generate_random_item, generate_item_name

router = Router()

# Хранилище активных подземелий (в памяти для быстрого доступа)
active_dungeons = {}


@router.message(Command("dungeon"))
async def cmd_dungeon(message: Message, custom_user_id: int = None):
    """Команда входа в подземелье"""
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    if user_data.get('is_dead'):
        await message.answer("💀 Вы мертвы! Начните новую игру с /start")
        return
    
    if user_data.get('in_dungeon'):
        await message.answer("⚔️ Вы уже в подземелье! Используйте кнопки для действий.")
        return
    
    # Проверяем, есть ли активное подземелье в БД
    active_db_dungeon = await db.get_active_dungeon(user_id)
    if active_db_dungeon:
        await message.answer("⚔️ У вас есть незавершённое подземелье!")
        return
    
    # Создаём новое подземелье
    player = Player.from_db(user_data)
    dungeon = DungeonSystem.generate_dungeon(player, user_data.get('difficulty', 'easy'))
    
    # Сохраняем в БД
    stats = player.get_total_stats()
    dungeon_id = await db.create_dungeon_run(
        user_id=user_id,
        difficulty=user_data.get('difficulty', 'easy'),
        max_hp=stats.hp
    )
    
    dungeon.dungeon_id = dungeon_id
    active_dungeons[user_id] = dungeon
    
    # Помечаем пользователя как находящегося в подземелье
    await db.update_user(user_id, in_dungeon=1)
    
    await message.answer(
        f"🏰 {hbold('Подземелье')}\n\n"
        f"Вы входите в тёмное подземелье...\n"
        f"Всего комнат: {len(dungeon.rooms)}\n"
        f"Ваше HP: {dungeon.current_hp}/{dungeon.max_hp}\n\n"
        f"{hbold('Комната 1/10')}\n"
        f"Готовы к приключению?",
        reply_markup=dungeon_action_keyboard(dungeon_id)
    )


@router.callback_query(F.data.startswith("dungeon:"))
async def dungeon_action(callback: CallbackQuery):
    """Обработка действий в подземелье"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer("Ошибка!")
        return
    
    dungeon_id = int(data[1])
    action = data[2]
    
    user_data = await db.get_user(user_id)
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    # Получаем подземелье
    dungeon = active_dungeons.get(user_id)
    if not dungeon:
        # Пробуем восстановить из БД
        db_dungeon = await db.get_active_dungeon(user_id)
        if not db_dungeon:
            await callback.answer("Подземелье не найдено!")
            return
        
        # Пересоздаём объект
        player = Player.from_db(user_data)
        dungeon = DungeonSystem.generate_dungeon(player, user_data.get('difficulty', 'easy'))
        dungeon.dungeon_id = dungeon_id
        dungeon.current_hp = db_dungeon['current_hp']
        dungeon.max_hp = db_dungeon['max_hp']
        dungeon.current_room_idx = db_dungeon['current_room'] - 1
        active_dungeons[user_id] = dungeon
    
    if action == "continue":
        await handle_continue(callback, user_id, user_data, dungeon)
    elif action == "heal":
        await handle_heal(callback, user_id, user_data, dungeon)
    elif action == "leave":
        await handle_leave(callback, user_id, user_data, dungeon)


async def handle_continue(callback: CallbackQuery, user_id: int, user_data: dict, dungeon):
    """Продолжить - бой с врагом"""
    current_room = dungeon.get_current_room()
    
    if not current_room:
        # Подземелье завершено
        await complete_dungeon(callback, user_id, user_data, dungeon, success=True)
        return
    
    if current_room.is_cleared:
        # Комната уже пройдена, идём дальше
        if dungeon.advance_room():
            await db.update_dungeon(
                dungeon.dungeon_id,
                current_room=dungeon.current_room_idx + 1
            )
            next_room = dungeon.get_current_room()
            await callback.message.edit_text(
                f"🏰 {hbold('Подземелье')}\n\n"
                f"Вы проходите в следующую комнату...\n\n"
                f"{hbold(f'Комната {next_room.room_num}/10')}\n"
                f"HP: {dungeon.current_hp}/{dungeon.max_hp}\n\n"
                f"Что будете делать?",
                reply_markup=dungeon_action_keyboard(dungeon.dungeon_id)
            )
        else:
            await complete_dungeon(callback, user_id, user_data, dungeon, success=True)
        await callback.answer()
        return
    
    # Начинаем бой
    if not current_room.enemy:
        current_room.is_cleared = True
        if dungeon.advance_room():
            await db.update_dungeon(
                dungeon.dungeon_id,
                current_room=dungeon.current_room_idx + 1
            )
            await callback.message.edit_text(
                f"🏰 {hbold('Подземелье')}\n\n"
                f"Комната пуста...\n\n"
                f"{hbold(f'Комната {dungeon.current_room_idx + 1}/10')}\n"
                f"HP: {dungeon.current_hp}/{dungeon.max_hp}",
                reply_markup=dungeon_action_keyboard(dungeon.dungeon_id)
            )
        await callback.answer()
        return
    
    # Проводим бой
    player = Player.from_db(user_data)
    battle = BattleSystem(player, current_room.enemy, dungeon.difficulty)
    
    # Обновляем HP игрока для боя
    battle.state.player_hp = dungeon.current_hp
    battle.state.player_max_hp = dungeon.max_hp
    
    # Проводим бой
    battle_state = battle.run_full_battle()
    
    # Обновляем HP игрока
    dungeon.current_hp = max(0, battle_state.player_hp)
    
    # Формируем лог боя
    battle_log = ""
    for log in battle_state.logs[:5]:  # Показываем последние 5 раундов
        battle_log += f"{log.message}\n"
    
    if len(battle_state.logs) > 5:
        battle_log += f"... и ещё {len(battle_state.logs) - 5} раундов\n"
    
    if battle_state.result == BattleResult.VICTORY:
        # Победа!
        current_room.is_cleared = True
        
        # Награды
        exp_reward = battle_state.exp_gained
        coin_reward = battle_state.coins_gained
        
        dungeon.add_rewards(exp_reward, coin_reward)
        
        # Добавляем опыт игроку
        await db.add_exp(user_id, exp_reward)
        await db.add_coins(user_id, coin_reward)
        
        # Обновляем HP в БД
        await db.update_dungeon(dungeon.dungeon_id, current_hp=dungeon.current_hp)
        
        # Генерируем лут для босса
        loot_text = ""
        if current_room.room_type == DungeonRoomType.BOSS:
            loot_items = DungeonSystem.generate_loot(current_room.room_type, player.level)
            for loot in loot_items:
                item_type = random.choice(['weapon', 'armor', 'artifact', 'active_skill', 'passive_skill'])
                item = generate_random_item(item_type, loot['rarity'], loot['level'])
                item['name'] = generate_item_name(item_type, loot['rarity'])
                item['item_id'] = f"{item_type}_{user_id}_{int(__import__('time').time())}"
                
                await db.create_item(**item)
                await db.add_item_to_inventory(user_id, item['item_id'])
                loot_text += f"• {item['name']} ({loot['rarity']})\n"
        
        victory_text = (
            f"🏰 {hbold('Подземелье')}\n\n"
            f"⚔️ {hbold('Бой окончен!')}\n\n"
            f"{battle_log}\n"
            f"🎉 {hbold('ПОБЕДА!')}\n\n"
            f"💰 Награды:\n"
            f"⭐ Опыт: +{exp_reward}\n"
            f"💵 Монеты: +{coin_reward}\n"
        )
        
        if loot_text:
            victory_text += f"\n🎁 Лут:\n{loot_text}"
        
        victory_text += f"\nHP: {dungeon.current_hp}/{dungeon.max_hp}"
        
        # Проверяем, пройдено ли подземелье
        if current_room.room_type == DungeonRoomType.BOSS:
            # Босс побеждён - подземелье пройдено
            await callback.message.edit_text(victory_text)
            await complete_dungeon(callback, user_id, user_data, dungeon, success=True)
        else:
            # Продолжаем
            victory_text += "\n\nПродолжить путешествие?"
            await callback.message.edit_text(
                victory_text,
                reply_markup=dungeon_action_keyboard(dungeon.dungeon_id)
            )
        
    else:
        # Поражение
        await callback.message.edit_text(
            f"🏰 {hbold('Подземелье')}\n\n"
            f"⚔️ {hbold('Бой окончен!')}\n\n"
            f"{battle_log}\n"
            f"💀 {hbold('ПОРАЖЕНИЕ')}\n\n"
            f"Вы пали в бою..."
        )
        await complete_dungeon(callback, user_id, user_data, dungeon, success=False)
    
    await callback.answer()


async def handle_heal(callback: CallbackQuery, user_id: int, user_data: dict, dungeon):
    """Использовать зелье исцеления"""
    # Проверяем наличие зелий
    async with db.connection.execute(
        "SELECT quantity FROM consumables WHERE user_id = ? AND item_type = ?",
        (user_id, 'heal_potion')
    ) as cursor:
        row = await cursor.fetchone()
    
    if not row or row['quantity'] <= 0:
        await callback.answer("❌ У вас нет зелий исцеления!", show_alert=True)
        return
    
    # Используем зелье
    await db.connection.execute(
        "UPDATE consumables SET quantity = quantity - 1 WHERE user_id = ? AND item_type = ?",
        (user_id, 'heal_potion')
    )
    await db.connection.commit()
    
    # Восстанавливаем HP
    dungeon.current_hp = dungeon.max_hp
    await db.update_dungeon(dungeon.dungeon_id, current_hp=dungeon.current_hp)
    
    await callback.message.edit_text(
        f"🏰 {hbold('Подземелье')}\n\n"
        f"🧪 {hbold('Исцеление!')}\n"
        f"Ваше здоровье полностью восстановлено!\n\n"
        f"HP: {dungeon.current_hp}/{dungeon.max_hp}\n\n"
        f"Что дальше?",
        reply_markup=dungeon_action_keyboard(dungeon.dungeon_id)
    )
    await callback.answer("Здоровье восстановлено!")


async def handle_leave(callback: CallbackQuery, user_id: int, user_data: dict, dungeon):
    """Покинуть подземелье"""
    # Получаем награды с уменьшением в 2 раза
    exp_reward = dungeon.exp_gained // 2
    coin_reward = dungeon.coins_gained // 2
    
    if exp_reward > 0 or coin_reward > 0:
        await db.add_exp(user_id, exp_reward)
        await db.add_coins(user_id, coin_reward)
        rewards_text = f"\n💰 Получено (х0.5):\n⭐ Опыт: +{exp_reward}\n💵 Монеты: +{coin_reward}"
    else:
        rewards_text = ""
    
    await callback.message.edit_text(
        f"🏰 {hbold('Подземелье')}\n\n"
        f"🏃 Вы покинули подземелье.{rewards_text}\n\n"
        f"Безопасность превыше всего!",
        reply_markup=main_menu_keyboard()
    )
    
    # Завершаем подземелье
    await db.update_dungeon(dungeon.dungeon_id, is_active=0)
    await db.update_user(user_id, in_dungeon=0)
    
    if user_id in active_dungeons:
        del active_dungeons[user_id]
    
    await callback.answer()


async def complete_dungeon(callback: CallbackQuery, user_id: int, user_data: dict, 
                          dungeon, success: bool):
    """Завершить подземелье"""
    if success:
        # Награда за прохождение
        diff_settings = dungeon.difficulty
        clear_rewards = {
            'easy': 250,
            'normal': 750,
            'hard': 1250,
            'realistic': 2500
        }
        clear_exp = clear_rewards.get(diff_settings, 250)
        
        await db.add_exp(user_id, clear_exp)
        
        # Обновляем статистику
        await db.update_user(
            user_id,
            dungeons_cleared=user_data.get('dungeons_cleared', 0) + 1,
            in_dungeon=0
        )
        
        await callback.message.answer(
            f"🎉 {hbold('Подземелье пройдено!')}\n\n"
            f"⭐ Бонус за прохождение: +{clear_exp} опыта!\n\n"
            f"Отличная работа, искатель приключений!",
            reply_markup=main_menu_keyboard()
        )
    else:
        # Поражение
        diff_settings = dungeon.difficulty
        
        if diff_settings == 'realistic' and user_data.get('difficulty') == 'realistic':
            # Перманентная смерть
            await db.update_user(user_id, is_dead=1, in_dungeon=0)
            
            await callback.message.answer(
                f"💀 {hbold('ВЫ ПАЛИ')}\n\n"
                f"В реалистичном режиме смерть перманентна...\n"
                f"Ваш персонаж потерян навсегда.\n\n"
                f"Начните новую игру с /start",
                reply_markup=main_menu_keyboard()
            )
        else:
            await db.update_user(user_id, in_dungeon=0)
            
            await callback.message.answer(
                f"💀 {hbold('Поражение')}\n\n"
                f"Вы потерпели поражение в подземелье...\n"
                f"Но можете попробовать снова!",
                reply_markup=main_menu_keyboard()
            )
    
    # Закрываем подземелье
    await db.update_dungeon(dungeon.dungeon_id, is_active=0)
    
    if user_id in active_dungeons:
        del active_dungeons[user_id]


@router.callback_query(F.data == "menu:dungeon")
async def dungeon_menu_callback(callback: CallbackQuery):
    """Подземелье из меню"""
    await cmd_dungeon(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()