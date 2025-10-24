from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
import sqlite3
from config import DB_PATH
from utils.keyboards import teacher_working_menu_kb

router = Router()

# ───────────────────────────────
# FSM состояния для просмотра результатов
class ResultsStates(StatesGroup):
    waiting_for_group = State()
    waiting_for_topic = State()
    waiting_for_statistics_type = State()
    waiting_for_student = State()


# ───────────────────────────────
# Подключение к базе
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ───────────────────────────────
# Шаг 1: Выбор группы
@router.message(F.text == "📊 Результаты группы")
async def choose_group(message: Message, state: FSMContext):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name, id FROM groups")
        groups = cursor.fetchall()

    if not groups:
        await message.answer("Пока нет доступных групп.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=row["name"])] for row in groups] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выбери группу для просмотра результатов:", reply_markup=kb)
    await state.set_state(ResultsStates.waiting_for_group)


# ───────────────────────────────
# Шаг 2: Выбор студента в группе
@router.message(ResultsStates.waiting_for_group)
async def show_topics(message: Message, state: FSMContext):
    group_name = message.text.strip()
    
    if group_name == "⬅ Назад":
        await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
        await state.clear()
        return

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()

        if not group:
            await message.answer("Такой группы нет. Попробуй ещё раз.")
            return

        await state.update_data(group_id=group["id"], group_name=group_name)

        # Получаем темы для этой группы
        cursor.execute("SELECT title FROM topic WHERE group_id = ?", (group["id"],))
        topics = cursor.fetchall()

    if not topics:
        await message.answer("В этой группе пока нет тем.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t["title"])] for t in topics] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer(f"Выбери тему для просмотра результатов в группе '{group_name}':", reply_markup=kb)
    await state.set_state(ResultsStates.waiting_for_topic)


# ───────────────────────────────
# Шаг 3: Выбор типа статистики
@router.message(ResultsStates.waiting_for_topic)
async def show_statistics_options(message: Message, state: FSMContext):
    topic_name = message.text.strip()
    
    if topic_name == "⬅ Назад":
        # Возврат к выбору группы
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM groups")
            groups = cursor.fetchall()

        if not groups:
            await message.answer("Пока нет доступных групп.")
            return

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["name"])] for row in groups] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("Выбери группу для просмотра результатов:", reply_markup=kb)
        await state.set_state(ResultsStates.waiting_for_group)
        return

    # Сохраняем выбранную тему
    await state.update_data(topic_name=topic_name)
    
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Статистика всей группы")],
            [KeyboardButton(text="👤 Результаты конкретного студента")],
            [KeyboardButton(text="⬅ Назад")]
        ],
        resize_keyboard=True
    )
    await message.answer(f"Выбери тип статистики для темы '{topic_name}':", reply_markup=kb)
    await state.set_state(ResultsStates.waiting_for_statistics_type)


# ───────────────────────────────
# Шаг 4: Обработка выбора типа статистики
@router.message(ResultsStates.waiting_for_statistics_type)
async def handle_statistics_choice(message: Message, state: FSMContext):
    choice = message.text.strip()
    data = await state.get_data()
    group_id = data["group_id"]
    group_name = data["group_name"]
    topic_name = data["topic_name"]
    
    if choice == "⬅ Назад":
        # Возврат к выбору темы
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT title FROM topic WHERE group_id = ?", (group_id,))
            topics = cursor.fetchall()

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=t["title"])] for t in topics] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer(f"Выбери тему для просмотра результатов в группе '{group_name}':", reply_markup=kb)
        await state.set_state(ResultsStates.waiting_for_topic)
        return
    
    elif choice == "📊 Статистика всей группы":
        # Показываем статистику всей группы по теме
        await show_group_statistics(message, state, group_id, topic_name)
        
    elif choice == "👤 Результаты конкретного студента":
        # Показываем список студентов, которые прошли эту тему
        await show_students_for_topic(message, state, group_id, topic_name)
    
    else:
        await message.answer("Выбери один из предложенных вариантов.")


