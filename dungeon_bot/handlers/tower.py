"""
Обработчик Башни
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from models.player import Player
from game.dungeon import TowerSystem, TowerRun
from game.battle_system import BattleSystem, BattleResult
from keyboards.inline import tower_action_keyboard, main_menu_keyboard
from utils.helpers import generate_random_item, generate_item_name
import random

router = Router()

# Хранилище активных забегов в башню
active_towers = {}


@router.message(Command("tower"))
async def cmd_tower(message: Message, custom_user_id: int = None):
    """Команда входа в Башню"""
    # 👇 ФИКС: Используем переданный ID, если он есть (для колбэков)
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    if user_data.get('is_dead'):
        await message.answer("💀 Вы мертвы!")
        return

    # 👇 ФИКС: Если игрок "в башне", но бот перезагрузился (память пуста)
    if user_data.get('in_tower') and user_id not in active_towers:
        async with db.connection.execute(
            "SELECT * FROM towers WHERE user_id = ? AND is_active = 1", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        
        if row:
            # Восстанавливаем забег из базы
            player = Player.from_db(user_data)
            tower = TowerRun(
                tower_id=row['id'],
                player=player,
                difficulty=row['difficulty'],
                current_floor=row['current_floor'],
                current_hp=row['current_hp'],
                max_hp=row['max_hp']
            )
            active_towers[user_id] = tower
            await message.answer(f"🔄 {hbold('Забег восстановлен!')}\nВы продолжаете с {tower.current_floor} этажа.")
        else:
            # Если в базе чисто, а флаг висит — сбрасываем его
            await db.update_user(user_id, in_tower=0)

    if user_data.get('in_tower'):
        tower = active_towers.get(user_id)
        await message.answer(
            f"🗼 Вы уже в Башне!\nЭтаж: {tower.current_floor}\nHP: {tower.current_hp}/{tower.max_hp}",
            reply_markup=tower_action_keyboard(tower.tower_id)
        )
        return
    
    # ... (дальше твой старый код создания нового забега) ...
    
    # Создаём забег в башню
    player = Player.from_db(user_data)
    stats = player.get_total_stats()
    
    tower = TowerRun(
        tower_id=0,
        player=player,
        difficulty=user_data.get('difficulty', 'easy'),
        current_floor=1,
        current_hp=stats.hp,
        max_hp=stats.hp
    )
    
    # Сохраняем в БД
    cursor = await db.connection.execute(
        """INSERT INTO towers (user_id, difficulty, current_hp, max_hp) 
           VALUES (?, ?, ?, ?)""",
        (user_id, tower.difficulty, stats.hp, stats.hp)
    )
    await db.connection.commit()
    tower.tower_id = cursor.lastrowid
    
    active_towers[user_id] = tower
    
    # Помечаем пользователя
    await db.update_user(user_id, in_tower=1)
    
    await message.answer(
        f"🗼 {hbold('БАШНЯ')}\n\n"
        f"Вы стоите у подножия легендарной Башни...\n"
        f"Всего этажей: {TowerSystem.TOTAL_FLOORS}\n"
        f"Ваше HP: {tower.current_hp}/{tower.max_hp}\n\n"
        f"{hbold('Этаж 1')}\n"
        f"Вперёд, к вершине!",
        reply_markup=tower_action_keyboard(tower.tower_id)
    )


@router.callback_query(F.data.startswith("tower:"))
async def tower_action(callback: CallbackQuery):
    """Обработка действий в Башне"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer("Ошибка!")
        return
    
    tower_id = int(data[1])
    action = data[2]
    
    user_data = await db.get_user(user_id)
    if not user_data:
        await callback.answer("Ошибка!")
        return
    
    tower = active_towers.get(user_id)
    if not tower:
        await callback.answer("Башня не найдена!")
        return
    
    if action == "up":
        await handle_tower_up(callback, user_id, user_data, tower)
    elif action == "heal":
        await handle_tower_heal(callback, user_id, user_data, tower)
    elif action == "leave":
        await handle_tower_leave(callback, user_id, user_data, tower)


