import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.filters import Command

TOKEN = "8981263468:AAHFp84fAH8nhxJvhoAAQlc-h_U_m_3ZBhE"
OWNER_ID = 5845246553  # <-- Вставь сюда свой Telegram ID

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())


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


# -------- Команда /start --------
@dp.message(Command("start"))
async def start(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Жалоба на игрока", callback_data="player")],
        [InlineKeyboardButton(text="Жалоба на администратора", callback_data="admin")]
    ])
    await message.answer("Добро пожаловать в поддержку сервера NightTime\nВыберите категорию:", reply_markup=keyboard)


# -------- Жалоба на игрока --------
@dp.callback_query(F.data == "player")
async def complaint_player(call: CallbackQuery, state: FSMContext):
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
    await message.answer("Прикрепите доказательства (или напишите 'нет'):")
    await state.set_state(ComplaintPlayer.proof)


@dp.message(ComplaintPlayer.proof)
async def player_proof(message: Message, state: FSMContext):
    await state.update_data(proof=message.text)
    data = await state.get_data()

    text = (
        "📌 *Жалоба на игрока*\n\n"
        f"👤 Ваш ник: {data['nickname']}\n"
        f"🎮 Игрок: {data['player_nick']}\n"
        f"📝 Суть: {data['reason']}\n"
        f"📎 Доказательства: {data['proof']}"
    )

    await bot.send_message(OWNER_ID, text, parse_mode="Markdown")
    await message.answer("✅ Ваша жалоба отправлена администрации!")
    await state.clear()


# -------- Жалоба на администратора --------
@dp.callback_query(F.data == "admin")
async def complaint_admin(call: CallbackQuery, state: FSMContext):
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
    await message.answer("Прикрепите доказательства (или напишите 'нет'):")
    await state.set_state(ComplaintAdmin.proof)


@dp.message(ComplaintAdmin.proof)
async def admin_proof(message: Message, state: FSMContext):
    await state.update_data(proof=message.text)
    data = await state.get_data()

    text = (
        "📌 *Жалоба на администратора*\n\n"
        f"👤 Ваш ник: {data['nickname']}\n"
        f"🛡 Администратор: {data['admin_nick']}\n"
        f"📝 Суть: {data['reason']}\n"
        f"📎 Доказательства: {data['proof']}"
    )

    await bot.send_message(OWNER_ID, text, parse_mode="Markdown")
    await message.answer("✅ Ваша жалоба отправлена владельцу сервера!")
    await state.clear()


# -------- Запуск --------
async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())