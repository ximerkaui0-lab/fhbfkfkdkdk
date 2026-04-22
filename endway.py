import asyncio
import json
import os
import re
import random
from aiogram import Bot, Dispatcher, F, types
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.client.default import DefaultBotProperties
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError, ChannelInvalidError, UsernameInvalidError, \
    ChatWriteForbiddenError, UserNotParticipantError
from telethon.tl.functions.channels import JoinChannelRequest, GetParticipantsRequest
from telethon.tl.types import ChannelParticipantsSearch
from telethon.tl.functions.channels import GetFullChannelRequest

TOKEN = '8650056928:AAHDCZrGUAUllQOOKE57O5n-aoapHXXW4Fw'
OWNER_ID = 7021577409
DATA_FILE = 'bot_data.json'
SESSION_DIR = 'sessions'
ITEMS_PER_PAGE = 10  # Количество элементов на странице

os.makedirs(SESSION_DIR, exist_ok=True)

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

DEFAULT_BOT_DATA = {
    "admins": [OWNER_ID],
    "sessions": {},
    "channels": [],
    "hidden_mention_channels": [],
    "settings": {
        "message_text": "Тестовое сообщение",
        "message_interval": 60,
        "cycle_interval": 3600,
        "hidden_mention_symbol": "⁠"  # Исправленный скрытый символ
    },
    "is_running": False
}

bot_data = DEFAULT_BOT_DATA.copy()
active_clients = {}
mailing_task = None
current_pages = {}  # Для хранения текущих страниц для каждого пользователя


def load_data():
    global bot_data
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            try:
                loaded_data = json.load(f)
                for key in DEFAULT_BOT_DATA:
                    if key in loaded_data:
                        if key == "settings" and isinstance(loaded_data[key], dict):
                            bot_data[key] = {**DEFAULT_BOT_DATA[key], **loaded_data[key]}
                        else:
                            bot_data[key] = loaded_data[key]
                    else:
                        bot_data[key] = DEFAULT_BOT_DATA[key]
                if "hidden_mention_channels" not in bot_data:
                    bot_data["hidden_mention_channels"] = []
            except Exception as e:
                print(f"Ошибка загрузки данных: {e}")
                bot_data = DEFAULT_BOT_DATA.copy()
    else:
        bot_data = DEFAULT_BOT_DATA.copy()


def save_data():
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(bot_data, f, indent=4, ensure_ascii=False)


class Form(StatesGroup):
    change_text = State()
    set_message_interval = State()
    set_cycle_interval = State()
    add_admin = State()
    remove_admin = State()
    add_session = State()
    add_session_api_id = State()
    add_session_api_hash = State()
    add_session_phone = State()
    add_session_code = State()
    add_session_password = State()
    remove_session = State()
    add_channel = State()
    remove_channel = State()
    hidden_mentions = State()
    set_hidden_symbol = State()


def main_menu_kb():
    kb = [
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="users")],
        [InlineKeyboardButton(text="📢 Каналы", callback_data="channels")],
        [InlineKeyboardButton(text="▶️ Начать рассылку", callback_data="start_mailing") if not bot_data["is_running"]
         else InlineKeyboardButton(text="⏹ Остановить рассылку", callback_data="stop_mailing")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def back_button(target):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data=target)]])


