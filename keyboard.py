from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def quiz_manage_kb(quiz_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Savol qo‘shish", callback_data=f"add_question:{quiz_id}")],
        [InlineKeyboardButton(text="📋 Savollar ro‘yxati", callback_data=f"list_questions:{quiz_id}")],
        [InlineKeyboardButton(text="❌ Yakunlash", callback_data="finish_quiz")]
    ])

def options_keyboard(options: list, correct_id: int | None):
    kb = InlineKeyboardBuilder()
    for opt in options:
        text = opt["text"]
        if opt["id"] == correct_id:
            text = f"✅ {text}"

        kb.button(
            text=text,
            callback_data=f"set_correct:{opt['id']}"
        )

    kb.button(text="💾 Tasdiqlash", callback_data="confirm_question")
    kb.button(text="❌ Bekor qilish", callback_data="cancel_question")
    return kb.as_markup()

def main_kb():
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔖 Fan yaratish"), KeyboardButton(text="📕 Fanlar ro'yxati")],
            [KeyboardButton(text="📚 Mavzu yaratish"), KeyboardButton(text="🧑‍💻 Test yaratish")]
        ],
        resize_keyboard=True
    )
    return kb

def quiz_nav_keyboard():
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⬅️ Oldingi", callback_data="quiz_prev"),
                InlineKeyboardButton(text="➡️ Keyingi", callback_data="quiz_next"),
            ],
            [
                InlineKeyboardButton(text="❌ Testni tugatish", callback_data="quiz_finish")
            ]
        ]
    )
    return kb
