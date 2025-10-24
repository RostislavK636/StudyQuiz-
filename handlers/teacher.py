from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.filters import StateFilter, Command, CommandObject
import sqlite3
import json
import math
import csv
import os
import tempfile
from datetime import datetime
from utils.keyboards import (
    main_menu_kb,
    teacher_working_menu_kb,
    topic_menu_kb,
    question_actions_kb,
    remove_keyboard,
)
from handlers.start import get_personalized_menu_kb
from config import DB_PATH

router = Router()

# FSM
class TeacherFlow(StatesGroup):
    waiting_for_group_choice = State()
    waiting_for_new_group_name = State()
    waiting_for_subject_choice = State()  # Новое состояние для выбора предмета
    waiting_for_new_subject_name = State()  # Новое состояние для создания предмета
    waiting_for_topic_choice = State()
    waiting_for_new_topic_name = State()
    waiting_for_question_count = State()
    waiting_for_ai_response = State()
    waiting_for_question_id_edit = State()
    waiting_for_new_question_text = State()
    waiting_for_new_correct_answer = State()
    waiting_for_new_options = State()
    waiting_for_question_id_delete = State()
    waiting_for_topic_to_delete = State()
    viewing_topic = State()


# ───────────────────────────────
# Вход преподавателя
# ───────────────────────────────
@router.message(F.text == "👨‍🏫 Я преподаватель")
async def choose_group(message: Message, state: FSMContext):
    """Показать список групп"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


# ───────────────────────────────
# Выбор группы
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_group_choice)
async def select_group(message: Message, state: FSMContext):
    """Выбор группы и показ тем"""
    if message.text == "⬅ Назад":
        # Показываем меню преподавателя без кнопки "Я преподаватель"
        await message.answer("🏠 Меню преподавателя", reply_markup=teacher_working_menu_kb())
        await state.clear()
        return
    
    if message.text == "➕ Добавить новую группу":
        await message.answer("Введите название новой группы:", reply_markup=remove_keyboard())
        await state.set_state(TeacherFlow.waiting_for_new_group_name)
        return
        
    group_name = message.text.strip()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cur.fetchone()

    if not group:
        await message.answer("Такой группы нет. Попробуйте снова.")
        return

    await state.update_data(group_id=group["id"], group_name=group_name)
    
    # Показываем предметы для этой группы
    await show_group_subjects(message, state, group["id"], group_name)


# ───────────────────────────────
# Вспомогательная функция для показа предметов группы
# ───────────────────────────────
async def show_group_subjects(message: Message, state: FSMContext, group_id: int, group_name: str):
    """Показать предметы для конкретной группы"""
    telegram_id = message.from_user.id
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        
        # Получаем ID преподавателя
        cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
        teacher = cur.fetchone()
        if not teacher:
            await message.answer("Ошибка: преподаватель не найден.")
            return
        
        # Получаем предметы, которые уже ведет этот преподаватель для этой группы
        cur.execute("""
            SELECT DISTINCT s.name
            FROM subjects s
            JOIN group_subjects gs ON s.id = gs.subject_id
            WHERE gs.group_id = ? AND gs.teacher_id = ?
            ORDER BY s.name
        """, (group_id, teacher["id"]))
        existing_subjects = [r["name"] for r in cur.fetchall()]

    if not existing_subjects:
        # Показываем только кнопки "Добавить предмет" и "Назад"
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="➕ Добавить предмет")]] +
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("У вас пока нет предметов для этой группы. Создайте первый предмет.", reply_markup=kb)
        await state.set_state(TeacherFlow.waiting_for_new_subject_name)
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=s)] for s in existing_subjects] + 
                 [[KeyboardButton(text="➕ Добавить новый предмет")]] +
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    
    await message.answer(
        f"📚 Выберите предмет для группы «{group_name}»:",
        reply_markup=kb
    )
    await state.set_state(TeacherFlow.waiting_for_subject_choice)


# ───────────────────────────────
# Добавление новой группы
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_new_group_name)
async def add_new_group(message: Message, state: FSMContext):
    """Добавление новой группы"""
    group_name = message.text.strip()
    telegram_id = message.from_user.id

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        
        # Проверяем, существует ли уже такая группа
        cur.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        if cur.fetchone():
            await message.answer("Такая группа уже существует. Попробуйте другое название.")
            return
        
        # Добавляем новую группу
        cur.execute("INSERT INTO groups (name) VALUES (?)", (group_name,))
        conn.commit()
        
        # Связываем преподавателя с группой
        cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
        teacher = cur.fetchone()
        cur.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cur.fetchone()
        
        if teacher and group:
            cur.execute(
                "INSERT OR IGNORE INTO teacher_groups (teacher_id, group_id) VALUES (?, ?)",
                (teacher["id"], group["id"])
            )
            conn.commit()

    await message.answer(f"✅ Группа '{group_name}' успешно добавлена!")
    
    # Обновляем данные о выбранной группе и переходим к выбору предмета
    await state.update_data(group_id=group["id"], group_name=group_name)
    
    # Показываем предметы для этой группы (их пока нет, поэтому предложим создать)
    await message.answer("У вас пока нет предметов для этой группы. Создайте первый предмет.")
    await state.set_state(TeacherFlow.waiting_for_new_subject_name)


# ───────────────────────────────
# Выбор предмета
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_subject_choice)
async def select_subject(message: Message, state: FSMContext):
    """Выбор предмета и показ тем"""
    if message.text == "⬅ Назад":
        # Возвращаемся к выбору группы
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT name FROM groups")
            groups = [r["name"] for r in cur.fetchall()]

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                     [[KeyboardButton(text="➕ Добавить новую группу")]] +
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("Выберите группу:", reply_markup=kb)
        await state.set_state(TeacherFlow.waiting_for_group_choice)
        return

    if message.text == "➕ Добавить новый предмет":
        await message.answer("Введите название нового предмета:", reply_markup=remove_keyboard())
        await state.set_state(TeacherFlow.waiting_for_new_subject_name)
        return

    subject_name = message.text.strip()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id FROM subjects WHERE name = ?", (subject_name,))
        subject = cur.fetchone()

    if not subject:
        await message.answer("Такого предмета нет. Попробуйте снова.")
        return

    await state.update_data(subject_id=subject["id"], subject_name=subject_name)

    # Показываем темы для выбранного предмета и группы
    data = await state.get_data()
    group_id = data["group_id"]
    
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            "SELECT title FROM topic WHERE group_id = ? AND subject_id = ?", 
            (group_id, subject["id"])
        )
        topics = [r["title"] for r in cur.fetchall()]

    await message.answer(
        f"📚 Темы по предмету «{subject_name}» для группы «{data['group_name']}». Выберите или добавьте новую:",
        reply_markup=topic_menu_kb(topics)
    )
    await state.set_state(TeacherFlow.waiting_for_topic_choice)


# ───────────────────────────────
# Добавление нового предмета
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_new_subject_name, F.text == "⬅ Назад")
async def back_from_empty_subjects(message: Message, state: FSMContext):
    """Возврат к выбору группы когда у группы нет предметов"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="➕ Добавить новую группу")]] +
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