def settings_kb():
    kb = [
        [InlineKeyboardButton(text="✏️ Изменить текст", callback_data="change_text")],
        [InlineKeyboardButton(text="⏱ Таймер между сообщениями", callback_data="set_message_interval")],
        [InlineKeyboardButton(text="🔄 Таймер между циклами", callback_data="set_cycle_interval")],
        [InlineKeyboardButton(text="🔒 Скрытые упоминания", callback_data="hidden_mentions")],
        [InlineKeyboardButton(text="📊 Просмотреть информацию", callback_data="view_info")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def users_kb():
    kb = [
        [InlineKeyboardButton(text="👑 Администрация", callback_data="administration")],
        [InlineKeyboardButton(text="📱 Сессии", callback_data="sessions_menu")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def administration_kb():
    kb = [
        [InlineKeyboardButton(text="➕ Добавить администратора", callback_data="add_admin")],
        [InlineKeyboardButton(text="📋 Список администраторов", callback_data="list_admins")],
        [InlineKeyboardButton(text="➖ Удалить администратора", callback_data="remove_admin")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="users")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def sessions_kb():
    kb = [
        [InlineKeyboardButton(text="➕ Добавить сессию", callback_data="add_session")],
        [InlineKeyboardButton(text="📋 Список сессий", callback_data="list_sessions")],
        [InlineKeyboardButton(text="➖ Удалить сессию", callback_data="remove_session")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="users")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def channels_kb():
    kb = [
        [InlineKeyboardButton(text="➕ Добавить каналы", callback_data="add_channel")],
        [InlineKeyboardButton(text="➖ Удалить каналы", callback_data="remove_channel")],
        [InlineKeyboardButton(text="📋 Список каналов", callback_data="list_channels")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def hidden_mentions_kb():
    kb = [
        [InlineKeyboardButton(text="➕ Добавить канал", callback_data="add_hidden_channel")],
        [InlineKeyboardButton(text="➖ Удалить канал", callback_data="remove_hidden_channel")],
        [InlineKeyboardButton(text="📋 Список каналов", callback_data="list_hidden_channels")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="settings")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def is_admin(user_id):
    return user_id in bot_data["admins"]


async def init_clients():
    global active_clients

    for session_id, session_data in bot_data["sessions"].items():
        if session_data.get("session_string"):
            try:
                client = TelegramClient(
                    StringSession(session_data["session_string"]),
                    session_data["api_id"],
                    session_data["api_hash"]
                )

                await client.start()
                active_clients[session_id] = client

                if not await client.is_user_authorized():
                    print(f"Сессия {session_id} не авторизована")
                    bot_data["sessions"][session_id]["is_authorized"] = False
                    continue

                bot_data["sessions"][session_id]["is_authorized"] = True

                for channel in bot_data["channels"]:
                    try:
                        entity = await client.get_entity(channel)
                        await client(JoinChannelRequest(entity))
                    except (ChannelInvalidError, UsernameInvalidError, ValueError) as e:
                        print(f"Ошибка присоединения к каналу {channel}: {e}")
                        continue

            except Exception as e:
                print(f"Ошибка инициализации сессии {session_id}: {e}")
                bot_data["sessions"][session_id]["is_authorized"] = False


async def get_channel_participants(client, channel_entity):
    """Получает всех участников канала"""
    participants = []
    offset = 0
    limit = 100

    try:
        while True:
            result = await client(GetParticipantsRequest(
                channel=channel_entity,
                filter=ChannelParticipantsSearch(''),
                offset=offset,
                limit=limit,
                hash=0
            ))

            if not result.users:
                break

            participants.extend(result.users)
            offset += len(result.users)

            if len(result.users) < limit:
                break

    except Exception as e:
        print(f"Ошибка при получении участников канала: {e}")

    return participants


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещен")
        return

    await message.answer("Главное меню:", reply_markup=main_menu_kb())


@dp.callback_query(F.data == "main_menu")
async def main_menu(call: types.CallbackQuery):
    await call.message.edit_text("Главное меню:", reply_markup=main_menu_kb())
    await call.answer()


@dp.callback_query(F.data == "settings")
async def settings_menu(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещен", show_alert=True)
    await call.message.edit_text("⚙️ Настройки:", reply_markup=settings_kb())
    await call.answer()


@dp.callback_query(F.data == "change_text")
async def change_text_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введите новый текст для рассылки:", reply_markup=back_button("settings"))
    await state.set_state(Form.change_text)
    await call.answer()


@dp.message(Form.change_text)
async def change_text_finish(message: types.Message, state: FSMContext):
    bot_data["settings"]["message_text"] = message.text
    save_data()
    await message.answer("✅ Текст успешно изменен!", reply_markup=main_menu_kb())
    await state.clear()


@dp.callback_query(F.data == "set_message_interval")
async def set_message_interval_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введите интервал между сообщениями (в секундах):",
                                 reply_markup=back_button("settings"))
    await state.set_state(Form.set_message_interval)
    await call.answer()


@dp.message(Form.set_message_interval)
async def set_message_interval_finish(message: types.Message, state: FSMContext):
    try:
        interval = int(message.text)
        if interval < 1:
            raise ValueError
        bot_data["settings"]["message_interval"] = interval
        save_data()
        await message.answer(f"✅ Интервал между сообщениями установлен: {interval} сек.", reply_markup=main_menu_kb())
    except ValueError:
        await message.answer("❌ Неверное значение. Введите целое число больше 0.", reply_markup=back_button("settings"))
    await state.clear()


@dp.callback_query(F.data == "set_cycle_interval")
async def set_cycle_interval_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введите интервал между циклами рассылки (в секундах):",
                                 reply_markup=back_button("settings"))
    await state.set_state(Form.set_cycle_interval)
    await call.answer()


@dp.message(Form.set_cycle_interval)
async def set_cycle_interval_finish(message: types.Message, state: FSMContext):
    try:
        interval = int(message.text)
        if interval < 1:
            raise ValueError
        bot_data["settings"]["cycle_interval"] = interval
        save_data()
        await message.answer(f"✅ Интервал между циклами установлен: {interval} сек.", reply_markup=main_menu_kb())
    except ValueError:
        await message.answer("❌ Неверное значение. Введите целое число больше 0.", reply_markup=back_button("settings"))
    await state.clear()


@dp.callback_query(F.data == "view_info")
async def view_info(call: types.CallbackQuery):
    text = "📊 Информация о рассылке:\n\n"

    auth_sessions = [s for s in bot_data["sessions"].values() if s.get("is_authorized", False)]
    text += f"🔗 Подключенных сессий: {len(auth_sessions)}\n"

    for i, session in enumerate(auth_sessions, 1):
        text += f"{i}. ID: {session.get('phone', 'N/A')}\n"

    # Упрощенная информация о каналах
    hidden_count = len(bot_data.get("hidden_mention_channels", []))
    text += f"\n📢 Каналов для рассылки: {len(bot_data['channels'])}\n"
    text += f"   📝 Обычная рассылка: {len(bot_data['channels']) - hidden_count}\n"
    text += f"   🔒 Со скрытым упоминанием: {hidden_count}\n"

    text += f"\n✉️ Текст рассылки:\n{bot_data['settings']['message_text']}\n"

    text += f"\n⏱ Интервал между сообщениями: {bot_data['settings']['message_interval']} сек."
    text += f"\n🔄 Интервал между циклами: {bot_data['settings']['cycle_interval']} сек."

    await call.message.edit_text(text, reply_markup=settings_kb())
    await call.answer()


@dp.callback_query(F.data == "users")
async def users_menu(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещен", show_alert=True)
        return

    await call.message.edit_text("👥 Управление пользователями:", reply_markup=users_kb())
    await call.answer()


@dp.callback_query(F.data == "administration")
async def administration_menu(call: types.CallbackQuery):
    await call.message.edit_text("👑 Управление администраторами:", reply_markup=administration_kb())
    await call.answer()


@dp.callback_query(F.data == "add_admin")
async def add_admin_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введите ID пользователя для добавления в администраторы:",
                                 reply_markup=back_button("administration"))
    await state.set_state(Form.add_admin)
    await call.answer()


@dp.message(Form.add_admin)
async def add_admin_finish(message: types.Message, state: FSMContext):
    try:
        user_id = int(message.text)
        if user_id in bot_data["admins"]:
            await message.answer("❌ Этот пользователь уже является администратором.", reply_markup=main_menu_kb())
        else:
            bot_data["admins"].append(user_id)
            save_data()
            await message.answer("✅ Пользователь добавлен в администраторы!", reply_markup=main_menu_kb())
    except ValueError:
        await message.answer("❌ Неверный формат ID. Введите числовой идентификатор.",
                             reply_markup=back_button("administration"))
    await state.clear()


@dp.callback_query(F.data == "list_admins")
async def list_admins(call: types.CallbackQuery):
    text = "👑 Список администраторов:\n\n"
    for i, admin_id in enumerate(bot_data["admins"], 1):
        text += f"{i}. ID: {admin_id}\n"

    await call.message.edit_text(text, reply_markup=administration_kb())
    await call.answer()


@dp.callback_query(F.data == "remove_admin")
async def remove_admin_start(call: types.CallbackQuery, state: FSMContext):
    if len(bot_data["admins"]) <= 1:
        await call.answer("❌ Нельзя удалить единственного администратора!", show_alert=True)
        return

    text = "Введите ID администратора для удаления:\n\n"
    for i, admin_id in enumerate(bot_data["admins"], 1):
        if admin_id != OWNER_ID:
            text += f"{i}. ID: {admin_id}\n"

    await call.message.edit_text(text, reply_markup=back_button("administration"))
    await state.set_state(Form.remove_admin)
    await call.answer()


@dp.message(Form.remove_admin)
async def remove_admin_finish(message: types.Message, state: FSMContext):
    try:
        user_id = int(message.text)
        if user_id == OWNER_ID:
            await message.answer("❌ Нельзя удалить владельца бота!", reply_markup=main_menu_kb())
        elif user_id in bot_data["admins"]:
            bot_data["admins"].remove(user_id)
            save_data()
            await message.answer("✅ Администратор удален!", reply_markup=main_menu_kb())
        else:
            await message.answer("❌ Пользователь не найден в списке администраторов.", reply_markup=main_menu_kb())
    except ValueError:
        await message.answer("❌ Неверный формат ID. Введите числовой идентификатор.",
                             reply_markup=back_button("administration"))
    await state.clear()


@dp.callback_query(F.data == "sessions_menu")
async def sessions_menu(call: types.CallbackQuery):
    await call.message.edit_text("📱 Управление сессиями:", reply_markup=sessions_kb())
    await call.answer()


@dp.callback_query(F.data == "add_session")
async def add_session_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("Введите API ID для новой сессии:", reply_markup=back_button("sessions_menu"))
    await state.set_state(Form.add_session_api_id)
    await call.answer()


@dp.message(Form.add_session_api_id)
async def add_session_api_id(message: types.Message, state: FSMContext):
    try:
        api_id = int(message.text)
        await state.update_data(api_id=api_id)
        await message.answer("Введите API Hash:", reply_markup=back_button("sessions_menu"))
        await state.set_state(Form.add_session_api_hash)
    except ValueError:
        await message.answer("❌ Неверный формат API ID. Введите число.", reply_markup=back_button("sessions_menu"))


@dp.message(Form.add_session_api_hash)
async def add_session_api_hash(message: types.Message, state: FSMContext):
    api_hash = message.text.strip()
    if not api_hash:
        await message.answer("❌ API Hash не может быть пустым.", reply_markup=back_button("sessions_menu"))
        return

    await state.update_data(api_hash=api_hash)
    await message.answer("Введите номер телефона (в формате +79123456789):", reply_markup=back_button("sessions_menu"))
    await state.set_state(Form.add_session_phone)


@dp.message(Form.add_session_phone)
async def add_session_phone(message: types.Message, state: FSMContext):
    phone = message.text.strip()
    if not re.match(r'^\+\d{11,15}$', phone):
        await message.answer("❌ Неверный формат номера телефона.", reply_markup=back_button("sessions_menu"))
        return

    await state.update_data(phone=phone)
    data = await state.get_data()

    client = TelegramClient(StringSession(), data["api_id"], data["api_hash"])
    await client.connect()

    try:
        sent_code = await client.send_code_request(phone)
        await state.update_data(
            client=client,
            phone_code_hash=sent_code.phone_code_hash
        )
        await message.answer("Код подтверждения отправлен. Введите код:", reply_markup=back_button("sessions_menu"))
        await state.set_state(Form.add_session_code)
    except Exception as e:
        await client.disconnect()
        await message.answer(f"❌ Ошибка при отправке кода: {e}", reply_markup=main_menu_kb())
        await state.clear()


@dp.message(Form.add_session_code)
async def add_session_code(message: types.Message, state: FSMContext):
    code = message.text.strip()
    data = await state.get_data()
    client = data["client"]

    try:
        await client.sign_in(data["phone"], code, phone_code_hash=data["phone_code_hash"])

        session_string = client.session.save()
        session_id = str(len(bot_data["sessions"]) + 1)

        bot_data["sessions"][session_id] = {
            "api_id": data["api_id"],
            "api_hash": data["api_hash"],
            "phone": data["phone"],
            "session_string": session_string,
            "is_authorized": True
        }

        active_clients[session_id] = client

        for channel in bot_data["channels"]:
            try:
                entity = await client.get_entity(channel)
                await client(JoinChannelRequest(entity))
            except (ChannelInvalidError, UsernameInvalidError, ValueError) as e:
                print(f"Ошибка присоединения к каналу {channel}: {e}")
                continue

        save_data()
        await message.answer("✅ Сессия успешно добавлена и авторизована!", reply_markup=main_menu_kb())

    except SessionPasswordNeededError:
        await message.answer("Требуется двухфакторная аутентификация. Введите пароль:",
                             reply_markup=back_button("sessions_menu"))
        await state.set_state(Form.add_session_password)
    except Exception as e:
        await client.disconnect()
        await message.answer(f"❌ Ошибка при авторизации: {e}", reply_markup=main_menu_kb())
        await state.clear()


@dp.message(Form.add_session_password)
async def add_session_password(message: types.Message, state: FSMContext):
    password = message.text.strip()
    data = await state.get_data()
    client = data["client"]

    try:
        await client.sign_in(password=password)

        session_string = client.session.save()
        session_id = str(len(bot_data["sessions"]) + 1)

        bot_data["sessions"][session_id] = {
            "api_id": data["api_id"],
            "api_hash": data["api_hash"],
            "phone": data["phone"],
            "session_string": session_string,
            "is_authorized": True
        }

        active_clients[session_id] = client

        for channel in bot_data["channels"]:
            try:
                entity = await client.get_entity(channel)
                await client(JoinChannelRequest(entity))
            except (ChannelInvalidError, UsernameInvalidError, ValueError) as e:
                print(f"Ошибка присоединения к каналу {channel}: {e}")
                continue

        save_data()
        await message.answer("✅ Сессия успешно добавлена и авторизована!", reply_markup=main_menu_kb())

    except Exception as e:
        await client.disconnect()
        await message.answer(f"❌ Ошибка при авторизации: {e}", reply_markup=main_menu_kb())
    finally:
        await state.clear()


@dp.callback_query(F.data == "list_sessions")
async def list_sessions(call: types.CallbackQuery):
    if not bot_data["sessions"]:
        await call.message.edit_text("❌ Нет добавленных сессий.", reply_markup=sessions_kb())
        await call.answer()
        return

    text = "📱 Список сессий:\n\n"
    for session_id, session_data in bot_data["sessions"].items():
        status = "✅ Авторизована" if session_data.get("is_authorized", False) else "❌ Не авторизована"
        text += f"ID: {session_id}, Телефон: {session_data.get('phone', 'N/A')}, Статус: {status}\n"

    await call.message.edit_text(text, reply_markup=sessions_kb())
    await call.answer()


@dp.callback_query(F.data == "remove_session")
async def remove_session_start(call: types.CallbackQuery, state: FSMContext):
    if not bot_data["sessions"]:
        await call.answer("❌ Нет сессий для удаления!", show_alert=True)
        return

    text = "Введите ID сессии для удаления:\n\n"
    for session_id, session_data in bot_data["sessions"].items():
        status = "✅ Авторизована" if session_data.get("is_authorized", False) else "❌ Не авторизована"
        text += f"ID: {session_id}, Телефон: {session_data.get('phone', 'N/A')}, Статус: {status}\n"

    await call.message.edit_text(text, reply_markup=back_button("sessions_menu"))
    await state.set_state(Form.remove_session)
    await call.answer()


@dp.message(Form.remove_session)
async def remove_session_finish(message: types.Message, state: FSMContext):
    session_id = message.text.strip()

    if session_id in bot_data["sessions"]:
        if session_id in active_clients:
            try:
                await active_clients[session_id].disconnect()
                del active_clients[session_id]
            except:
                pass

        del bot_data["sessions"][session_id]
        save_data()
        await message.answer("✅ Сессия удалена!", reply_markup=main_menu_kb())
    else:
        await message.answer("❌ Сессия с указанным ID не найдена.", reply_markup=main_menu_kb())

    await state.clear()


@dp.callback_query(F.data == "channels")
async def channels_menu(call: types.CallbackQuery):
    await call.message.edit_text("📢 Управление каналами:", reply_markup=channels_kb())
    await call.answer()


@dp.callback_query(F.data == "add_channel")
async def add_channel_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "Введите ссылки на каналы (в формате https://t.me/...). "
        "Можно ввести несколько ссылки, разделяя их переносом строки или запятыми:",
        reply_markup=back_button("channels")
    )
    await state.set_state(Form.add_channel)
    await call.answer()


@dp.message(Form.add_channel)
async def add_channel_finish(message: types.Message, state: FSMContext):
    text = message.text.strip()

    urls = []
    for line in text.split('\n'):
        for url in line.split(','):
            url = url.strip()
            if url:
                urls.append(url)

    added_channels = []
    existing_channels = []
    invalid_channels = []

    for url in urls:
        if not url.startswith("https://t.me/"):
            invalid_channels.append(url)
            continue

        if url in bot_data["channels"]:
            existing_channels.append(url)
            continue

        bot_data["channels"].append(url)
        added_channels.append(url)

    save_data()

    for channel in added_channels:
        for session_id, client in active_clients.items():
            try:
                entity = await client.get_entity(channel)
                await client(JoinChannelRequest(entity))
            except (ChannelInvalidError, UsernameInvalidError, ValueError) as e:
                print(f"Ошибка присоединения к каналу {channel}: {e}")
                continue

    response = ""
    if added_channels:
        response += "✅ Добавлены каналы:\n" + "\n".join(added_channels) + "\n\n"
    if existing_channels:
        response += "⚠️ Уже были добавлены:\n" + "\n".join(existing_channels) + "\n\n"
    if invalid_channels:
        response += "❌ Неверный формат (должны начинаться с https://t.me/):\n" + "\n".join(invalid_channels) + "\n\n"

    if not added_channels and not existing_channels and not invalid_channels:
        response = "❌ Не было добавлено ни одного канала."

    await message.answer(response, reply_markup=main_menu_kb())
    await state.clear()


@dp.callback_query(F.data == "list_channels")
async def list_channels(call: types.CallbackQuery, page: int = 0):
    if not bot_data["channels"]:
        await call.message.edit_text("❌ Нет добавленных каналов.", reply_markup=channels_kb())
        await call.answer()
        return

    # Сохраняем текущую страницу для пользователя
    current_pages[call.from_user.id] = page

    total_pages = (len(bot_data["channels"]) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE
    start_idx = page * ITEMS_PER_PAGE
    end_idx = min(start_idx + ITEMS_PER_PAGE, len(bot_data["channels"]))

    text = f"📢 Список каналов (страница {page + 1}/{total_pages}):\n\n"
    for i in range(start_idx, end_idx):
        channel = bot_data["channels"][i]
        mention_type = "🔒 Со скрытым упоминанием" if channel in bot_data.get("hidden_mention_channels",
                                                                             []) else "📝 Обычная рассылка"
        text += f"{i + 1}. {channel} ({mention_type})\n"

    # Создаем клавиатуру с кнопками навигации
    keyboard = []
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"channels_page_{page - 1}"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"channels_page_{page + 1}"))
        keyboard.append(nav_buttons)

    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="channels")])

    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await call.answer()


@dp.callback_query(F.data.startswith("channels_page_"))
async def channels_page_handler(call: types.CallbackQuery):
    page = int(call.data.split("_")[2])
    await list_channels(call, page)


@dp.callback_query(F.data == "remove_channel")
async def remove_channel_start(call: types.CallbackQuery, state: FSMContext):
    if not bot_data["channels"]:
        await call.answer("❌ Нет каналов для удаления!", show_alert=True)
        return

    # Показываем первую страницу
    await list_channels_for_removal(call, 0)
    await state.set_state(Form.remove_channel)
    await call.answer()


async def list_channels_for_removal(call: types.CallbackQuery, page: int = 0):
    if not bot_data["channels"]:
        await call.message.edit_text("❌ Нет каналов для удаления.", reply_markup=channels_kb())
        return

    # Сохраняем текущую страницу для пользователя
    current_pages[call.from_user.id] = page

    total_pages = (len(bot_data["channels"]) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE
    start_idx = page * ITEMS_PER_PAGE
    end_idx = min(start_idx + ITEMS_PER_PAGE, len(bot_data["channels"]))

    text = f"📢 Выберите каналы для удаления (страница {page + 1}/{total_pages}):\n\n"
    text += "Введите номера каналов через запятую (например: 1,3,5):\n\n"

    for i in range(start_idx, end_idx):
        channel = bot_data["channels"][i]
        mention_type = "🔒" if channel in bot_data.get("hidden_mention_channels", []) else "📝"
        text += f"{i + 1}. {channel} {mention_type}\n"

    # Создаем клавиатуру с кнопками навигации
    keyboard = []
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"remove_page_{page - 1}"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"remove_page_{page + 1}"))
        keyboard.append(nav_buttons)

    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="channels")])

    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))


