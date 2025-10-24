from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
import sqlite3
from config import DB_PATH

router = Router()

# ───────────────────────────────
# FSM состояния для работы с оценками

class GradesStates(StatesGroup):
    waiting_for_group_for_student = State()
    waiting_for_student_selection = State()
    waiting_for_group_for_stats = State()

# ───────────────────────────────
# Подключение к базе
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# ───────────────────────────────
# Выбор группы для просмотра оценок студента
@router.message(F.text == "👤 Оценки студента")
async def choose_group_for_student(message: Message, state: FSMContext):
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
    await message.answer("Выберите группу для просмотра оценок студента:", reply_markup=kb)
    await state.set_state(GradesStates.waiting_for_group_for_student)

# ───────────────────────────────
# Выбор студента в группе
@router.message(GradesStates.waiting_for_group_for_student)
async def show_students_for_grades(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
        await state.clear()
        return

    group_name = message.text.strip()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()

        if not group:
            await message.answer("Такой группы нет. Попробуйте ещё раз.")
            return

        await state.update_data(group_id=group["id"], group_name=group_name)

        cursor.execute("""
            SELECT id, full_name FROM users
            WHERE group_id = ? AND role = 'student'
        """, (group["id"],))
        students = cursor.fetchall()

    if not students:
        await message.answer("В этой группе пока нет студентов.")
        await state.clear()
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=s["full_name"])] for s in students] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer(f"Выберите студента для просмотра оценок в группе '{group_name}':", reply_markup=kb)
    await state.set_state(GradesStates.waiting_for_student_selection)

# ───────────────────────────────
# Показ оценок выбранного студента
@router.message(GradesStates.waiting_for_student_selection)
async def show_student_grades(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        await choose_group_for_student(message, state)
        return

    student_name = message.text.strip()
    data = await state.get_data()
    group_name = data.get("group_name", "")

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE full_name = ?", (student_name,))
        student = cursor.fetchone()

        if not student:
            await message.answer("Такого студента нет.")
            return

        # Получаем все результаты студента
        cursor.execute("""
            SELECT t.title, r.correct_answers, r.total_questions, r.score, r.date
            FROM results r
            JOIN topic t ON r.topic_id = t.id
            WHERE r.student_id = ?
            ORDER BY r.date DESC
        """, (student["id"],))
        results = cursor.fetchall()

    if not results:
        await message.answer(f"У студента {student_name} пока нет результатов.")
        await state.clear()
        return

    # Подсчитываем общую статистику
    total_tests = len(results)
    total_correct = sum(r['correct_answers'] for r in results)
    total_questions = sum(r['total_questions'] for r in results)
    avg_score = sum(r['score'] for r in results) / total_tests if total_tests > 0 else 0

    msg = f"📋 Оценки студента {student_name} (группа {group_name}):\n\n"
    msg += f"📊 Общая статистика:\n"
    msg += f"• Всего тестов: {total_tests}\n"
    msg += f"• Правильных ответов: {total_correct} из {total_questions}\n"
    msg += f"• Средний балл: {avg_score:.1f}%\n\n"
    msg += f"📝 Детальные результаты:\n\n"

    for r in results:
        msg += (
            f"📚 Тема: {r['title']}\n"
            f"✅ Правильных: {r['correct_answers']} из {r['total_questions']}\n"
            f"📊 Балл: {r['score']}%\n"
            f"📅 Дата: {r['date']}\n\n"
        )

    await message.answer(msg)
    await state.clear()

# ───────────────────────────────
# Выбор группы для статистики
@router.message(F.text == "📈 Статистика группы")
async def choose_group_for_stats(message: Message, state: FSMContext):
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
    await message.answer("Выберите группу для просмотра статистики:", reply_markup=kb)
    await state.set_state(GradesStates.waiting_for_group_for_stats)


# ───────────────────────────────
# Показ статистики группы
@router.message(GradesStates.waiting_for_group_for_stats)
async def show_group_stats(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        await message.answer("Возврат в меню преподавателя.", reply_markup=teacher_working_menu_kb())
        await state.clear()
        return

    group_name = message.text.strip()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()

        if not group:
            await message.answer("Такой группы нет. Попробуйте ещё раз.")
            return

        # Получаем всех студентов группы
        cursor.execute("""
            SELECT id, full_name FROM users
            WHERE group_id = ? AND role = 'student'
        """, (group["id"],))
        students = cursor.fetchall()

    if not students:
        await message.answer("В этой группе пока нет студентов.")
        await state.clear()
        return

    # Собираем статистику по каждому студенту
    student_stats = []
    for student in students:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT r.correct_answers, r.total_questions, r.score, r.date
                FROM results r
                WHERE r.student_id = ?
                ORDER BY r.date DESC
            """, (student["id"],))
            results = cursor.fetchall()

        if results:
            total_tests = len(results)
            total_correct = sum(r['correct_answers'] for r in results)
            total_questions = sum(r['total_questions'] for r in results)
            avg_score = sum(r['score'] for r in results) / total_tests
            last_test_date = results[0]['date'] if results else "Нет тестов"
            
            student_stats.append({
                'name': student['full_name'],
                'total_tests': total_tests,
                'total_correct': total_correct,
                'total_questions': total_questions,
                'avg_score': avg_score,
                'last_test_date': last_test_date
            })
        else:
            student_stats.append({
                'name': student['full_name'],
                'total_tests': 0,
                'total_correct': 0,
                'total_questions': 0,
                'avg_score': 0,
                'last_test_date': "Нет тестов"
            })

    # Сортируем по среднему баллу (убывание)
    student_stats.sort(key=lambda x: x['avg_score'], reverse=True)

    # Подсчитываем общую статистику группы
    total_students = len(student_stats)
    students_with_tests = len([s for s in student_stats if s['total_tests'] > 0])
    group_avg_score = sum(s['avg_score'] for s in student_stats if s['total_tests'] > 0) / students_with_tests if students_with_tests > 0 else 0
    total_tests_in_group = sum(s['total_tests'] for s in student_stats)

    msg = f"📈 Статистика группы {group_name}:\n\n"
    msg += f"📊 Общая информация:\n"
    msg += f"• Всего студентов: {total_students}\n"
    msg += f"• Студентов с тестами: {students_with_tests}\n"
    msg += f"• Всего тестов в группе: {total_tests_in_group}\n"
    msg += f"• Средний балл группы: {group_avg_score:.1f}%\n\n"
    msg += f"👥 Рейтинг студентов:\n\n"

    for i, student in enumerate(student_stats, 1):
        if student['total_tests'] > 0:
            msg += (
                f"{i}. {student['name']}\n"
                f"   📊 Средний балл: {student['avg_score']:.1f}%\n"
                f"   📝 Тестов пройдено: {student['total_tests']}\n"
                f"   ✅ Правильных ответов: {student['total_correct']} из {student['total_questions']}\n"
                f"   📅 Последний тест: {student['last_test_date']}\n\n"
            )
        else:
            msg += f"{i}. {student['name']} - тесты не проходил\n\n"

    await message.answer(msg)
    await state.clear()


# ───────────────────────────────
# Импорт функции главного меню
from utils.keyboards import teacher_working_menu_kb
