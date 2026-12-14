import telebot
import os
import json
from datetime import datetime
from dotenv import load_dotenv
from telebot import types

load_dotenv()

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
BOOKINGS_FILE = "bookings.json"

if not BOT_TOKEN or not ADMIN_ID:
    raise ValueError("Не найдены переменные окружения! Проверь .env")

bot = telebot.TeleBot(BOT_TOKEN)

# Расписание (меняй здесь даты и время)
SLOTS = {
    "Пн 15.12": ["10:00", "12:00", "15:00"],
    "Вт 16.12": ["11:00", "14:00", "17:00"],
    "Ср 17.12": ["09:00", "13:00", "16:00"],
}

# --- РАБОТА С БАЗОЙ (JSON) ---
def load_bookings():
    """Загружает все записи. Если файл битый или отсутствует — возвращает пустой список."""
    try:
        with open(BOOKINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            # Защита: если вдруг там не список, делаем список
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_booking(entry):
    """Добавляет запись и перезаписывает файл целиком — так JSON никогда не сломается."""
    data = load_bookings()
    data.append(entry)
    with open(BOOKINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def is_slot_taken(day, time_str):
    """Проверяет, занят ли слот."""
    for b in load_bookings():
        if b.get("day") == day and b.get("time") == time_str:
            return True
    return False

# --- КЛАВИАТУРЫ ---
def get_days_keyboard():
    kb = types.InlineKeyboardMarkup()
    for day in SLOTS:
        kb.add(types.InlineKeyboardButton(day, callback_data=f"day_{day}"))
    return kb

def get_times_keyboard(day):
    kb = types.InlineKeyboardMarkup()
    if day not in SLOTS:
        return kb
    for t in SLOTS[day]:
        status = "❌ занято" if is_slot_taken(day, t) else "✅ свободно"
        btn_text = f"{t} — {status}"
        callback = "none" if is_slot_taken(day, t) else f"time_{day}_{t}"
        kb.add(types.InlineKeyboardButton(btn_text, callback_data=callback))
    kb.add(types.InlineKeyboardButton("⬅️ Назад к дням", callback_data="back_days"))
    return kb

# --- ОБРАБОТЧИКИ ---
@bot.message_handler(commands=["start"])
def send_welcome(message):
    bot.send_message(
        message.chat.id,
        "👋 Привет! Я помогу записаться на занятие.\n\nВыбери удобный день:",
        reply_markup=get_days_keyboard()
    )

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    data = call.data

    # Кнопка «Назад к дням»
    if data == "back_days":
        bot.edit_message_text(
            "Выбери день:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=get_days_keyboard()
        )
        bot.answer_callback_query(call.id)
        return

    # Выбор дня
    if data.startswith("day_"):
        day = data.replace("day_", "")
        bot.edit_message_text(
            f"🗓 День: {day}\nВыбери время:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=get_times_keyboard(day)
        )
        bot.answer_callback_query(call.id)
        return

    # Нажатие на занятое время
    if data == "none":
        bot.answer_callback_query(call.id, "Это время уже занято. Выбери другое.")
        return

    # Выбор времени (запись)
    if data.startswith("time_"):
        parts = data.split("_", 2)  # time_Пн 15.12_10:00
        if len(parts) != 3:
            bot.answer_callback_query(call.id, "Ошибка обработки времени.")
            return
        _, day, time_str = parts

        # Повторная проверка: слот мог занять кто-то другой за эти миллисекунды
        if is_slot_taken(day, time_str):
            bot.answer_callback_query(call.id, "Кто-то успел раньше! Выбери другое время.")
            bot.edit_message_text(
                f"🗓 День: {day}\nВремя занято, выбери другое:",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_times_keyboard(day)
            )
            return

        # Создаём запись
        entry = {
            "day": day,
            "time": time_str,
            "user_name": call.from_user.first_name,
            "username": f"@{call.from_user.username}" if call.from_user.username else "без ника",
            "telegram_id": call.from_user.id,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
        }
        save_booking(entry)

        # Подтверждение пользователю
        bot.edit_message_text(
            f"✅ Отлично! Ты записан:\n🗓 {day}, ⏰ {time_str}\n\nДо встречи! 👋",
            call.message.chat.id,
            call.message.message_id
        )

        # Уведомление админу
        admin_text = (
            f"🆕 НОВАЯ ЗАПИСЬ\n\n"
            f"🗓 День: {day}\n"
            f"⏰ Время: {time_str}\n"
            f"👤 Ученик: {entry['user_name']} {entry['username']}\n"
            f"📅 Записался: {entry['created_at']}"
        )
        try:
            bot.send_message(ADMIN_ID, admin_text)
        except Exception as e:
            print(f"Не удалось отправить уведомление админу: {e}")

        bot.answer_callback_query(call.id, "Запись подтверждена!")
        return

if __name__ == "__main__":
    print("🚀 Бот запущен...")
    bot.infinity_polling()