@router.message(TeacherFlow.waiting_for_new_subject_name, F.text == "➕ Добавить предмет")
async def ask_subject_name_from_button(message: Message, state: FSMContext):
    """Запрос названия предмета при нажатии кнопки"""
    await message.answer("Введите название нового предмета:", reply_markup=remove_keyboard())


@router.message(TeacherFlow.waiting_for_new_subject_name)
async def add_new_subject(message: Message, state: FSMContext):
    """Добавление нового предмета для группы"""
    subject_name = message.text.strip()
    
    # Проверяем, что это не служебная кнопка
    if subject_name in ["➕ Добавить предмет", "⬅ Назад"]:
        return
    
    data = await state.get_data()
    group_id = data.get("group_id")
    group_name = data.get("group_name", "группа")
    telegram_id = message.from_user.id

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        
        # Получаем ID преподавателя
        cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
        teacher = cur.fetchone()
        if not teacher:
            await message.answer("Ошибка: преподаватель не найден.")
            return
        
        # Проверяем, существует ли уже такой предмет
        cur.execute("SELECT id FROM subjects WHERE name = ?", (subject_name,))
        existing_subject = cur.fetchone()
        
        if existing_subject:
            # Предмет уже существует, создаем связь с группой
            subject_id = existing_subject["id"]
        else:
            # Создаем новый предмет
            cur.execute(
                "INSERT INTO subjects (name, description, date_created) VALUES (?, ?, ?)",
                (subject_name, f"Предмет: {subject_name}", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            )
            subject_id = cur.lastrowid
        
        # Создаем связь предмета с группой и преподавателем
        cur.execute("""
            INSERT OR IGNORE INTO group_subjects (group_id, subject_id, teacher_id, date_created)
            VALUES (?, ?, ?, ?)
        """, (group_id, subject_id, teacher["id"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        
        conn.commit()

    await message.answer(f"✅ Предмет '{subject_name}' добавлен для группы «{group_name}»!")
    
    # Переходим к выбору предмета (теперь он должен появиться в списке)
    await show_group_subjects(message, state, group_id, group_name)


# ───────────────────────────────
# Добавление новой темы
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_topic_choice, F.text == "➕ Добавить новую тему")
async def ask_topic_name(message: Message, state: FSMContext):
    await message.answer("Введите название новой темы:", reply_markup=remove_keyboard())
    await state.set_state(TeacherFlow.waiting_for_new_topic_name)


@router.message(TeacherFlow.waiting_for_topic_choice, F.text == "🗑 Удалить тему")
async def handle_delete_topic_from_menu(message: Message, state: FSMContext):
    """Удаление темы из меню тем"""
    data = await state.get_data()
    group_id = data.get("group_id")
    
    if not group_id:
        await message.answer("Ошибка: группа не выбрана.")
        return
    
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT title FROM topic WHERE group_id = ?", (group_id,))
        topics = [r["title"] for r in cur.fetchall()]
    
    if not topics:
        await message.answer("Нет тем для удаления.")
        return
    
    msg = "🗑 Выберите тему для удаления:\n\n"
    for i, topic in enumerate(topics, 1):
        msg += f"{i}. {topic}\n"
    
    await message.answer(msg)
    await state.set_state(TeacherFlow.waiting_for_topic_to_delete)


@router.message(TeacherFlow.waiting_for_topic_choice, F.text == "⬅ Назад к группам")
async def handle_back_to_groups_from_topics(message: Message, state: FSMContext):
    """Возврат к выбору группы из меню тем"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


# ───────────────────────────────
# Ввод названия темы → количество вопросов
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_new_topic_name, F.text == "⬅ Назад к группам")
async def cancel_topic_creation(message: Message, state: FSMContext):
    """Отмена создания темы и возврат к выбору группы"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


@router.message(TeacherFlow.waiting_for_new_topic_name, F.text == "🎓 Указать группу")
async def cancel_topic_creation_to_main_menu(message: Message, state: FSMContext):
    """Отмена создания темы и возврат в меню преподавателя"""
    await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
    await state.clear()


@router.message(TeacherFlow.waiting_for_new_topic_name)
async def ask_question_count(message: Message, state: FSMContext):
    topic_name = message.text.strip()
    
    # Проверяем, что это не служебная кнопка
    if topic_name in ["🗑 Удалить тему", "➕ Добавить новую тему"]:
        await message.answer("Пожалуйста, введите название темы текстом, а не нажимайте кнопки.")
        return
    
    await state.update_data(topic_name=topic_name)
    await message.answer("Введите количество вопросов:")
    await state.set_state(TeacherFlow.waiting_for_question_count)


# ───────────────────────────────
# Генерация промпта
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_question_count, F.text == "⬅ Назад к группам")
async def cancel_question_count(message: Message, state: FSMContext):
    """Отмена ввода количества вопросов и возврат к выбору группы"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


@router.message(TeacherFlow.waiting_for_question_count, F.text == "🎓 Указать группу")
async def cancel_question_count_to_main_menu(message: Message, state: FSMContext):
    """Отмена ввода количества вопросов и возврат в меню преподавателя"""
    await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
    await state.clear()


@router.message(TeacherFlow.waiting_for_question_count)
async def send_prompt(message: Message, state: FSMContext):
    try:
        count = int(message.text)
    except ValueError:
        await message.answer("Введите число.")
        return

    data = await state.get_data()
    topic_name = data["topic_name"]
    await state.update_data(question_count=count)

    prompt = (
        f"Сгенерируй {count} тестовых вопросов по теме «{topic_name}».\n"
        "[{{\"question\": \"...\", \"options\": [\"...\", \"...\", \"...\", \"...\"], \"correct_answer\": \"...\"}}]"
    )
    await message.answer(
        "📋 Вставьте этот запрос в ChatGPT / Gemini и верните JSON-ответ:\n\n"
        f"<code>{prompt}</code>", parse_mode="HTML"
    )
    await state.set_state(TeacherFlow.waiting_for_ai_response)


# ───────────────────────────────
# Приём JSON и сохранение
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_ai_response, F.text == "⬅ Назад к группам")
async def cancel_ai_response(message: Message, state: FSMContext):
    """Отмена ввода JSON и возврат к выбору группы"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


@router.message(TeacherFlow.waiting_for_ai_response, F.text == "🎓 Указать группу")
async def cancel_ai_response_to_main_menu(message: Message, state: FSMContext):
    """Отмена ввода JSON и возврат в меню преподавателя"""
    await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
    await state.clear()


@router.message(TeacherFlow.waiting_for_ai_response)
async def save_ai_questions(message: Message, state: FSMContext):
    data = await state.get_data()
    topic_name = data["topic_name"]
    group_id = data["group_id"]
    subject_id = data["subject_id"]
    telegram_id = message.from_user.id

    try:
        parsed = json.loads(message.text)
        if not isinstance(parsed, list):
            raise ValueError("Ответ не является списком.")
    except Exception as e:
        await message.answer(f"⚠ Ошибка JSON: {e}")
        return

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
        user = cur.fetchone()
        if not user:
            await message.answer("Ошибка: вы не зарегистрированы.")
            await state.clear()
            return

        cur.execute(
            "INSERT INTO topic (teacher_id, title, date_created, group_id, subject_id) VALUES (?, ?, ?, ?, ?)",
            (user["id"], topic_name, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), group_id, subject_id),
        )
        topic_id = cur.lastrowid
        for q in parsed:
            cur.execute(
                "INSERT INTO questions (topic_id, question_text, options, correct_answer) VALUES (?, ?, ?, ?)",
                (topic_id, q["question"], json.dumps(q["options"], ensure_ascii=False), q["correct_answer"])
            )
        conn.commit()

    await message.answer(f"✅ Тема «{topic_name}» добавлена и сохранена!")
    await choose_group(message, state)  # Возврат к выбору группы


# ───────────────────────────────
# Просмотр темы и редактирование
# ───────────────────────────────
@router.message(TeacherFlow.waiting_for_topic_choice)
async def open_topic_from_list(message: Message, state: FSMContext):
    topic_name = message.text.strip()
    # Игнорируем служебные кнопки
    if topic_name in ["✏️ Редактировать вопросы", "🗑 Удалить вопрос", "⬅ Назад к темам", "➕ Добавить новую тему", "⬅ Назад к группам"]:
        return

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("""
            SELECT id, teacher_id, title
            FROM topic
            WHERE LOWER(TRIM(title)) = LOWER(TRIM(?))
        """, (topic_name,))
        topic = cur.fetchone()

    if not topic:
        await message.answer("Тема не найдена. Выберите из списка.")
        return

    await state.update_data(current_topic=topic["title"], topic_id=topic["id"], teacher_id=topic["teacher_id"])

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, question_text, options, correct_answer FROM questions WHERE topic_id = ?", (topic["id"],))
        questions = cur.fetchall()

    if not questions:
        await message.answer(f"В теме «{topic_name}» пока нет вопросов.", reply_markup=question_actions_kb())
        await state.set_state(TeacherFlow.viewing_topic)
        return

    msg = f"❓ Вопросы по теме «{topic['title']}»:\n\n"
    for q in questions:
        opts = ", ".join(json.loads(q["options"]))
        msg += f"ID {q['id']}. {q['question_text']}\nВарианты: {opts}\n✅ Ответ: {q['correct_answer']}\n\n"

    await message.answer(msg, reply_markup=question_actions_kb())
    await state.set_state(TeacherFlow.viewing_topic)

# ───────────────────────────────
# Обработка кнопок внутри темы
# ───────────────────────────────
@router.message(F.text == "✏️ Редактировать вопросы")
async def handle_edit_questions(message: Message, state: FSMContext):
    data = await state.get_data()
    topic_id = data.get("topic_id")
    topic_name = data.get("current_topic")

    if not topic_id:
        # Попробуем найти тему по последнему сообщению пользователя
        # Это временное решение для отладки
        await message.answer("Ошибка: тема не выбрана. Попробуйте выбрать тему заново.")
        return

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, question_text, correct_answer FROM questions WHERE topic_id = ?", (topic_id,))
        qs = cur.fetchall()
    if not qs:
        await message.answer("Нет вопросов для редактирования.")
        return
    msg = f"📝 Вопросы по теме «{topic_name}»:\n\n"
    for q in qs:
        msg += f"• ID {q['id']}: {q['question_text']} (✅ {q['correct_answer']})\n"
    msg += "\nВведите ID вопроса для редактирования:"
    await message.answer(msg)
    await state.set_state(TeacherFlow.waiting_for_question_id_edit)




@router.message(F.text == "🗑 Удалить вопрос")
async def handle_delete_question(message: Message, state: FSMContext):
    data = await state.get_data()
    topic_id = data.get("topic_id")
    topic_name = data.get("current_topic")

    if not topic_id:
        await message.answer("Ошибка: тема не выбрана. Выберите тему из списка.")
        return

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, question_text FROM questions WHERE topic_id = ?", (topic_id,))
        qs = cur.fetchall()
    if not qs:
        await message.answer("Нет вопросов для удаления.")
        return
    msg = f"🗑 Вопросы по теме «{topic_name}»:\n\n"
    for q in qs:
        msg += f"• ID {q['id']}: {q['question_text']}\n"
    msg += "\nВведите ID вопроса для удаления:"
    await message.answer(msg)
    await state.set_state(TeacherFlow.waiting_for_question_id_delete)


@router.message(F.text == "⬅ Назад к темам")
async def handle_back_to_topics(message: Message, state: FSMContext):
    data = await state.get_data()
    group_id = data.get("group_id")
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT title FROM topic WHERE group_id = ?", (group_id,))
        topics = [r["title"] for r in cur.fetchall()]
    await message.answer("📚 Выберите тему:", reply_markup=topic_menu_kb(topics))
    await state.set_state(TeacherFlow.waiting_for_topic_choice)


@router.message(TeacherFlow.waiting_for_topic_choice, F.text == "⬅ Назад к группам")
async def handle_back_to_groups_from_topics(message: Message, state: FSMContext):
    """Возврат к выбору группы из меню тем"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)




@router.message(TeacherFlow.waiting_for_question_id_edit)
async def question_pick(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введите ID.")
        return
    qid = int(message.text)
    await state.update_data(edit_qid=qid)
    await message.answer("Введите новый текст вопроса:")
    await state.set_state(TeacherFlow.waiting_for_new_question_text)


@router.message(TeacherFlow.waiting_for_new_question_text)
async def new_text(message: Message, state: FSMContext):
    await state.update_data(new_question_text=message.text.strip())
    await message.answer("Введите новый правильный ответ:")
    await state.set_state(TeacherFlow.waiting_for_new_correct_answer)


@router.message(TeacherFlow.waiting_for_new_correct_answer)
async def new_correct_answer(message: Message, state: FSMContext):
    await state.update_data(new_correct_answer=message.text.strip())
    await message.answer("Введите новые варианты ответов через запятую (например: Вариант 1, Вариант 2, Вариант 3, Вариант 4):")
    await state.set_state(TeacherFlow.waiting_for_new_options)


@router.message(TeacherFlow.waiting_for_new_options)
async def save_question(message: Message, state: FSMContext):
    data = await state.get_data()
    qid = data["edit_qid"]
    new_text = data["new_question_text"]
    new_answer = data["new_correct_answer"]
    new_options_text = message.text.strip()
    
    # Разделяем варианты по запятой
    new_options = [option.strip() for option in new_options_text.split(',')]
    
    if len(new_options) < 2:
        await message.answer("Должно быть минимум 2 варианта ответа. Попробуйте снова:")
        return
    
    # Проверяем, что правильный ответ есть среди вариантов
    if new_answer not in new_options:
        await message.answer(f"Правильный ответ '{new_answer}' должен быть одним из вариантов: {', '.join(new_options)}. Попробуйте снова:")
        return

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("UPDATE questions SET question_text = ?, correct_answer = ?, options = ? WHERE id = ?", 
                   (new_text, new_answer, json.dumps(new_options, ensure_ascii=False), qid))
        conn.commit()

    await message.answer(f"✅ Вопрос {qid} обновлён.")
    await choose_group(message, state)


@router.message(TeacherFlow.waiting_for_topic_to_delete, F.text == "⬅ Назад к группам")
async def cancel_topic_deletion(message: Message, state: FSMContext):
    """Отмена удаления темы и возврат к выбору группы"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT name FROM groups")
        groups = [r["name"] for r in cur.fetchall()]

    if not groups:
        await message.answer("Пока нет групп. Добавьте первую через /start.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=g)] for g in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выберите группу:", reply_markup=kb)
    await state.set_state(TeacherFlow.waiting_for_group_choice)


