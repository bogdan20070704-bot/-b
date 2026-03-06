"""
Обработчик редактирования профиля
"""
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.markdown import hbold

from database.models import db
from keyboards.inline import main_menu_keyboard
from datetime import datetime

router = Router()


@router.message(Command("profile_edit"))
async def cmd_profile_edit(message: Message):
    """Редактирование профиля"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала используйте /start")
        return
    
    # Получаем текущие данные профиля
    quote = user_data.get('profile_quote')
    photo = user_data.get('profile_photo')
    created_at = user_data.get('created_at')
    
    # Форматируем дату создания
    if created_at:
        if isinstance(created_at, str):
            try:
                created_date = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                created_str = created_date.strftime("%d.%m.%Y")
            except:
                created_str = created_at[:10] if len(created_at) >= 10 else "Неизвестно"
        else:
            created_str = created_at.strftime("%d.%m.%Y") if hasattr(created_at, 'strftime') else "Неизвестно"
    else:
        created_str = "Неизвестно"
    
    text = f"✏️ {hbold('Редактирование профиля')}\n\n"
    text += f"📅 Дата создания: {created_str}\n\n"
    
    if quote:
        text += f"💬 Цитата: \"{quote}\"\n"
    else:
        text += f"💬 Цитата: (не установлена)\n"
    
    if photo:
        text += f"🖼️ Фото: ✅ Установлено\n"
    else:
        text += f"🖼️ Фото: (не установлено)\n"
    
    text += (
        f"\n{hbold('Доступные команды:')}\n"
        f"/set_quote [текст] - Установить цитату\n"
        f"/set_photo - Установить фото (отправьте с этой командой)\n"
        f"/remove_quote - Удалить цитату\n"
        f"/remove_photo - Удалить фото\n"
        f"/myprofile - Посмотреть свой профиль"
    )
    
    await message.answer(text)


@router.message(Command("set_quote"))
async def cmd_set_quote(message: Message):
    """Установить цитату профиля"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала /start")
        return
    
    args = message.text.split(maxsplit=1)
    
    if len(args) < 2:
        await message.answer(
            f"💬 {hbold('Установка цитаты')}\n\n"
            f"Использование:\n"
            f"/set_quote [ваша цитата]\n\n"
            f"Ограничения:\n"
            f"• Максимум 150 символов\n"
            f"• Нельзя использовать @username\n\n"
            f"Пример:\n"
            f'/set_quote "Сила в единстве!"'
        )
        return
    
    quote = args[1].strip()
    
    # Проверяем длину
    if len(quote) > 150:
        await message.answer(
            f"❌ {hbold('Слишком длинная цитата!')}\n\n"
            f"Ваш текст: {len(quote)} символов\n"
            f"Максимум: 150 символов\n\n"
            f"Сократите текст и попробуйте снова."
        )
        return
    
    # Проверяем на запрещённые символы/слова
    forbidden = ['@', 'http://', 'https://', 't.me/', 'telegram.me/']
    for f in forbidden:
        if f in quote:
            await message.answer(
                f"❌ {hbold('Запрещённый контент!')}\n\n"
                f"В цитате нельзя использовать:\n"
                f"• Ссылки\n"
                f"• Упоминания пользователей\n\n"
                f"Пожалуйста, измените текст."
            )
            return
    
    # Сохраняем цитату
    await db.update_profile(user_id, quote=quote)
    
    await message.answer(
        f"✅ {hbold('Цитата установлена!')}\n\n"
        f"Ваша цитата:\n"
        f'💬 "{quote}"\n\n'
        f"Теперь она будет отображаться в вашем профиле!"
    )


@router.message(Command("remove_quote"))
async def cmd_remove_quote(message: Message):
    """Удалить цитату"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала /start")
        return
    
    if not user_data.get('profile_quote'):
        await message.answer("❌ У вас нет установленной цитаты!")
        return
    
    # 👇 ФИКС: Форсируем удаление через прямое обновление поля
    await db.update_user(user_id, profile_quote=None)
    
    await message.answer(
        f"✅ {hbold('Цитата удалена!')}\n\n"
        f"Ваша цитата больше не отображается в профиле."
    )


@router.message(Command("set_photo"))
async def cmd_set_photo(message: Message):
    """Установить фото профиля"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала /start")
        return
    
    # Проверяем, есть ли фото в сообщении
    if not message.photo and not message.reply_to_message:
        await message.answer(
            f"🖼️ {hbold('Установка фото профиля')}\n\n"
            f"Отправьте фото вместе с командой:\n"
            f"/set_photo\n\n"
            f"Или ответьте командой на сообщение с фото.\n\n"
            f"{hbold('Требования:')}\n"
            f"• Формат: JPG, PNG\n"
            f"• Размер: до 5 МБ\n"
            f"• Контент должен соответствовать правилам"
        )
        return
    
    # Получаем фото
    photo = None
    if message.photo:
        photo = message.photo[-1]  # Берём самое большое фото
    elif message.reply_to_message and message.reply_to_message.photo:
        photo = message.reply_to_message.photo[-1]
    
    if not photo:
        await message.answer("❌ Фото не найдено! Отправьте фото с командой.")
        return
    
    # Сохраняем file_id фото
    photo_file_id = photo.file_id
    
    await db.update_profile(user_id, photo=photo_file_id)
    
    # Отправляем подтверждение с фото
    await message.answer_photo(
        photo=photo_file_id,
        caption=f"✅ {hbold('Фото профиля установлено!')}\n\n"
                f"Теперь оно будет отображаться в вашем профиле!"
    )


