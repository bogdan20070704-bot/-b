"""
Обработчик магазина
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from config.settings import settings
from keyboards.inline import shop_keyboard, shop_item_keyboard, main_menu_keyboard
from utils.helpers import generate_random_item, generate_item_name
import random

router = Router()

# Товары в магазине
shop_items_cache = {}


@router.message(Command("shop"))
async def cmd_shop(message: Message, custom_user_id: int = None):
    """Команда магазина"""
    # 👇 ФИКС: Берем ID из аргумента, если он передан
    user_id = custom_user_id or message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    coins = user_data.get('coins', 0)
    
    await message.answer(
        f"🛒 {hbold('Магазин')}\n\n"
        f"💰 Ваши монеты: {hbold(coins)}\n\n"
        f"Выберите категорию:",
        reply_markup=shop_keyboard()
    )


@router.callback_query(F.data.startswith("shop:category:"))
async def shop_category(callback: CallbackQuery):
    """Показать категорию товаров"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    category = data[2]
    user_data = await db.get_user(user_id)
    user_level = user_data.get('level', 1)
    
    # Генерируем товары для категории
    items = []
    
    if category == 'consumable':
        # Расходники
        items = [
            {
                'item_id': 'heal_potion',
                'name': '🧪 Зелье исцеления',
                'description': 'Восстанавливает 100% HP',
                'price': 100,
                'type': 'consumable'
            }
        ]
    else:
        # Генерируем случайные предметы
        type_map = {
            'weapon': 'weapon',
            'armor': 'armor',
            'artifact': 'artifact',
            'skill': random.choice(['active_skill', 'passive_skill'])
        }
        
        item_type = type_map.get(category, 'weapon')
        
        for i in range(3):
            rarity = random.choice(['common', 'common', 'rare'])
            item = generate_random_item(item_type, rarity, user_level)
            item['name'] = generate_item_name(item_type, rarity)
            
            # 👇 ФИКС: Обязательное описание для базы данных
            item['description'] = 'Куплено в магазине 🛒'
            
            item['item_id'] = f"shop_{item_type}_{user_id}_{i}_{random.randint(1000, 9999)}"
            item['price'] = int(200 * settings.RARITY_TIERS[rarity]['multiplier'] * (1 + user_level * 0.1))
            item['type'] = 'item'
            
            items.append(item)
            
            # Сохраняем в кэше
            shop_items_cache[item['item_id']] = item
    
    if not items:
        await callback.answer("Товары не найдены!")
        return
    
    # Показываем товары
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    
    buttons = []
    for item in items:
        buttons.append([
            InlineKeyboardButton(
                text=f"{item['name']} - {item['price']}💰",
                callback_data=f"shop:view:{item['item_id']}"
            )
        ])
    
    buttons.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="menu:shop")
    ])
    
    await callback.message.edit_text(
        f"🛒 {hbold('Магазин')}\n"
        f"💰 Монеты: {user_data.get('coins', 0)}\n\n"
        f"Выберите товар:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shop:view:"))
async def shop_view_item(callback: CallbackQuery):
    """Просмотр товара"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    item_id = data[2]
    user_data = await db.get_user(user_id)
    coins = user_data.get('coins', 0)
    
    # Получаем товар
    item = shop_items_cache.get(item_id)
    if not item:
        await callback.answer("Товар не найден!")
        return
    
    can_afford = coins >= item['price']
    
    if item.get('type') == 'consumable':
        item_text = (
            f"🛒 {hbold(item['name'])}\n\n"
            f"{item['description']}\n\n"
            f"💰 Цена: {item['price']}"
        )
    else:
        from models.player import Item
        item_obj = Item(
            item_id=item['item_id'],
            name=item['name'],
            description='Магазинный предмет',
            item_type=item['item_type'],
            rarity=item['rarity'],
            level=item['level'],
            hp_bonus=item.get('hp_bonus', 0),
            speed_bonus=item.get('speed_bonus', 0),
            attack_bonus=item.get('attack_bonus', 0),
            defense_bonus=item.get('defense_bonus', 0),
            damage_type=item.get('damage_type', 'physical'),
            damage_value=item.get('damage_value', 0)
        )
        item_text = item_obj.to_card_text() + f"\n\n💰 Цена: {item['price']}"
    
    await callback.message.edit_text(
        item_text,
        reply_markup=shop_item_keyboard(item_id, item['price'], can_afford)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shop:buy:"))
async def shop_buy(callback: CallbackQuery):
    """Покупка товара"""
    user_id = callback.from_user.id
    data = callback.data.split(":")
    
    if len(data) < 3:
        await callback.answer()
        return
    
    item_id = data[2]
    user_data = await db.get_user(user_id)
    coins = user_data.get('coins', 0)
    
    item = shop_items_cache.get(item_id)
    if not item:
        await callback.answer("Товар не найден!")
        return
    
    if coins < item['price']:
        await callback.answer("❌ Недостаточно монет!")
        return
    
    # Списываем монеты
    await db.add_coins(user_id, -item['price'])
    
    if item.get('type') == 'consumable':
        # Добавляем расходник
        await db.connection.execute(
            """INSERT INTO consumables (user_id, item_type, quantity) 
               VALUES (?, ?, 1)
               ON CONFLICT(user_id, item_type) 
               DO UPDATE SET quantity = quantity + 1""",
            (user_id, item_id)
        )
        await db.connection.commit()
        
        await callback.message.edit_text(
            f"✅ {hbold('Покупка совершена!')}\n\n"
            f"Вы купили: {item['name']}\n"
            f"Осталось монет: {coins - item['price']}",
            reply_markup=main_menu_keyboard()
        )
    else:
        # Создаём предмет
        await db.create_item(**item)
        await db.add_item_to_inventory(user_id, item['item_id'])
        
        await callback.message.edit_text(
            f"✅ {hbold('Покупка совершена!')}\n\n"
            f"Вы купили: {item['name']}\n"
            f"Осталось монет: {coins - item['price']}\n\n"
            f"Предмет добавлен в инвентарь!",
            reply_markup=main_menu_keyboard()
        )
    
    await callback.answer("Покупка совершена!")


@router.callback_query(F.data == "shop:back")
async def shop_back(callback: CallbackQuery):
    """Назад в магазин"""
    # 👇 ФИКС: Передаем ID игрока
    await cmd_shop(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()

@router.callback_query(F.data == "menu:shop")
async def shop_menu_callback(callback: CallbackQuery):
    """Магазин из меню"""
    # 👇 ФИКС: Передаем ID игрока
    await cmd_shop(callback.message, custom_user_id=callback.from_user.id)
    await callback.answer()