@router.message(TeacherFlow.waiting_for_topic_to_delete)
async def delete_selected_topic(message: Message, state: FSMContext):
    """Удаление выбранной темы"""
    try:
        topic_index = int(message.text) - 1
    except ValueError:
        await message.answer("Введите номер темы.")
        return
    
    data = await state.get_data()
    group_id = data.get("group_id")
    
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, title FROM topic WHERE group_id = ?", (group_id,))
        topics = cur.fetchall()
    
    if topic_index < 0 or topic_index >= len(topics):
        await message.answer("Неверный номер темы.")
        return
    
    topic = topics[topic_index]
    
    # Удаляем тему и все связанные вопросы
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM questions WHERE topic_id = ?", (topic["id"],))
        cur.execute("DELETE FROM topic WHERE id = ?", (topic["id"],))
        conn.commit()
    
    await message.answer(f"✅ Тема «{topic['title']}» удалена.")
    await choose_group(message, state)


# ───────────────────────────────
# Команды для экспорта метрик
# ───────────────────────────────

@router.message(Command("exp_topic"))
async def exp_topic(message: Message, command: CommandObject):
    """Краткий итог по теме"""
    if not command.args:
        await message.answer("Использование: /exp_topic <topic_id>")
        return
    
    try:
        topic_id = int(command.args.strip())
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        
        # Общее количество попыток (включая незавершенные)
        cur.execute("SELECT COUNT(*) FROM results WHERE topic_id=?", (topic_id,))
        total_attempts, = cur.fetchone()
        
        # Статистика только по завершенным попыткам
        cur.execute("""SELECT COUNT(*), ROUND(AVG(score),1), MIN(score), MAX(score)
                       FROM results WHERE topic_id=? AND end_ts IS NOT NULL""", (topic_id,))
        completed_attempts, avg_score, min_score, max_score = cur.fetchone()
        
        # Среднее время только по завершенным попыткам
        cur.execute("""SELECT ROUND(AVG((end_ts-start_ts)/60.0),1)
                       FROM results WHERE topic_id=? AND start_ts IS NOT NULL AND end_ts IS NOT NULL""", (topic_id,))
        avg_minutes, = cur.fetchone()
        
        con.close()
        
        # Формируем ответ с информацией о завершенных и незавершенных попытках
        response = f"Тема {topic_id}\n"
        response += f"Всего попыток: {total_attempts}\n"
        response += f"Завершено: {completed_attempts}\n"
        
        if completed_attempts > 0:
            response += f"Средний балл: {avg_score}\n"
            response += f"Мин/Макс: {min_score}/{max_score}\n"
            response += f"Среднее время, мин: {avg_minutes}"
        else:
            response += "Средний балл: None\n"
            response += "Мин/Макс: None/None\n"
            response += "Среднее время, мин: None"
        
        await message.answer(response)
    except Exception as e:
        await message.answer(f"Ошибка: {e}")


