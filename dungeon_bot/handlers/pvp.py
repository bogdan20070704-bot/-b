"""
Обработчик PvP боёв
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from models.player import Player
from game.battle_system import PvPBattle, BattleResult
from keyboards.inline import pvp_challenge_keyboard, main_menu_keyboard
from utils.helpers import generate_random_item, generate_item_name
from config.settings import settings
import random

router = Router()

# Активные вызовы: {opponent_id: challenger_id}
pending_challenges = {}

# Активные бои: {user_id: battle_data}
active_pvp = {}


@router.message(Command("battle"))
async def cmd_battle(message: Message):
    """Команда PvP вызова"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    if user_data.get('is_dead'):
        await message.answer("💀 Вы мертвы!")
        return
    
    # Проверяем аргументы
    args = message.text.split()
    if len(args) < 2:
        await message.answer(
            f"⚔️ {hbold('PvP Бой')}\n\n"
            f"Использование: /battle @username\n"
            f"Или: /battle [user_id]\n\n"
            f"Отправьте вызов другому игроку!"
        )
        return
    
    target = args[1]
    
    # Получаем ID оппонента
    # 👇 НОВЫЙ БЛОК: Проверяем, ответил ли пользователь на сообщение
    if message.reply_to_message:
        # Защита от вызова ботов на дуэль
        if message.reply_to_message.from_user.is_bot:
            await message.answer("❌ Нельзя вызвать бота на бой!")
            return
        
        # Получаем ID из сообщения, на которое ответили
        opponent_id = message.reply_to_message.from_user.id
        
    else:
        # Если это не ответ, тогда проверяем текст (старый способ)
        args = message.text.split()
        if len(args) < 2:
            await message.answer(
                f"⚔️ {hbold('PvP Бой')}\n\n"
                f"Использование: /battle @username\n"
                f"Или: /battle [user_id]\n"
                f"Или: просто ответьте на сообщение игрока командой /battle\n\n"
                f"Отправьте вызов другому игроку!"
            )
            return
        
        target = args[1]
        
        # Получаем ID оппонента
        if target.startswith('@'):
            username = target[1:]
            async with db.connection.execute(
                "SELECT user_id FROM users WHERE username = ? AND is_dead = 0",
                (username,)
            ) as cursor:
                row = await cursor.fetchone()
            
            if not row:
                await message.answer(f"❌ Игрок {target} не найден в базе!")
                return
            
            opponent_id = row['user_id']
        else:
            try:
                opponent_id = int(target)
            except ValueError:
                await message.answer("❌ Неверный формат! Используйте @username, ID или ответьте на сообщение.")
                return
    # 👆 КОНЕЦ НОВОГО БЛОКА
    
    if opponent_id == user_id:
        await message.answer("❌ Нельзя вызвать самого себя!")
        return
    
    # Проверяем оппонента
    opponent_data = await db.get_user(opponent_id)
    if not opponent_data:
        await message.answer("❌ Игрок не найден!")
        return
    
    if opponent_data.get('is_dead'):
        await message.answer("💀 Этот игрок мёртв!")
        return
    
    # Создаём вызов
    pending_challenges[opponent_id] = {
        'challenger_id': user_id,
        'challenger_name': user_data.get('first_name') or user_data.get('username', 'Игрок'),
        'opponent_name': opponent_data.get('first_name') or opponent_data.get('username', 'Игрок')
    }
    
    await message.answer(
        f"⚔️ {hbold('Вызов отправлен!')}\n\n"
        f"Вы бросили вызов {hbold(opponent_data.get('first_name') or opponent_data.get('username', 'Игрок'))}\n"
        f"Ожидайте ответа..."
    )
    
    # Отправляем вызов оппоненту
    await message.bot.send_message(
        opponent_id,
        f"⚔️ {hbold('Вам бросили вызов!')}\n\n"
        f"{hbold(user_data.get('first_name') or user_data.get('username', 'Игрок'))} хочет сразиться с вами!\n\n"
        f"Ваш уровень: {opponent_data.get('level', 1)}\n"
        f"Уровень соперника: {user_data.get('level', 1)}",
        reply_markup=pvp_challenge_keyboard(user_id)
    )