@dp.callback_query(F.data.startswith("remove_page_"))
async def remove_page_handler(call: types.CallbackQuery, state: FSMContext):
    page = int(call.data.split("_")[2])
    await list_channels_for_removal(call, page)
    await call.answer()


@dp.message(Form.remove_channel)
async def remove_channel_finish(message: types.Message, state: FSMContext):
    try:
        # Получаем номера каналов из сообщения
        channel_numbers = [int(num.strip()) for num in message.text.split(',')]

        # Сортируем в обратном порядке, чтобы удаление не влияло на индексы
        channel_numbers.sort(reverse=True)

        removed_channels = []
        for num in channel_numbers:
            if 1 <= num <= len(bot_data["channels"]):
                removed_channel = bot_data["channels"].pop(num - 1)
                if removed_channel in bot_data.get("hidden_mention_channels", []):
                    bot_data["hidden_mention_channels"].remove(removed_channel)
                removed_channels.append(removed_channel)
            else:
                await message.answer(f"❌ Номер {num} неверный. Введите корректные номера.", reply_markup=main_menu_kb())
                return

        if removed_channels:
            save_data()
            await message.answer(f"✅ Удалены каналы: {', '.join(removed_channels)}", reply_markup=main_menu_kb())
        else:
            await message.answer("❌ Не было удалено ни одного канала.", reply_markup=main_menu_kb())

    except ValueError:
        await message.answer("❌ Неверный формат. Введите номера через запятую (например: 1,3,5).",
                             reply_markup=main_menu_kb())

    await state.clear()