# ───────────────────────────────
# Показ статистики всей группы
async def show_group_statistics(message: Message, state: FSMContext, group_id: int, topic_name: str):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Получаем результаты всех студентов по теме
        cursor.execute("""
            SELECT u.full_name, r.correct_answers, r.total_questions, r.score, r.date
            FROM results r
            JOIN users u ON r.student_id = u.id
            JOIN topic t ON r.topic_id = t.id
            WHERE t.group_id = ? AND t.title = ?
            ORDER BY r.score DESC, r.date DESC
        """, (group_id, topic_name))
        results = cursor.fetchall()
    
    if not results:
        await message.answer(f"По теме '{topic_name}' пока нет результатов.")
        await state.clear()
        return
    
    # Подсчитываем статистику
    total_students = len(results)
    avg_score = sum(r['score'] for r in results) / total_students
    max_score = max(r['score'] for r in results)
    min_score = min(r['score'] for r in results)
    
    msg = f"📊 Статистика группы по теме '{topic_name}':\n\n"
    msg += f"👥 Всего студентов: {total_students}\n"
    msg += f"📈 Средний балл: {avg_score:.1f}%\n"
    msg += f"🏆 Максимальный балл: {max_score}%\n"
    msg += f"📉 Минимальный балл: {min_score}%\n\n"
    msg += "📋 Результаты студентов:\n"
    
    for i, r in enumerate(results, 1):
        msg += f"{i}. {r['full_name']}: {r['score']}% ({r['correct_answers']}/{r['total_questions']})\n"
    
    await message.answer(msg)
    await state.clear()


# ───────────────────────────────
# Показ студентов для выбора
async def show_students_for_topic(message: Message, state: FSMContext, group_id: int, topic_name: str):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Получаем только студентов, которые прошли эту тему
        cursor.execute("""
            SELECT DISTINCT u.full_name, u.id
            FROM results r
            JOIN users u ON r.student_id = u.id
            JOIN topic t ON r.topic_id = t.id
            WHERE t.group_id = ? AND t.title = ?
            ORDER BY u.full_name
        """, (group_id, topic_name))
        students = cursor.fetchall()

    if not students:
        await message.answer(f"По теме '{topic_name}' пока никто не проходил тестирование.")
        await state.clear()
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=s["full_name"])] for s in students] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer(f"Выбери студента для просмотра результатов по теме '{topic_name}':", reply_markup=kb)
    await state.set_state(ResultsStates.waiting_for_student)


# ───────────────────────────────
# Шаг 5: Показ результатов студента
@router.message(ResultsStates.waiting_for_student)
async def show_results(message: Message, state: FSMContext):
    student_name = message.text.strip()
    data = await state.get_data()
    topic_name = data["topic_name"]
    
    if student_name == "⬅ Назад":
        # Возврат к выбору типа статистики
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="📊 Статистика всей группы")],
                [KeyboardButton(text="👤 Результаты конкретного студента")],
                [KeyboardButton(text="⬅ Назад")]
            ],
            resize_keyboard=True
        )
        await message.answer(f"Выбери тип статистики для темы '{topic_name}':", reply_markup=kb)
        await state.set_state(ResultsStates.waiting_for_statistics_type)
        return

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE full_name = ?", (student_name,))
        student = cursor.fetchone()

        if not student:
            await message.answer("Такого студента нет.")
            return

        # Получаем результаты студента только по выбранной теме
        cursor.execute("""
            SELECT r.correct_answers, r.total_questions, r.score, r.date
            FROM results r
            JOIN topic t ON r.topic_id = t.id
            WHERE r.student_id = ? AND t.title = ?
            ORDER BY r.date DESC
        """, (student["id"], topic_name))
        results = cursor.fetchall()

    if not results:
        await message.answer(f"У студента {student_name} пока нет результатов по теме '{topic_name}'.")
        await state.clear()
        return

    msg = f"📋 Результаты студента {student_name} по теме '{topic_name}':\n\n"
    for i, r in enumerate(results, 1):
        msg += (
            f"Попытка {i}:\n"
            f"Правильные ответы: {r['correct_answers']} из {r['total_questions']}\n"
            f"Баллы: {r['score']}%\n"
            f"Дата: {r['date']}\n\n"
        )

    await message.answer(msg)
    await state.clear()
@router.message(F.text == "⬅ Назад")
async def go_back(message: Message, state: FSMContext):
    await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
    await state.clear()