@router.callback_query(F.data.startswith("pvp_challenge:"))
async def pvp_challenge_response(callback: CallbackQuery):
    """Ответ на PvP вызов"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer("Ошибка!")
        return
    
    challenger_id = int(data[1])
    response = data[2]
    
    # Проверяем, есть ли активный вызов
    challenge = pending_challenges.get(user_id)
    if not challenge or challenge['challenger_id'] != challenger_id:
        await callback.answer("Вызов устарел!")
        return
    
    if response == "decline":
        del pending_challenges[user_id]
        await callback.message.edit_text(
            f"❌ {hbold('Вызов отклонён')}\n\n"
            f"Вы отклонили вызов на поединок."
        )
        
        # Уведомляем вызывающего
        await callback.bot.send_message(
            challenger_id,
            f"❌ {hbold('Вызов отклонён')}\n\n"
            f"{challenge['opponent_name']} отклонил ваш вызов."
        )
        await callback.answer()
        return
    
    if response == "accept":
        del pending_challenges[user_id]
        
        # Загружаем данные обоих игроков
        challenger_data = await db.get_user(challenger_id)
        opponent_data = await db.get_user(user_id)
        
        if not challenger_data or not opponent_data:
            await callback.answer("Ошибка загрузки данных!")
            return
        
        # Создаём бой
        player1 = Player.from_db(challenger_data)
        player2 = Player.from_db(opponent_data)
        
        difficulty = challenger_data.get('difficulty', 'normal')
        battle = PvPBattle(player1, player2, difficulty)
        
        # Проводим бой
        battle_state = battle.run_full_battle()
        
        # Определяем победителя
        if battle_state.result == BattleResult.VICTORY:
            winner_id = challenger_id
            loser_id = user_id
            winner_data = challenger_data
            loser_data = opponent_data
        else:
            winner_id = user_id
            loser_id = challenger_id
            winner_data = opponent_data
            loser_data = challenger_data
        
        # Награды
        exp_reward = battle_state.exp_gained
        await db.add_exp(winner_id, exp_reward)
        
        # Обновляем статистику
        await db.update_user(
            winner_id,
            pvp_wins=winner_data.get('pvp_wins', 0) + 1
        )
        await db.update_user(
            loser_id,
            pvp_losses=loser_data.get('pvp_losses', 0) + 1
        )
        
        # 👇 ФИКС: Обращаемся к settings правильно
        diff_settings = settings.DIFFICULTY_SETTINGS.get(difficulty, {})
        loot_chance = diff_settings.get('pvp_loot_chance', 0.2)
        
        loot_text = ""
        stolen_item = None # Инициализируем переменную заранее
        
        if random.random() < loot_chance:
            loser_inventory = await db.get_inventory(loser_id)
            if loser_inventory:
                stolen_item = random.choice(loser_inventory)
                
                # Передаём предмет победителю
                # 👇 ФИКС: Сначала меняем владельца предмета в БД, а не просто добавляем/удаляем
                await db.connection.execute(
                    "UPDATE inventory SET user_id = ? WHERE item_id = ?",
                    (winner_id, stolen_item['item_id'])
                )
                await db.connection.commit()
                
                loot_text = f"\n🎁 {hbold('Добыча!')}\n"
                loot_text += f"Вы выбили: {stolen_item['name']}!"
        
        # Формируем лог боя
        battle_log = ""
        for log in battle_state.logs[:5]:
            battle_log += f"{log.message}\n"
        
        # Отправляем результаты
        result_text = (
            f"⚔️ {hbold('PvP Бой окончен!')}\n\n"
            f"{battle_log}\n"
            f"🏆 {hbold('Победитель:')} {winner_data.get('first_name', 'Игрок')}\n\n"
            f"💰 Награды победителю:\n"
            f"⭐ Опыт: +{exp_reward}{loot_text}"
        )
        
        # ... твой код генерации текста боя (допустим, он лежит в переменной result_text) ...

        # 👇 ФИКС 1: Отправляем результат Игроку Б (тому, кто нажал кнопку)
        # Просто редактируем сообщение с кнопкой вызова, чтобы не плодить спам
        await callback.message.edit_text(result_text)
        await callback.answer()

        # 👇 ФИКС 2: Отправляем результат Игроку А (инициатору)
        # Используем callback.bot.send_message, чтобы дотянуться до другого чата
        try:
            await callback.bot.send_message(
                chat_id=challenger_id, # Здесь должна быть переменная с ID Игрока А
                text=f"⚔️ Игрок принял ваш вызов!\n\n{result_text}"
            )
        except Exception as e:
            # На случай, если Игрок А заблокировал бота пока ждал
            pass


@router.callback_query(F.data == "menu:pvp")
async def pvp_menu_callback(callback: CallbackQuery):
    """PvP из меню"""
    await callback.message.edit_text(
        f"⚔️ {hbold('PvP Бои')}\n\n"
        f"Используйте команду:\n"
        f"/battle @username\n\n"
        f"Чтобы бросить вызов другому игроку!",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer()