@dp.callback_query(F.data == "hidden_mentions")
async def hidden_mentions_menu(call: types.CallbackQuery):
    await call.message.edit_text("🔒 Управление скрытыми упоминаниями:", reply_markup=hidden_mentions_kb())
    await call.answer()


@dp.callback_query(F.data == "add_hidden_channel")
async def add_hidden_channel_start(call: types.CallbackQuery):
    if not bot_data["channels"]:
        await call.answer("❌ Нет каналов для добавления!", show_alert=True)
        return

    kb = []
    for i, channel in enumerate(bot_data["channels"]):
        is_hidden = "✅" if channel in bot_data.get("hidden_mention_channels", []) else "❌"
        kb.append([InlineKeyboardButton(text=f"{i + 1}. {channel} {is_hidden}", callback_data=f"toggle_hidden_{i}")])

    kb.append([InlineKeyboardButton(text="◀️ Назад", callback_data="hidden_mentions")])

    await call.message.edit_text("Выберите канал для добавления/удаления в скрытые упоминания:",
                                 reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("toggle_hidden_"))
async def toggle_hidden_channel(call: types.CallbackQuery):
    channel_index = int(call.data.replace("toggle_hidden_", ""))

    if 0 <= channel_index < len(bot_data["channels"]):
        channel = bot_data["channels"][channel_index]
        hidden_channels = bot_data.get("hidden_mention_channels", [])

        if channel in hidden_channels:
            hidden_channels.remove(channel)
            action = "удален из"
        else:
            hidden_channels.append(channel)
            action = "добавлен в"

        bot_data["hidden_mention_channels"] = hidden_channels
        save_data()

        await call.answer(f"Канал {channel} {action} скрытые упоминания!")

        kb = []
        for i, ch in enumerate(bot_data["channels"]):
            is_hidden = "✅" if ch in bot_data.get("hidden_mention_channels", []) else "❌"
            kb.append([InlineKeyboardButton(text=f"{i + 1}. {ch} {is_hidden}", callback_data=f"toggle_hidden_{i}")])

        kb.append([InlineKeyboardButton(text="◀️ Назад", callback_data="hidden_mentions")])

        await call.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    else:
        await call.answer("❌ Неверный индекс канала!", show_alert=True)