async def handle_tower_up(callback: CallbackQuery, user_id: int, user_data: dict, tower):
    """Подняться на этаж выше - бой"""
    enemy = tower.get_current_enemy()
    
    if not enemy:
        await callback.answer("Ошибка!")
        return
    
    # Проводим бой
    player = Player.from_db(user_data)
    battle = BattleSystem(player, enemy, tower.difficulty)
    
    battle.state.player_hp = tower.current_hp
    battle.state.player_max_hp = tower.max_hp
    
    battle_state = battle.run_full_battle()
    
    tower.current_hp = max(0, battle_state.player_hp)
    
    # Формируем лог боя
    battle_log = ""
    for log in battle_state.logs[:3]:
        battle_log += f"{log.message}\n"
    
    if battle_state.result == BattleResult.VICTORY:
        # Награды за этаж
        exp_reward, coin_reward = TowerSystem.get_floor_rewards(tower.current_floor, tower.difficulty)
        
        tower.exp_gained += exp_reward
        tower.coins_gained += coin_reward
        
        await db.add_exp(user_id, exp_reward)
        await db.add_coins(user_id, coin_reward)
        
        # Обновляем в БД
        await db.connection.execute(
            "UPDATE towers SET current_hp = ?, exp_gained = ?, coins_gained = ? WHERE id = ?",
            (tower.current_hp, tower.exp_gained, tower.coins_gained, tower.tower_id)
        )
        await db.connection.commit()
        
        # Проверяем, пройдена ли башня
        if tower.current_floor >= TowerSystem.TOTAL_FLOORS:
            await complete_tower(callback, user_id, user_data, tower, success=True)
            return
        
        # Поднимаемся выше
        tower.advance_floor()
        
        await db.connection.execute(
            "UPDATE towers SET current_floor = ? WHERE id = ?",
            (tower.current_floor, tower.tower_id)
        )
        await db.connection.commit()
        
        floor_type = TowerSystem.get_floor_type(tower.current_floor)
        type_names = {
            'guardian': 'Страж',
            'keeper': '🔮 Хранитель',
            'ego': '☠️ ЭГО БАШНИ'
        }
        
        victory_text = (
            f"🗼 {hbold('БАШНЯ')}\n\n"
            f"⚔️ {hbold('Победа!')}\n"
            f"{battle_log}\n"
            f"⭐ +{exp_reward} опыта\n"
            f"💵 +{coin_reward} монет\n\n"
            f"{hbold(f'Этаж {tower.current_floor}/{TowerSystem.TOTAL_FLOORS}')}\n"
            f"Следующий: {type_names.get(floor_type, 'Монстр')}\n\n"
            f"HP: {tower.current_hp}/{tower.max_hp}"
        )
        
        await callback.message.edit_text(
            victory_text,
            reply_markup=tower_action_keyboard(tower.tower_id)
        )
        
    else:
        # Поражение
        await callback.message.edit_text(
            f"🗼 {hbold('БАШНЯ')}\n\n"
            f"💀 {hbold('ПОРАЖЕНИЕ')}\n\n"
            f"{battle_log}\n"
            f"Вы пали на этаже {tower.current_floor}..."
        )
        await complete_tower(callback, user_id, user_data, tower, success=False)
    
    await callback.answer()


async def handle_tower_heal(callback: CallbackQuery, user_id: int, user_data: dict, tower):
    """Использовать зелье в Башне"""
    async with db.connection.execute(
        "SELECT quantity FROM consumables WHERE user_id = ? AND item_type = ?",
        (user_id, 'heal_potion')
    ) as cursor:
        row = await cursor.fetchone()
    
    if not row or row['quantity'] <= 0:
        await callback.answer("❌ Нет зелий!", show_alert=True)
        return
    
    await db.connection.execute(
        "UPDATE consumables SET quantity = quantity - 1 WHERE user_id = ? AND item_type = ?",
        (user_id, 'heal_potion')
    )
    await db.connection.commit()
    
    tower.current_hp = tower.max_hp
    await db.connection.execute(
        "UPDATE towers SET current_hp = ? WHERE id = ?",
        (tower.current_hp, tower.tower_id)
    )
    await db.connection.commit()
    
    await callback.message.edit_text(
        f"🗼 {hbold('БАШНЯ')}\n\n"
        f"🧪 Здоровье восстановлено!\n\n"
        f"{hbold(f'Этаж {tower.current_floor}/{TowerSystem.TOTAL_FLOORS}')}\n"
        f"HP: {tower.current_hp}/{tower.max_hp}",
        reply_markup=tower_action_keyboard(tower.tower_id)
    )
    await callback.answer()


