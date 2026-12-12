import logging
import random
import string
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

# ==================== НАСТРОЙКИ ====================
TOKEN = "9131635760:AAECMuYg8T8HmSC9QBdsjEClYzUEDSxm0T0"                    # Токен от BotFather
BOT_USERNAME = "SecretSanta202508754Bot"      # Username бота без @
# ===================================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Хранилище игр (в памяти, при перезапуске бота сбросится)
games = {}  # game_code: {"organizer": user_id, "participants": {user_id: name}, "started": bool}


def generate_game_code(length=6):
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


def is_derangement(perm):
    """Проверяет, что никто не дарит сам себе"""
    return all(perm[i] != i for i in range(len(perm)))


def create_secret_santa_pairs(participants):
    """Создаёт случайное распределение без фиксированных точек"""
    ids = list(participants.keys())
    if len(ids) < 2:
        return None

    while True:
        shuffled = ids.copy()
        random.shuffle(shuffled)
        if is_derangement(shuffled):
            return dict(zip(ids, shuffled))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    args = context.args

    if args:
        # Присоединение по ссылке
        game_code = args[0].upper()
        await join_game(update, context, game_code)
        return

    await update.message.reply_text(
        "Привет! Я бот для игры «Тайный Санта».\n\n"
        "Команды:\n"
        "/create — создать новую игру\n"
        "Или перейди по ссылке от организатора, чтобы присоединиться."
    )


async def create_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    # Проверяем, не участвует ли уже в какой-то игре
    for code, game in games.items():
        if user_id in game["participants"] and not game["started"]:
            await update.message.reply_text("Ты уже участвуешь в активной игре. Сначала доиграй её.")
            return

    game_code = generate_game_code()
    games[game_code] = {
        "organizer": user_id,
        "participants": {},
        "started": False,
    }

    context.user_data["game_code"] = game_code
    context.user_data["state"] = "waiting_name"

    await update.message.reply_text(
        f"Игра создана! Код игры: <b>{game_code}</b>\n\n"
        "Теперь напиши своё имя (как его будут видеть другие игроки):",
        parse_mode="HTML",
    )


async def join_game(update: Update, context: ContextTypes.DEFAULT_TYPE, game_code: str):
    user = update.effective_user
    user_id = user.id

    if game_code not in games:
        await update.message.reply_text("Такой игры не существует или она уже закончилась.")
        return

    game = games[game_code]

    if game["started"]:
        await update.message.reply_text("Эта игра уже началась, присоединиться нельзя.")
        return

    if user_id in game["participants"]:
        await update.message.reply_text("Ты уже в этой игре.")
        return

    context.user_data["game_code"] = game_code
    context.user_data["state"] = "waiting_name"

    await update.message.reply_text(
        f"Ты присоединяешься к игре <b>{game_code}</b>.\n\n"
        "Напиши своё имя (как его будут видеть другие):",
        parse_mode="HTML",
    )


async def handle_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id
    name = update.message.text.strip()

    if context.user_data.get("state") != "waiting_name":
        return

    if len(name) < 2 or len(name) > 30:
        await update.message.reply_text("Имя должно быть от 2 до 30 символов. Попробуй ещё раз:")
        return

    game_code = context.user_data.get("game_code")
    if not game_code or game_code not in games:
        await update.message.reply_text("Ошибка: игра не найдена. Начни заново.")
        return

    game = games[game_code]
    game["participants"][user_id] = name

    context.user_data["state"] = None

    # Если это организатор — отправляем ссылку
    if user_id == game["organizer"]:
        link = f"https://t.me/{BOT_USERNAME}?start={game_code}"
        keyboard = [[InlineKeyboardButton("Начать игру", callback_data=f"start_{game_code}")]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"Отлично, {name}!\n\n"
            f"Ссылка для приглашения игроков:\n{link}\n\n"
            f"Когда все присоединятся — нажми кнопку ниже.",
            reply_markup=reply_markup,
        )
    else:
        await update.message.reply_text(
            f"Ты успешно присоединился к игре как <b>{name}</b>!\n"
            "Жди, пока организатор начнёт игру.",
            parse_mode="HTML",
        )

        # Уведомляем организатора
        try:
            organizer_id = game["organizer"]
            count = len(game["participants"])
            await context.bot.send_message(
                organizer_id,
                f"Новый участник: <b>{name}</b>\nВсего участников: {count}",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить организатора: {e}")


async def start_game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data
    if not data.startswith("start_"):
        return

    game_code = data.split("_", 1)[1]

    if game_code not in games:
        await query.edit_message_text("Игра не найдена.")
        return

    game = games[game_code]

    if user_id != game["organizer"]:
        await query.answer("Только организатор может начать игру.", show_alert=True)
        return

    if game["started"]:
        await query.edit_message_text("Игра уже началась.")
        return

    participants = game["participants"]
    if len(participants) < 2:
        await query.answer("Нужно минимум 2 участника!", show_alert=True)
        return

    pairs = create_secret_santa_pairs(participants)
    if not pairs:
        await query.edit_message_text("Ошибка при распределении. Попробуй ещё раз.")
        return

    game["started"] = True

    # Рассылаем каждому его «жертву»
    for giver_id, receiver_id in pairs.items():
        receiver_name = participants[receiver_id]
        try:
            await context.bot.send_message(
                giver_id,
                f"Игра началась!\n\n"
                f"Ты даришь подарок: <b>{receiver_name}</b>",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Не удалось отправить сообщение {giver_id}: {e}")

    await query.edit_message_text(
        f"Игра запущена! Всем участникам разосланы имена.\n"
        f"Участников: {len(participants)}"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    found = False

    for code, game in games.items():
        if user_id in game["participants"] and not game["started"]:
            names = "\n".join(f"• {name}" for name in game["participants"].values())
            text = (
                f"Твоя игра: <b>{code}</b>\n"
                f"Участников: {len(game['participants'])}\n\n"
                f"{names}"
            )
            if user_id == game["organizer"]:
                keyboard = [[InlineKeyboardButton("Начать игру", callback_data=f"start_{code}")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await update.message.reply_text(text, parse_mode="HTML", reply_markup=reply_markup)
            else:
                await update.message.reply_text(text, parse_mode="HTML")
            found = True
            break

    if not found:
        await update.message.reply_text("Ты не участвуешь ни в одной активной игре.")


def main():
    application = Application.builder().token(TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("create", create_game))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CallbackQueryHandler(start_game_callback, pattern="^start_"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_name))

    print("Бот запущен...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