@dp.callback_query(F.data == "list_hidden_channels")
async def list_hidden_channels(call: types.CallbackQuery):
    hidden_channels = bot_data.get("hidden_mention_channels", [])
    if not hidden_channels:
        await call.message.edit_text("❌ Нет каналов со скрытыми упоминаниями.", reply_markup=hidden_mentions_kb())
        await call.answer()
        return

    text = "🔒 Каналы со скрытыми упоминаниями:\n\n"
    for i, channel in enumerate(hidden_channels, 1):
        text += f"{i}. {channel}\n"

    await call.message.edit_text(text, reply_markup=hidden_mentions_kb())
    await call.answer()


async def mailing_loop():
    while bot_data["is_running"]:
        auth_clients = []
        for session_id, client in active_clients.items():
            if bot_data["sessions"].get(session_id, {}).get("is_authorized", False):
                auth_clients.append(client)

        if not auth_clients:
            print("Нет авторизованных сессий для рассылки")
            await asyncio.sleep(10)
            continue

        for channel in bot_data["channels"]:
            for client in auth_clients:
                try:
                    entity = await client.get_entity(channel)

                    if channel in bot_data.get("hidden_mention_channels", []):
                        participants = await get_channel_participants(client, entity)

                        message_text = bot_data["settings"]["message_text"]
                        if len(message_text) > 700:
                            message_text = message_text[:700]

                        valid_participants = [p for p in participants if hasattr(p, 'id') and p.id]

                        random.shuffle(valid_participants)

                        max_message_length = 4096
                        base_message_length = len(message_text)
                        available_length = max_message_length - base_message_length

                        mentions_html = []
                        used_ids = set()

                        for user in valid_participants:
                            if user.id in used_ids:
                                continue

                            mention_html = f'<a href="tg://user?id={user.id}">⁠</a>'
                            mention_length = len(mention_html)

                            if available_length >= mention_length:
                                mentions_html.append(mention_html)
                                available_length -= mention_length
                                used_ids.add(user.id)
                            else:
                                break

                        # Формируем финальное сообщение
                        mentions_str = ''.join(mentions_html)
                        full_message = f"{mentions_str}{message_text}"

                        try:
                            await client.send_message(entity, full_message, parse_mode='HTML')
                            print(f"Сообщение с {len(mentions_html)} скрытыми упоминаниями отправлено в {channel}")
                        except ChatWriteForbiddenError:
                            print(f"Нет прав на отправку сообщений в {channel}")
                            break
                        except Exception as e:
                            print(f"Ошибка отправки сообщения в {channel}: {e}")
                    else:
                        # Обычная рассылка
                        message_text = bot_data["settings"]["message_text"]
                        await client.send_message(entity, message_text)
                        print(f"Сообщение отправлено в {channel} через сессию {client.session.save()[:10]}...")

                    await asyncio.sleep(bot_data["settings"]["message_interval"])

                except (ChannelInvalidError, UsernameInvalidError, ValueError) as e:
                    print(f"Ошибка отправки в {channel}: {e}")
                except Exception as e:
                    print(f"Неизвестная ошибка при отправке в {channel}: {e}")

        print(f"Цикл рассылки завершен. Ожидание {bot_data['settings']['cycle_interval']} сек.")
        await asyncio.sleep(bot_data["settings"]["cycle_interval"])


