import asyncio
import os
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, User
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.filters import Command
from aiogram.exceptions import TelegramMigrateToChat, TelegramBadRequest

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["BOT_TOKEN"]
OWNER_ID = int(os.environ["OWNER_ID"])
GROUP_ID = int(os.environ["GROUP_ID"])

# Актуальный ID супергруппы (после миграции)
ACTUAL_GROUP_ID = -1003906681197

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Словарь: message_id сообщения в группе -> user_id отправителя
pending_replies: dict[int, int] = {}


async def send_to_group(text: str, user_id: int, photo_id: str = None, parse_mode: str = "MarkdownV2"):
    """Отправляет сообщение в группу и сохраняет маппинг message_id -> user_id."""
    for chat_id in [ACTUAL_GROUP_ID, GROUP_ID]:
        try:
            if photo_id:
                sent = await bot.send_photo(chat_id, photo_id, caption=text, parse_mode=parse_mode)
            else:
                sent = await bot.send_message(chat_id, text, parse_mode=parse_mode)
            pending_replies[sent.message_id] = user_id
            logging.info(f"Сохранён маппинг: message_id={sent.message_id} -> user_id={user_id}")
            return
        except TelegramMigrateToChat as e:
            logging.warning(f"Группа мигрировала, новый ID: {e.migrate_to_chat_id}")
            try:
                if photo_id:
                    sent = await bot.send_photo(e.migrate_to_chat_id, photo_id, caption=text, parse_mode=parse_mode)
                else:
                    sent = await bot.send_message(e.migrate_to_chat_id, text, parse_mode=parse_mode)
                pending_replies[sent.message_id] = user_id
                return
            except Exception as inner_e:
                raise inner_e
        except TelegramBadRequest as e:
            if "migrated" in str(e).lower() or chat_id == GROUP_ID:
                continue
            raise
    raise RuntimeError("Не удалось отправить сообщение ни в один из ID группы")


# -------- Вспомогательная функция: строка об отправителе --------
def sender_info(user: User) -> str:
    full_name = user.full_name
    if user.username:
        link = f"[{full_name}](https://t.me/{user.username})"
    else:
        link = f"[{full_name}](tg://user?id={user.id})"
    return f"{link} (`{user.id}`)"


# -------- Состояния --------
class ComplaintPlayer(StatesGroup):
    nickname = State()
    player_nick = State()
    reason = State()
    proof = State()


class ComplaintAdmin(StatesGroup):
    nickname = State()
    admin_nick = State()
    reason = State()
    proof = State()


class AskQuestion(StatesGroup):
    nickname = State()
    question = State()


# -------- Команда /getid --------
@dp.message(Command("getid"))
async def get_id(message: Message):
    await message.answer(f"🆔 ID этого чата: <code>{message.chat.id}</code>", parse_mode="HTML")


# -------- Команда /start --------
@dp.message(Command("start"))
async def start(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Жалоба на игрока", callback_data="player")],
        [InlineKeyboardButton(text="🛡 Жалоба на администратора", callback_data="admin")],
        [InlineKeyboardButton(text="❓ Задать вопрос", callback_data="question")]
    ])
    await message.answer("Добро пожаловать в поддержку сервера NightTime\nВыберите категорию:", reply_markup=keyboard)


# -------- Ответ из группы -> ЛС пользователю --------
@dp.message(F.chat.id.in_({ACTUAL_GROUP_ID, GROUP_ID}) & F.reply_to_message)
async def group_reply_handler(message: Message):
    replied_id = message.reply_to_message.message_id
    user_id = pending_replies.get(replied_id)

    if not user_id:
        return

    # Не пересылаем ответы самого бота
    if message.from_user and message.from_user.id == (await bot.get_me()).id:
        return

    admin_name = message.from_user.full_name if message.from_user else "Администратор"

    try:
        if message.photo:
            await bot.send_photo(
                user_id,
                message.photo[-1].file_id,
                caption=f"📬 *Ответ от администрации:*\n\n{message.caption or ''}",
                parse_mode="Markdown"
            )
        elif message.text:
            await bot.send_message(
                user_id,
                f"📬 *Ответ от администрации:*\n\n{message.text}",
                parse_mode="Markdown"
            )
        logging.info(f"Ответ от {admin_name} переслан пользователю {user_id}")
    except Exception as e:
        logging.error(f"Не удалось переслать ответ пользователю {user_id}: {e}")


# -------- Жалоба на игрока --------
@dp.callback_query(F.data == "player")
async def complaint_player(call: CallbackQuery, state: FSMContext):
    await state.update_data(sender_id=call.from_user.id,
                            sender_name=call.from_user.full_name,
                            sender_username=call.from_user.username)
    await call.message.answer("Введите ваш никнейм:")
    await state.set_state(ComplaintPlayer.nickname)
    await call.answer()


@dp.message(ComplaintPlayer.nickname)
async def player_nickname(message: Message, state: FSMContext):
    await state.update_data(nickname=message.text)
    await message.answer("Введите никнейм игрока:")
    await state.set_state(ComplaintPlayer.player_nick)


@dp.message(ComplaintPlayer.player_nick)
async def player_target(message: Message, state: FSMContext):
    await state.update_data(player_nick=message.text)
    await message.answer("Опишите суть жалобы:")
    await state.set_state(ComplaintPlayer.reason)


@dp.message(ComplaintPlayer.reason)
async def player_reason(message: Message, state: FSMContext):
    await state.update_data(reason=message.text)
    await message.answer("Прикрепите доказательства (фото или напишите 'нет'):")
    await state.set_state(ComplaintPlayer.proof)


