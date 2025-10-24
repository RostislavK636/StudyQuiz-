# utils/keyboards.py
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove


def main_menu_kb():
    """Главное меню с кнопкой 'Я преподаватель' (для входа в режим преподавателя)"""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👨‍🏫 Я преподаватель")],
            [KeyboardButton(text="🎓 Указать группу")],
            [KeyboardButton(text="📊 Результаты группы")],
            [KeyboardButton(text="👤 Оценки студента")],
            [KeyboardButton(text="📈 Статистика группы")]
        ],
        resize_keyboard=True
    )


def teacher_working_menu_kb():
    """Меню преподавателя без кнопки 'Я преподаватель' (когда преподаватель уже работает)"""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎓 Указать группу")],
            [KeyboardButton(text="📊 Результаты группы")],
            [KeyboardButton(text="👤 Оценки студента")],
            [KeyboardButton(text="📈 Статистика группы")]
        ],
        resize_keyboard=True
    )


def yes_no_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Да")], [KeyboardButton(text="Нет")]],
        resize_keyboard=True
    )


def teacher_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📚 Мои темы")],
            [KeyboardButton(text="➕ Добавить тему"), KeyboardButton(text="➖ Удалить тему")],
            [KeyboardButton(text="🏠 Главное меню")],
        ],
        resize_keyboard=True
    )


def topic_menu_kb(topics: list[str]):
    buttons = [[KeyboardButton(text=t)] for t in topics]
    buttons.append([KeyboardButton(text="➕ Добавить новую тему")])
    buttons.append([KeyboardButton(text="🗑 Удалить тему")])
    buttons.append([KeyboardButton(text="⬅ Назад к группам")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def question_actions_kb():
    """Кнопки управления вопросами"""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✏️ Редактировать вопросы")],
            [KeyboardButton(text="🗑 Удалить вопрос")],
            [KeyboardButton(text="⬅ Назад к темам")],
        ],
        resize_keyboard=True
    )


def remove_keyboard():
    """Удаляет клавиатуру"""
    return ReplyKeyboardRemove()
