from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


TODAY_BUTTON = "📅 Расписание на сегодня"
TOMORROW_BUTTON = "📅 Расписание на завтра"
EXAMS_BUTTON = "📝 Расписание экзаменов"
SET_GROUP_BUTTON = "👥 Изменить группу"


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=TODAY_BUTTON), KeyboardButton(text=TOMORROW_BUTTON)],
            [KeyboardButton(text=EXAMS_BUTTON)],
            [KeyboardButton(text=SET_GROUP_BUTTON)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие",
    )