@dp.callback_query(F.data == "start_mailing")
async def start_mailing(call: types.CallbackQuery):
    global mailing_task

    auth_clients = [c for c in active_clients.values()
                    if bot_data["sessions"].get(list(active_clients.keys())[list(active_clients.values()).index(c)],
                                                {}).get("is_authorized", False)]

    if not auth_clients:
        await call.answer("❌ Нет авторизованных сессий!", show_alert=True)
        return

    if not bot_data["channels"]:
        await call.answer("❌ Нет добавленных каналов!", show_alert=True)
        return

    bot_data["is_running"] = True
    save_data()

    mailing_task = asyncio.create_task(mailing_loop())
    await call.message.edit_reply_markup(reply_markup=main_menu_kb())
    await call.answer("✅ Рассылка запущена!")


@dp.callback_query(F.data == "stop_mailing")
async def stop_mailing(call: types.CallbackQuery):
    global mailing_task

    bot_data["is_running"] = False
    save_data()

    if mailing_task:
        mailing_task.cancel()
        mailing_task = None

    await call.message.edit_reply_markup(reply_markup=main_menu_kb())
    await call.answer("⏹ Рассылка остановлена!")


async def main():
    load_data()
    await init_clients()
    if bot_data["is_running"]:
        global mailing_task
        mailing_task = asyncio.create_task(mailing_loop())
    await dp.start_polling(bot)


if __name__ == '__main__':
    asyncio.run(main())