async def handle_tower_leave(callback: CallbackQuery, user_id: int, user_data: dict, tower):
    """Покинуть Башню"""
    exp_reward = tower.exp_gained // 2
    coin_reward = tower.coins_gained // 2
    
    if exp_reward > 0 or coin_reward > 0:
        await db.add_exp(user_id, exp_reward)
        await db.add_coins(user_id, coin_reward)
        rewards_text = f"\n💰 Получено (х0.5):\n⭐ +{exp_reward} опыта\n💵 +{coin_reward} монет"
    else:
        rewards_text = ""
    
    await callback.message.edit_text(
        f"🗼 {hbold('БАШНЯ')}\n\n"
        f"🏃 Вы покинули Башню.{rewards_text}\n\n"
        f"До этажа {tower.current_floor}",
        reply_markup=main_menu_keyboard()
    )
    
    await db.connection.execute(
        "UPDATE towers SET is_active = 0 WHERE id = ?",
        (tower.tower_id,)
    )
    await db.connection.commit()
    await db.update_user(user_id, in_tower=0)
    
    if user_id in active_towers:
        del active_towers[user_id]
    
    await callback.answer()


async def complete_tower(callback: CallbackQuery, user_id: int, user_data: dict, 
                        tower, success: bool):
    """Завершить забег в Башню"""
    if success:
        # Награды за прохождение
        rewards = TowerSystem.get_tower_clear_rewards(tower.difficulty)
        
        await db.add_exp(user_id, rewards['exp'])
        await db.add_coins(user_id, rewards['coins'])
        
        # Классовые очки
        await db.update_user(
            user_id,
            class_points=user_data.get('class_points', 0) + rewards['class_points']
        )
        
        # Генерируем предметы
        for i in range(rewards['items']):
            item_type = random.choice(['weapon', 'armor', 'artifact', 'active_skill', 'passive_skill'])
            rarity = random.choice(['rare', 'rare', 'class', 'conceptual']) if tower.difficulty == 'realistic' else random.choice(['rare', 'class'])
            
            item = generate_random_item(item_type, rarity, tower.player.level)
            item['name'] = generate_item_name(item_type, rarity)
            
            # 👇 ФИКС: Без описания база данных выдаст ошибку!
            item['description'] = f"Легендарный трофей с вершин Башни 🗼"
            
            item['item_id'] = f"{item_type}_{user_id}_{random.randint(1000, 9999)}"
            
            await db.create_item(**item)
            await db.add_item_to_inventory(user_id, item['item_id'])
            loot_text += f"• {item['name']}\n"
        
        await db.update_user(
            user_id,
            towers_cleared=user_data.get('towers_cleared', 0) + 1,
            in_tower=0
        )
        
        await callback.message.answer(
            f"🎉 {hbold('БАШНЯ ПРОЙДЕНА!')}\n\n"
            f"⭐ Опыт: +{rewards['exp']}\n"
            f"💵 Монеты: +{rewards['coins']}\n"
            f"🎯 Класс. очки: +{rewards['class_points']}\n\n"
            f"🎁 Предметы:\n{loot_text}\n"
            f"Вы покорили Башню!",
            reply_markup=main_menu_keyboard()
        )
    else:
        if tower.difficulty == 'realistic' and user_data.get('difficulty') == 'realistic':
            await db.update_user(user_id, is_dead=1, in_tower=0)
            await callback.message.answer(
                f"💀 {hbold('ВЫ ПАЛИ В БАШНЕ')}\n\n"
                f"Ваш персонаж потерян...\n"
                f"Начните новую игру с /start",
                reply_markup=main_menu_keyboard()
            )
        else:
            await db.update_user(user_id, in_tower=0)
            await callback.message.answer(
                f"💀 {hbold('Поражение в Башне')}\n\n"
                f"Вы потерпели поражение...\n"
                f"Но можете попробовать снова!",
                reply_markup=main_menu_keyboard()
            )
    
    await db.connection.execute(
        "UPDATE towers SET is_active = 0 WHERE id = ?",
        (tower.tower_id,)
    )
    await db.connection.commit()
    
    if user_id in active_towers:
        del active_towers[user_id]


@router.callback_query(F.data == "menu:tower")
async def tower_menu_callback(callback: CallbackQuery):
    """Башня из меню"""
    # 👇 ФИКС: Передаем реальный ID игрока, а не ID бота
    await cmd_tower(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()