@dp.message(ComplaintPlayer.proof)
async def player_proof(message: Message, state: FSMContext):
    if message.photo:
        await state.update_data(proof="[фото]", proof_photo=message.photo[-1].file_id)
    else:
        await state.update_data(proof=message.text or "нет")

    data = await state.get_data()
    uid = data.get("sender_id")
    full_name = data.get("sender_name", "Неизвестно")
    username = data.get("sender_username")
    tg_link = f"[{full_name}](https://t.me/{username})" if username else f"[{full_name}](tg://user?id={uid})"

    text = (
        "📌 *Жалоба на игрока*\n\n"
        f"👤 Ваш ник: {data['nickname']}\n"
        f"🎮 Игрок: {data['player_nick']}\n"
        f"📝 Суть: {data['reason']}\n"
        f"📎 Доказательства: {data['proof']}\n\n"
        f"📨 Отправитель: {tg_link} \\(`{uid}`\\)"
    )

    try:
        await send_to_group(text, user_id=uid, photo_id=data.get("proof_photo"))
        await message.answer("✅ Ваша жалоба отправлена администрации!")
    except Exception as e:
        logging.error(f"Ошибка отправки жалобы в группу: {e}")
        await message.answer(f"❌ Не удалось отправить жалобу. Ошибка: {e}")

    await state.clear()


# -------- Жалоба на администратора --------
@dp.callback_query(F.data == "admin")
async def complaint_admin(call: CallbackQuery, state: FSMContext):
    await state.update_data(sender_id=call.from_user.id,
                            sender_name=call.from_user.full_name,
                            sender_username=call.from_user.username)
    await call.message.answer("Введите ваш ник:")
    await state.set_state(ComplaintAdmin.nickname)
    await call.answer()


@dp.message(ComplaintAdmin.nickname)
async def admin_nickname(message: Message, state: FSMContext):
    await state.update_data(nickname=message.text)
    await message.answer("Введите ник администратора:")
    await state.set_state(ComplaintAdmin.admin_nick)


@dp.message(ComplaintAdmin.admin_nick)
async def admin_target(message: Message, state: FSMContext):
    await state.update_data(admin_nick=message.text)
    await message.answer("Опишите суть жалобы:")
    await state.set_state(ComplaintAdmin.reason)


@dp.message(ComplaintAdmin.reason)
async def admin_reason(message: Message, state: FSMContext):
    await state.update_data(reason=message.text)
    await message.answer("Прикрепите доказательства (фото или напишите 'нет'):")
    await state.set_state(ComplaintAdmin.proof)


@dp.message(ComplaintAdmin.proof)
async def admin_proof(message: Message, state: FSMContext):
    if message.photo:
        await state.update_data(proof="[фото]", proof_photo=message.photo[-1].file_id)
    else:
        await state.update_data(proof=message.text or "нет")

    data = await state.get_data()
    uid = data.get("sender_id")
    full_name = data.get("sender_name", "Неизвестно")
    username = data.get("sender_username")
    tg_link = f"[{full_name}](https://t.me/{username})" if username else f"[{full_name}](tg://user?id={uid})"

    text = (
        "📌 *Жалоба на администратора*\n\n"
        f"👤 Ваш ник: {data['nickname']}\n"
        f"🛡 Администратор: {data['admin_nick']}\n"
        f"📝 Суть: {data['reason']}\n"
        f"📎 Доказательства: {data['proof']}\n\n"
        f"📨 Отправитель: {tg_link} \\(`{uid}`\\)"
    )

    try:
        await send_to_group(text, user_id=uid, photo_id=data.get("proof_photo"))
        await message.answer("✅ Ваша жалоба отправлена администрации!")
    except Exception as e:
        logging.error(f"Ошибка отправки жалобы в группу: {e}")
        await message.answer(f"❌ Не удалось отправить жалобу. Ошибка: {e}")

    await state.clear()


# -------- Задать вопрос --------
@dp.callback_query(F.data == "question")
async def ask_question(call: CallbackQuery, state: FSMContext):
    await state.update_data(sender_id=call.from_user.id,
                            sender_name=call.from_user.full_name,
                            sender_username=call.from_user.username)
    await call.message.answer("Введите ваш никнейм:")
    await state.set_state(AskQuestion.nickname)
    await call.answer()


@dp.message(AskQuestion.nickname)
async def question_nickname(message: Message, state: FSMContext):
    await state.update_data(nickname=message.text)
    await message.answer("Напишите ваш вопрос:")
    await state.set_state(AskQuestion.question)


@dp.message(AskQuestion.question)
async def question_text(message: Message, state: FSMContext):
    await state.update_data(question=message.text)
    data = await state.get_data()
    uid = data.get("sender_id")
    full_name = data.get("sender_name", "Неизвестно")
    username = data.get("sender_username")
    tg_link = f"[{full_name}](https://t.me/{username})" if username else f"[{full_name}](tg://user?id={uid})"

    text = (
        "❓ *Вопрос от игрока*\n\n"
        f"👤 Ник: {data['nickname']}\n"
        f"💬 Вопрос: {data['question']}\n\n"
        f"📨 Отправитель: {tg_link} \\(`{uid}`\\)"
    )

    try:
        await send_to_group(text, user_id=uid)
        await message.answer("✅ Ваш вопрос отправлен администрации! Ожидайте ответа.")
    except Exception as e:
        logging.error(f"Ошибка отправки вопроса в группу: {e}")
        await message.answer(f"❌ Не удалось отправить вопрос. Ошибка: {e}")

    await state.clear()


# -------- Запуск --------
async def main():
    logging.info(f"Бот запущен. OWNER_ID = {OWNER_ID}, GROUP_ID = {GROUP_ID}, ACTUAL_GROUP_ID = {ACTUAL_GROUP_ID}")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