@router.message(Command("remove_photo"))
async def cmd_remove_photo(message: Message):
    """Удалить фото профиля"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала /start")
        return
    
    if not user_data.get('profile_photo'):
        await message.answer("❌ У вас нет установленного фото!")
        return
    
    # 👇 ФИКС: Удаляем фото напрямую
    await db.update_user(user_id, profile_photo=None)
    
    await message.answer(
        f"✅ {hbold('Фото удалено!')}\n\n"
        f"Ваше фото профиля больше не отображается."
    )


@router.message(Command("myprofile"))
async def cmd_myprofile(message: Message):
    """Показать свой профиль с фото"""
    user_id = message.from_user.id
    user_data = await db.get_user(user_id)
    
    if not user_data:
        await message.answer("❌ Сначала /start")
        return
    
    # Получаем данные
    quote = user_data.get('profile_quote')
    photo = user_data.get('profile_photo')
    created_at = user_data.get('created_at')
    
    # Форматируем дату
    if created_at:
        if isinstance(created_at, str):
            try:
                created_date = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                created_str = created_date.strftime("%d.%m.%Y")
            except:
                created_str = created_at[:10] if len(created_at) >= 10 else "Неизвестно"
        else:
            created_str = created_at.strftime("%d.%m.%Y") if hasattr(created_at, 'strftime') else "Неизвестно"
    else:
        created_str = "Неизвестно"
    
    # Формируем текст профиля
    text = f"╔══════════════════════════════════════╗\n"
    text += f"║ 👤 {hbold(user_data.get('first_name') or 'Игрок')}\n"
    text += f"╠══════════════════════════════════════╣\n"
    text += f"║ 📅 В игре с: {created_str}\n"
    text += f"║ 🏆 Уровень: {user_data.get('level', 1)}\n"
    text += f"║ 💰 Монеты: {user_data.get('coins', 0)}\n"
    
    if user_data.get('guild_id'):
        guild = await db.get_guild(user_data['guild_id'])
        if guild:
            text += f"║ 🏰 Гильдия: {guild['name']}\n"
    
    text += f"╚══════════════════════════════════════╝"
    
    if quote:
        text += f"\n\n💬 {hbold('Цитата:')}\n\"{quote}\""
    
    # Отправляем с фото или без
    if photo:
        try:
            await message.answer_photo(
                photo=photo,
                caption=text,
                reply_markup=main_menu_keyboard()
            )
        except:
            # Если фото недоступно, отправляем без него
            await message.answer(text, reply_markup=main_menu_keyboard())
    else:
        await message.answer(text, reply_markup=main_menu_keyboard())


@router.message(Command("view_profile"))
async def cmd_view_profile(message: Message):
    """Посмотреть профиль другого игрока"""
    args = message.text.split(maxsplit=1)
    
    if len(args) < 2:
        await message.answer(
            f"👤 {hbold('Просмотр профиля')}\n\n"
            f"Использование:\n"
            f"/view_profile @[username]\n"
            f"/view_profile [user_id]\n\n"
            f"Пример:\n"
            f"/view_profile @ivan"
        )
        return
    
    target = args[1]
    
    # Получаем ID цели
    if target.startswith('@'):
        username = target[1:]
        async with db.connection.execute(
            "SELECT * FROM users WHERE username = ? AND is_dead = 0",
            (username,)
        ) as cursor:
            row = await cursor.fetchone()
            # 👇 ФИКС: Превращаем результат в словарь!
            user_data = dict(row) if row else None
    else:
        try:
            user_id = int(target)
            user_data = await db.get_user(user_id)
        except ValueError:
            await message.answer("❌ Неверный формат!")
            return
    
    if not user_data:
        await message.answer("❌ Игрок не найден!")
        return
    
    # Формируем профиль
    quote = user_data.get('profile_quote')
    photo = user_data.get('profile_photo')
    created_at = user_data.get('created_at')
    
    if created_at:
        if isinstance(created_at, str):
            try:
                created_date = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                created_str = created_date.strftime("%d.%m.%Y")
            except:
                created_str = created_at[:10] if len(created_at) >= 10 else "Неизвестно"
        else:
            created_str = created_at.strftime("%d.%m.%Y") if hasattr(created_at, 'strftime') else "Неизвестно"
    else:
        created_str = "Неизвестно"
    
    text = f"╔══════════════════════════════════════╗\n"
    text += f"║ 👤 {hbold(user_data.get('first_name') or 'Игрок')}\n"
    text += f"╠══════════════════════════════════════╣\n"
    text += f"║ 📅 В игре с: {created_str}\n"
    text += f"║ 🏆 Уровень: {user_data.get('level', 1)}\n"
    text += f"║ 💰 Монеты: {user_data.get('coins', 0)}\n"
    text += f"║ ⚔️ PvP: {user_data.get('pvp_wins', 0)}W/{user_data.get('pvp_losses', 0)}L\n"
    
    if user_data.get('guild_id'):
        guild = await db.get_guild(user_data['guild_id'])
        if guild:
            text += f"║ 🏰 Гильдия: {guild['name']}\n"
    
    text += f"╚══════════════════════════════════════╝"
    
    if quote:
        text += f"\n\n💬 {hbold('Цитата игрока:')}\n\"{quote}\""
    
    # Отправляем
    if photo:
        try:
            await message.answer_photo(photo=photo, caption=text)
        except:
            await message.answer(text)
    else:
        await message.answer(text)
