import asyncio
import json
import logging
import sqlite3
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    PreCheckoutQuery,
    WebAppInfo,
)

# ⚠️ Рекомендуется перевыпустить токен в @BotFather после публикации в чате
BOT_TOKEN = "9090708434:AAGAukNPfP98N57kI3_y5gis9gC1oZnGOT8"
WEBAPP_URL = "https://deladrerov-dev.github.io/Vitrina/"
ADMIN_ID = 8763507111  # Укажи свой числовой Telegram ID

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DB_PATH = "vitrina_users.db"

CLAIM_TEXT = (
    "‼️Чтобы забрать выигрыш, заплати 15 звезд! Кнопка внизу! "
    "Дальше тебе отпишет администрация, и выдаст тебе твой нфт! "
    "Ждать примерно 10 минут."
)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_user(user: types.User):
    if not user:
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (user_id, username, full_name)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            full_name = excluded.full_name
        """,
        (user.id, user.username or "", user.full_name or ""),
    )
    conn.commit()
    conn.close()


def get_all_user_ids() -> list[int]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM users")
    rows = cur.fetchall()
    conn.close()
    return [r[0] for r in rows]


def is_admin(user_id: int | None) -> bool:
    return user_id is not None and user_id == ADMIN_ID


async def send_stars_invoice(chat_id: int, item_payload: str = "nft"):
    await bot.send_invoice(
        chat_id=chat_id,
        title="Получение выигрыша NFT",
        description=CLAIM_TEXT,
        payload=f"vitrina_15xtr:{item_payload}",
        provider_token="",  # Для Telegram Stars (XTR) всегда пустая строка
        currency="XTR",
        prices=[LabeledPrice(label="Оплата получения NFT", amount=15)],
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⭐️ Заплатить 15 звезд", pay=True)]
            ]
        ),
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject):
    save_user(message.from_user)

    if command.args and command.args.startswith("pay15"):
        item_payload = command.args.replace("pay15_", "", 1) or "nft"
        await message.answer(CLAIM_TEXT)
        await send_stars_invoice(message.chat.id, item_payload)
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✨ Открыть Vitrina",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ]
        ]
    )
    await message.answer(
        "Добро пожаловать в **Vitrina** (`@Vitrina18Bot`)! Нажми кнопку ниже, чтобы открыть витрину и крутить NFT.",
        parse_mode="Markdown",
        reply_markup=kb,
    )


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    save_user(message.from_user)
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    total = len(get_all_user_ids())
    await message.answer(f"📊 Всего пользователей в базе: **{total}**", parse_mode="Markdown")


@dp.message(Command("broadcast"))
async def cmd_broadcast(message: types.Message, command: CommandObject):
    save_user(message.from_user)
    if not is_admin(message.from_user.id if message.from_user else None):
        return

    # Можно написать `/broadcast Текст` или ответить командой `/broadcast` на любое сообщение/фото
    users = get_all_user_ids()
    if not users:
        await message.answer("База пользователей пока пуста.")
        return

    status_msg = await message.answer(f"⏳ Начинаю рассылку по {len(users)} пользователям...")
    sent = 0
    failed = 0

    for uid in users:
        try:
            if message.reply_to_message:
                await bot.copy_message(
                    chat_id=uid,
                    from_chat_id=message.chat.id,
                    message_id=message.reply_to_message.message_id,
                )
            elif command.args:
                await bot.send_message(uid, command.args)
            else:
                await status_msg.edit_text(
                    "Укажи текст после команды: `/broadcast Привет, новый дроп!`\n"
                    "Или ответь `/broadcast` на нужный пост/картинку.",
                    parse_mode="Markdown",
                )
                return
            sent += 1
            await asyncio.sleep(0.05)  # Небольшая пауза, чтобы не упереться в лимиты Telegram
        except Exception:
            failed += 1

    await status_msg.edit_text(
        f"✅ Рассылка завершена!\nДоставлено: **{sent}**\nНе доставлено (блок/удалён): **{failed}**",
        parse_mode="Markdown",
    )


@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message):
    save_user(message.from_user)
    try:
        data = json.loads(message.web_app_data.data)
    except Exception:
        data = {}

    if data.get("action") == "pay_15_stars":
        item_payload = str(data.get("nft_file") or "nft")
        await message.answer(CLAIM_TEXT)
        await send_stars_invoice(message.chat.id, item_payload)


@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    save_user(pre_checkout_query.from_user)
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    save_user(message.from_user)
    payment = message.successful_payment
    user = message.from_user

    await message.answer(
        "✅ Оплата 15 ⭐️ получена! Ожидай, администрация свяжется с тобой примерно в течение 10 минут и выдаст твой NFT."
    )

    username = f"@{user.username}" if user.username else f"ID: {user.id}"
    try:
        await bot.send_message(
            ADMIN_ID,
            f"💰 Новая оплата 15 ⭐️ в Vitrina (@Vitrina18Bot)!\n"
            f"Пользователь: {user.full_name} ({username})\n"
            f"Payload: `{payment.invoice_payload}`",
            parse_mode="Markdown",
        )
    except Exception as e:
        logging.error(f"Не удалось отправить уведомление администратору: {e}")


@dp.message()
async def track_any_message(message: types.Message):
    save_user(message.from_user)


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())