@router.message(Command("exp_completion"))
async def exp_completion(message: Message, command: CommandObject):
    """Completion по группе и теме"""
    if not command.args:
        await message.answer("Использование: /exp_completion <topic_id> <group_id>")
        return
    
    try:
        args = command.args.split()
        if len(args) != 2:
            await message.answer("Использование: /exp_completion <topic_id> <group_id>")
            return
            
        topic_id = int(args[0])
        group_id = int(args[1])
        
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM users WHERE role='student' AND group_id=?", (group_id,))
        total, = cur.fetchone()
        cur.execute("""
          SELECT COUNT(DISTINCT r.student_id) FROM results r
          JOIN users u ON u.id = r.student_id
          WHERE r.topic_id=? AND r.end_ts IS NOT NULL AND u.group_id=? AND u.role='student'
        """, (topic_id, group_id))
        finished, = cur.fetchone()
        con.close()
        pct = round(100.0*finished/max(1,total),1)
        await message.answer(f"Completion по группе {group_id}, теме {topic_id}: {finished}/{total} = {pct}%")
    except Exception as e:
        await message.answer(f"Ошибка: {e}")


@router.message(Command("exp_latency"))
async def exp_latency(message: Message, command: CommandObject):
    """Средняя и p95 латентность"""
    if not command.args:
        await message.answer("Использование: /exp_latency <topic_id>")
        return
    
    try:
        topic_id = int(command.args.strip())
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        cur.execute("""SELECT latency_ms FROM tech_logs
                       WHERE (topic_id=? OR ? IS NULL) AND action IN ('send_question','check_answer','send_message')""",
                    (topic_id, topic_id))
        rows = [r[0] for r in cur.fetchall()]
        con.close()
        if not rows:
            await message.answer("Нет данных по латентности.")
            return
        rows_sorted = sorted(rows)
        avg = sum(rows_sorted)/len(rows_sorted)
        p95 = rows_sorted[ min(len(rows_sorted)-1, int(0.95*(len(rows_sorted)-1))) ]
        await message.answer(f"Latency avg={int(avg)} ms, p95={p95} ms, n={len(rows_sorted)}")
    except Exception as e:
        await message.answer(f"Ошибка: {e}")


@router.message(Command("exp_csv"))
async def exp_csv(message: Message, command: CommandObject):
    """CSV экспорт результатов по теме"""
    if not command.args:
        await message.answer("Использование: /exp_csv <topic_id>")
        return
    
    try:
        topic_id = int(command.args.strip())
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        cur.execute("""SELECT student_id, topic_id, correct_answers, total_questions, score, start_ts, end_ts
                       FROM results WHERE topic_id=?""", (topic_id,))
        rows = cur.fetchall()
        con.close()
        
        fd, path = tempfile.mkstemp(prefix=f"results_{topic_id}_", suffix=".csv")
        os.close(fd)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["student_id","topic_id","correct","total","score","start_ts","end_ts"])
            w.writerows(rows)
        
        from aiogram.types import FSInputFile
        await message.answer_document(FSInputFile(path))
        
        # Удаляем временный файл
        os.unlink(path)
    except Exception as e:
        await message.answer(f"Ошибка: {e}")
