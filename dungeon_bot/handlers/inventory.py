"""
Обработчик инвентаря и колоды
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from keyboards.inline import inventory_keyboard, deck_keyboard, main_menu_keyboard
import json

router = Router()


@router.message(Command("inventory"))
async def cmd_inventory(message: Message, custom_user_id: int = None):
    """Команда инвентаря"""
    # 👇 ФИКС: Берем ID из аргумента, если он передан
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    inventory = await db.get_inventory(user_id)
    
    if not inventory:
        await message.answer(
            f"🎒 {hbold('Инвентарь')}\n\n"
            f"Ваш инвентарь пуст!\n\n"
            f"Получайте предметы в подземельях и башне!",
            reply_markup=main_menu_keyboard()
        )
        return
    
    await message.answer(
        f"🎒 {hbold('Ваш инвентарь')}\n"
        f"Всего предметов: {len(inventory)}\n\n"
        f"Выберите предмет для просмотра:",
        reply_markup=inventory_keyboard(inventory)
    )


@router.callback_query(F.data.startswith("inv:page:"))
async def inventory_page(callback: CallbackQuery):
    """Смена страницы инвентаря"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    if data[2] == "current":
        await callback.answer()
        return
    
    page = int(data[2])
    inventory = await db.get_inventory(user_id)
    
    await callback.message.edit_text(
        f"🎒 {hbold('Ваш инвентарь')}\n"
        f"Всего предметов: {len(inventory)}\n\n"
        f"Выберите предмет для просмотра:",
        reply_markup=inventory_keyboard(inventory, page=page)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("item:"))
async def item_detail(callback: CallbackQuery):
    """Детали предмета"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    item_id = data[1]
    action = data[2]
    
    # Получаем предмет
    item = await db.get_item(item_id)
    inventory_items = await db.get_inventory(user_id)
    inv_item = next((i for i in inventory_items if i['item_id'] == item_id), None)
    
    if not item or not inv_item:
        await callback.answer("Предмет не найден!")
        return
    
    if action == "view":
        # Показываем детали
        from models.player import Item
        item_obj = Item.from_db(item)
        
        await callback.message.edit_text(
            item_obj.to_card_text(),
            reply_markup=inventory_keyboard(inventory_items)
        )
    
    await callback.answer()


@router.message(Command("deck"))
async def cmd_deck(message: Message, custom_user_id: int = None):
    """Команда колоды"""
    # 👇 ФИКС: Берем ID из аргумента, если он передан
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    equipment = await db.get_equipment(user_id)
    inventory = await db.get_inventory(user_id)
    
    deck_text = f"{hbold('🎴 Ваша колода')}\n\n"
    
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
            item = next((i for i in inventory if i['item_id'] == item_id), None)
            if item:
                deck_text += f"{slot_name}:\n✅ {item['name']}\n\n"
            else:
                deck_text += f"{slot_name}:\n❌ (не найдено)\n\n"
        else:
            deck_text += f"{slot_name}:\n❌ (пусто)\n\n"
    
    deck_text += "Нажмите на слот для изменения."
    
    await message.answer(deck_text, reply_markup=deck_keyboard(equipment, inventory))


@router.callback_query(F.data.startswith("deck:"))
async def deck_action(callback: CallbackQuery):
    """Действия с колодой"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    slot = data[1]
    action = data[2]
    
    inventory = await db.get_inventory(user_id)
    
    # Фильтруем предметы по типу
    slot_types = {
        'weapon': 'weapon',
        'armor': 'armor',
        'artifact': 'artifact',
        'active_skill': 'active_skill',
        'passive_skill': 'passive_skill'
    }
    
    item_type = slot_types.get(slot)
    if not item_type:
        await callback.answer("Ошибка!")
        return
    
    type_items = [i for i in inventory if i['item_type'] == item_type]
    
    if not type_items:
        await callback.answer(f"У вас нет предметов типа {item_type}!")
        return
    
    if action in ['change', 'equip']:
        # Показываем список предметов для экипировки
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        
        buttons = []
        for item in type_items[:10]:  # Показываем первые 10
            buttons.append([
                InlineKeyboardButton(
                    text=f"{item['name']}",
                    callback_data=f"equip:{slot}:{item['item_id']}"
                )
            ])
        
        buttons.append([
            InlineKeyboardButton(text="🔙 Назад", callback_data="menu:deck")
        ])
        
        await callback.message.edit_text(
            f"🎴 {hbold('Выберите предмет')}:\n\n"
            f"Тип: {item_type}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("equip:"))
async def equip_item(callback: CallbackQuery):
    """Экипировать предмет"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    slot = data[1]
    item_id = data[2]
    
    # Экипируем
    await db.equip_item(user_id, slot, item_id)
    
    await callback.answer("Предмет экипирован!")
    
    # 👇 ФИКС: Передаем ID игрока при обновлении колоды
    await cmd_deck(callback.message, custom_user_id=user_id)


@router.callback_query(F.data == "menu:inventory")
async def inventory_menu_callback(callback: CallbackQuery):
    """Инвентарь из меню"""
    # 👇 ФИКС: Передаем правильный ID
    await cmd_inventory(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()

@router.callback_query(F.data == "menu:deck")
async def deck_menu_callback(callback: CallbackQuery):
    """Колода из меню"""
    # 👇 ФИКС: Передаем правильный ID
    await cmd_deck(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()


@router.message(Command("upgrade"))
async def cmd_upgrade(message: Message, custom_user_id: int = None):
    """Улучшение предметов"""
    # 👇 Делаем функцию готовой к вызову с инлайн-кнопок в будущем
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    class_points = user_data.get('class_points', 0)
    coins = user_data.get('coins', 0)
    
    if class_points < 1:
        await message.answer(
            f"🔧 {hbold('Улучшение предметов')}\n\n"
            f"❌ Недостаточно классовых очков!\n"
            f"Требуется: 1 очко\n"
            f"У вас: {class_points}\n\n"
            f"Классовые очки даются каждые 10 уровней."
        )
        return
    
    if coins < 500:
        await message.answer(
            f"🔧 {hbold('Улучшение предметов')}\n\n"
            f"❌ Недостаточно монет!\n"
            f"Требуется: 500 монет\n"
            f"У вас: {coins}"
        )
        return
    
    await message.answer(
        f"🔧 {hbold('Улучшение предметов')}\n\n"
        f"Функция в разработке...\n\n"
        f"Здесь вы сможете улучшать свои предметы до текущего уровня,")
