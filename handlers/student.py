from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.filters import StateFilter
import sqlite3
import json
import random
import time
from datetime import datetime
from config import DB_PATH
from handlers.teacher import TeacherFlow
from utils.helpers import log_latency, mark_start_attempt, mark_finish_attempt

router = Router()

# ───────────────────────────────
# FSM состояния студента
class StudentStates(StatesGroup):
    waiting_for_group = State()
    waiting_for_teacher = State()
    waiting_for_subject = State()  # Новое состояние для выбора предмета
    waiting_for_topic = State()
    taking_test = State()
    # Состояния для просмотра результатов
    results_choose_subject = State()
    results_choose_topic = State()


# ───────────────────────────────
# Подключение к базе
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ───────────────────────────────
# Шаг 1: Выбор группы
@router.message(F.text == "🎓 Указать группу", ~StateFilter(TeacherFlow))
async def choose_group(message: Message, state: FSMContext):
    # Проверяем роль пользователя
    telegram_id = message.from_user.id
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT role FROM users WHERE telegram_id = ?", (telegram_id,))
        user = cursor.fetchone()
    
    # Если пользователь - преподаватель, показываем группы для преподавателя
    if user and user['role'] == 'teacher':
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM groups")
            groups = cursor.fetchall()

        if not groups:
            await message.answer("Пока нет групп. Добавьте первую через /start.")
            return

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["name"])] for row in groups] + 
                     [[KeyboardButton(text="➕ Добавить новую группу")]] +
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("Выберите группу:", reply_markup=kb)
        # Импортируем состояние из teacher
        from handlers.teacher import TeacherFlow
        await state.set_state(TeacherFlow.waiting_for_group_choice)
        return
    
    # Если пользователь - студент или не зарегистрирован, показываем группы для студентов
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM groups")
        groups = cursor.fetchall()

    if not groups:
        await message.answer("Пока нет доступных групп. Обратись к преподавателю.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=row["name"])] for row in groups],
        resize_keyboard=True
    )
    await message.answer("Выбери свою группу:", reply_markup=kb)
    await state.set_state(StudentStates.waiting_for_group)


# ───────────────────────────────
# Сохраняем группу студента
@router.message(StudentStates.waiting_for_group)
async def save_group(message: Message, state: FSMContext):
    group_name = message.text.strip()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()
        if not group:
            await message.answer("Такой группы нет. Попробуй выбрать другую.")
            return

        cursor.execute(
            "UPDATE users SET group_id = ? WHERE telegram_id = ?",
            (group["id"], message.from_user.id)
        )
        conn.commit()

    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📖 Выбрать преподавателя")],
            [KeyboardButton(text="🏠 Главное меню")]
        ],
        resize_keyboard=True
    )
    await message.answer(f"Группа '{group_name}' сохранена ✅", reply_markup=kb)
    await state.clear()


# ───────────────────────────────
# Шаг 2: Выбор преподавателя
@router.message(F.text == "📖 Выбрать преподавателя")
async def choose_teacher(message: Message, state: FSMContext):
    with get_db() as conn:
        cursor = conn.cursor()
        # Получаем группу студента
        cursor.execute("""
            SELECT g.name as group_name
            FROM users s
            JOIN groups g ON g.id = s.group_id
            WHERE s.telegram_id = ?
        """, (message.from_user.id,))
        student_group = cursor.fetchone()
        
        if not student_group:
            await message.answer("Сначала укажи свою группу.")
            return
            
        # Сохраняем группу в состоянии
        await state.update_data(group_name=student_group["group_name"])
        
        # Получаем преподавателей
        cursor.execute("""
            SELECT DISTINCT u.full_name
            FROM users u
            JOIN topic t ON u.id = t.teacher_id
            JOIN users s ON s.telegram_id = ?
            JOIN groups g ON g.id = s.group_id
            WHERE t.group_id = s.group_id
        """, (message.from_user.id,))
        teachers = cursor.fetchall()

    if not teachers:
        await message.answer("Нет преподавателей с темами для твоей группы.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=row["full_name"])] for row in teachers] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer("Выбери преподавателя:", reply_markup=kb)
    await state.set_state(StudentStates.waiting_for_teacher)


# ───────────────────────────────
# Обработчик главного меню
@router.message(F.text == "🏠 Главное меню")
async def main_menu(message: Message, state: FSMContext):
    # Очищаем состояние и показываем главное меню
    await state.clear()
    
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎓 Указать группу")],
            [KeyboardButton(text="📊 Мои результаты")]
        ],
        resize_keyboard=True
    )
    await message.answer("Главное меню:", reply_markup=kb)


# ───────────────────────────────
# Шаг 3: Выбор темы у преподавателя
@router.message(StudentStates.waiting_for_teacher)
async def choose_subject(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        # Возвращаемся к меню с выбранной группой
        data = await state.get_data()
        group_name = data.get("group_name")
        
        if group_name:
            # Показываем меню с выбранной группой
            kb = ReplyKeyboardMarkup(
                keyboard=[
                    [KeyboardButton(text="📖 Выбрать преподавателя")],
                    [KeyboardButton(text="📊 Мои результаты")]
                ],
                resize_keyboard=True
            )
            await message.answer(f"Группа '{group_name}' сохранена ✅", reply_markup=kb)
            await state.clear()
        else:
            # Если группа не сохранена, возвращаемся к выбору группы
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM groups")
                groups = cursor.fetchall()

            if not groups:
                await message.answer("Пока нет доступных групп. Обратись к преподавателю.")
                return

            kb = ReplyKeyboardMarkup(
                keyboard=[[KeyboardButton(text=row["name"])] for row in groups],
                resize_keyboard=True
            )
            await message.answer("Выбери свою группу:", reply_markup=kb)
            await state.set_state(StudentStates.waiting_for_group)
        return
    
    teacher_name = message.text.strip()
    
    # Сохраняем имя преподавателя
    await state.update_data(teacher_name=teacher_name)
    
    # Получаем предметы, которые ведет этот преподаватель
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT s.id, s.name
            FROM subjects s
            JOIN topic t ON s.id = t.subject_id
            JOIN users u ON t.teacher_id = u.id
            WHERE u.full_name = ?
        """, (teacher_name,))
        subjects = cursor.fetchall()

    if not subjects:
        await message.answer("У этого преподавателя пока нет предметов с темами.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=row["name"])] for row in subjects] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer(f"Выбери предмет у преподавателя {teacher_name}:", reply_markup=kb)
    await state.set_state(StudentStates.waiting_for_subject)


# ───────────────────────────────
# Шаг 3.5: Выбор предмета
@router.message(StudentStates.waiting_for_subject)
async def choose_topic(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        # Возвращаемся к выбору преподавателя
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT u.full_name
                FROM users u
                JOIN topic t ON u.id = t.teacher_id
                JOIN users s ON s.telegram_id = ?
                JOIN groups g ON g.id = s.group_id
                WHERE t.group_id = s.group_id
            """, (message.from_user.id,))
            teachers = cursor.fetchall()

        if not teachers:
            await message.answer("Нет преподавателей с темами для твоей группы.")
            return

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["full_name"])] for row in teachers] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("Выбери преподавателя:", reply_markup=kb)
        await state.set_state(StudentStates.waiting_for_teacher)
        return
    
    subject_name = message.text.strip()
    
    # Сохраняем название предмета
    await state.update_data(subject_name=subject_name)
    
    # Получаем темы по выбранному предмету у выбранного преподавателя
    data = await state.get_data()
    teacher_name = data["teacher_name"]
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT t.id, t.title
            FROM topic t
            JOIN users u ON t.teacher_id = u.id
            JOIN subjects s ON t.subject_id = s.id
            WHERE u.full_name = ? AND s.name = ?
        """, (teacher_name, subject_name))
        topics = cursor.fetchall()

    if not topics:
        await message.answer(f"У преподавателя {teacher_name} пока нет тем по предмету {subject_name}.")
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=row["title"])] for row in topics] + 
                 [[KeyboardButton(text="⬅ Назад")]],
        resize_keyboard=True
    )
    await message.answer(f"Выбери тему по предмету {subject_name} у преподавателя {teacher_name}:", reply_markup=kb)
    await state.set_state(StudentStates.waiting_for_topic)


# ───────────────────────────────
# Шаг 4: Начало теста
@router.message(StudentStates.waiting_for_topic)
async def start_test(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        # Возвращаемся к выбору предмета
        data = await state.get_data()
        teacher_name = data.get("teacher_name", "преподаватель")
        
        # Получаем предметы, которые ведет этот преподаватель
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT s.id, s.name
                FROM subjects s
                JOIN topic t ON s.id = t.subject_id
                JOIN users u ON t.teacher_id = u.id
                WHERE u.full_name = ?
            """, (teacher_name,))
            subjects = cursor.fetchall()

        if not subjects:
            await message.answer("У этого преподавателя пока нет предметов с темами.")
            return

        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["name"])] for row in subjects] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer(f"Выбери предмет у преподавателя {teacher_name}:", reply_markup=kb)
        await state.set_state(StudentStates.waiting_for_subject)
        return
    
    topic_title = message.text.strip()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM topic WHERE title = ?", (topic_title,))
        topic = cursor.fetchone()
        if not topic:
            await message.answer("Такой темы нет.")
            return

        cursor.execute("""
            SELECT id, question_text, options, correct_answer
            FROM questions WHERE topic_id = ?
        """, (topic["id"],))
        questions = cursor.fetchall()

    if not questions:
        await message.answer("Пока нет вопросов для этой темы.")
        return

    # Сохраняем данные теста в FSMContext с рандомизацией порядка вопросов
    questions_list = [
        {
            "id": q["id"],
            "question_text": q["question_text"],
            "options": json.loads(q["options"]),
            "correct_answer": q["correct_answer"]
        }
        for q in questions
    ]
    
    # Рандомизируем порядок вопросов
    random.shuffle(questions_list)
    
    await state.update_data(
        topic_id=topic["id"],
        questions=questions_list,
        current=0,
        correct=0,
        answer_processed=False  # Флаг для предотвращения множественной обработки ответов
    )
    
    # Отмечаем начало попытки и логируем
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (message.from_user.id,))
        student = cursor.fetchone()
        if student:
            mark_start_attempt(student["id"], topic["id"])
            log_latency("start_quiz", time.time(), user_id=message.from_user.id, topic_id=topic["id"])
    
    await state.set_state(StudentStates.taking_test)
    await send_next_question(message, state)


# ───────────────────────────────
# Отправка следующего вопроса
async def send_next_question(message: Message, state: FSMContext):
    data = await state.get_data()
    questions = data["questions"]
    current = data["current"]

    if current >= len(questions):
        await finish_test(message, state)
        return

    q = questions[current]
    
    # Рандомизируем порядок ответов
    shuffled_options = q["options"].copy()
    random.shuffle(shuffled_options)
    
    # Сохраняем рандомизированные варианты в состоянии для проверки ответа
    # и сбрасываем флаг обработки ответа для нового вопроса
    await state.update_data(current_shuffled_options=shuffled_options, answer_processed=False)
    
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=o)] for o in shuffled_options],
        resize_keyboard=True
    )
    
    # Логируем отправку вопроса
    t0 = time.time()
    await message.answer(f"❓ {q['question_text']}", reply_markup=kb)
    log_latency("send_question", t0, user_id=message.from_user.id, topic_id=data.get("topic_id"))


# ───────────────────────────────
# Проверка ответа
@router.message(StudentStates.taking_test)
async def check_answer(message: Message, state: FSMContext):
    data = await state.get_data()
    questions = data["questions"]
    current = data["current"]
    correct = data["correct"]
    answer_processed = data.get("answer_processed", False)

    # Проверяем, что мы не вышли за пределы списка вопросов
    if current >= len(questions):
        # Если тест уже завершен, игнорируем дополнительные ответы
        return

    # Если ответ на текущий вопрос уже обработан, игнорируем повторные ответы
    if answer_processed:
        # Показываем сообщение о том, что ответ уже обработан
        await message.answer("⏳ Ваш ответ уже обработан, ожидайте следующий вопрос...")
        return

    q = questions[current]
    user_answer = message.text.strip()
    
    # Проверяем, что ответ соответствует одному из вариантов
    if user_answer not in q["options"]:
        await message.answer("⚠️ Пожалуйста, выберите один из предложенных вариантов ответа.")
        return
    
    # Отмечаем, что ответ обработан
    await state.update_data(answer_processed=True)
    
    # Убираем кнопки сразу после ответа для предотвращения спама
    from utils.keyboards import remove_keyboard
    await message.answer("⏳ Обрабатываю ответ...", reply_markup=remove_keyboard())
    
    # Логируем проверку ответа
    t0 = time.time()
    
    # Проверяем ответ (правильный ответ остается тем же, независимо от порядка вариантов)
    if user_answer == q["correct_answer"]:
        correct += 1
        await message.answer("✅ Правильно!")
    else:
        await message.answer(f"❌ Неправильно. Правильный ответ: {q['correct_answer']}")
    
    log_latency("check_answer", t0, user_id=message.from_user.id, topic_id=data.get("topic_id"))

    current += 1
    await state.update_data(current=current, correct=correct)
    
    # Добавляем небольшую задержку перед следующим вопросом
    import asyncio
    await asyncio.sleep(1.5)  # 1.5 секунды задержки
    
    await send_next_question(message, state)


# ───────────────────────────────
# Завершение теста
async def finish_test(message: Message, state: FSMContext):
    data = await state.get_data()
    total = len(data["questions"])
    correct = data["correct"]
    percent = round(correct / total * 100, 1)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (message.from_user.id,))
        student = cursor.fetchone()
        
        # Отмечаем завершение попытки
        if student:
            mark_finish_attempt(student["id"], data["topic_id"], correct, total, percent)
        
        # Используем INSERT OR REPLACE для избежания конфликтов UNIQUE constraint
        cursor.execute("""
            INSERT OR REPLACE INTO results (student_id, topic_id, correct_answers, total_questions, score, date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (student["id"], data["topic_id"], correct, total, percent, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()

    # Логируем завершение теста
    log_latency("finish_quiz", time.time(), user_id=message.from_user.id, topic_id=data["topic_id"])

    # Показываем результат и меню студента
    from handlers.start import get_personalized_menu_kb
    kb = get_personalized_menu_kb('student')
    
    t0 = time.time()
    await message.answer(
        f"🏁 Тест завершён!\n\n"
        f"✅ Правильных ответов: {correct} из {total}\n"
        f"📊 Ваш результат: {percent}%\n\n"
        f"Результат сохранён в базе данных.",
        reply_markup=kb
    )
    log_latency("send_message", t0, user_id=message.from_user.id, topic_id=data["topic_id"])
    await state.clear()


# ───────────────────────────────
# Показ результатов студента
@router.message(F.text == "📊 Мои результаты")
async def results_choose_subject(message: Message, state: FSMContext):
    """Выбор предмета для просмотра результатов"""
    telegram_id = message.from_user.id
    
    with get_db() as conn:
        cursor = conn.cursor()
        # Получаем предметы, по которым у студента есть результаты
        cursor.execute("""
            SELECT DISTINCT s.id, s.name
            FROM subjects s
            JOIN topic t ON s.id = t.subject_id
            JOIN results r ON t.id = r.topic_id
            JOIN users u ON r.student_id = u.id
            WHERE u.telegram_id = ?
            ORDER BY s.name
        """, (telegram_id,))
        
        subjects = cursor.fetchall()
        
        if not subjects:
            await message.answer("У тебя пока нет результатов тестов.")
            return
        
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["name"])] for row in subjects] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer("Выбери предмет для просмотра результатов:", reply_markup=kb)
        await state.set_state(StudentStates.results_choose_subject)


# ───────────────────────────────
# Выбор темы для просмотра результатов
@router.message(StudentStates.results_choose_subject)
async def results_choose_topic(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        # Возвращаемся к меню с выбранной группой
        telegram_id = message.from_user.id
        
        with get_db() as conn:
            cursor = conn.cursor()
            # Получаем группу студента
            cursor.execute("""
                SELECT g.name as group_name
                FROM users s
                JOIN groups g ON g.id = s.group_id
                WHERE s.telegram_id = ?
            """, (telegram_id,))
            student_group = cursor.fetchone()
            
            if student_group:
                # Показываем меню с выбранной группой
                kb = ReplyKeyboardMarkup(
                    keyboard=[
                        [KeyboardButton(text="📖 Выбрать преподавателя")],
                        [KeyboardButton(text="📊 Мои результаты")]
                    ],
                    resize_keyboard=True
                )
                await message.answer(f"Группа '{student_group['group_name']}' сохранена ✅", reply_markup=kb)
            else:
                # Если группа не найдена, показываем главное меню
                kb = ReplyKeyboardMarkup(
                    keyboard=[
                        [KeyboardButton(text="🎓 Указать группу")],
                        [KeyboardButton(text="📊 Мои результаты")]
                    ],
                    resize_keyboard=True
                )
                await message.answer("Главное меню:", reply_markup=kb)
        
        await state.clear()
        return
    
    subject_name = message.text.strip()
    telegram_id = message.from_user.id
    
    # Сохраняем выбранный предмет
    await state.update_data(subject_name=subject_name)
    
    with get_db() as conn:
        cursor = conn.cursor()
        # Получаем темы по выбранному предмету, по которым у студента есть результаты
        cursor.execute("""
            SELECT DISTINCT t.id, t.title
            FROM topic t
            JOIN subjects s ON t.subject_id = s.id
            JOIN results r ON t.id = r.topic_id
            JOIN users u ON r.student_id = u.id
            WHERE u.telegram_id = ? AND s.name = ?
            ORDER BY t.title
        """, (telegram_id, subject_name))
        
        topics = cursor.fetchall()
        
        if not topics:
            await message.answer(f"У тебя нет результатов по предмету '{subject_name}'.")
            return
        
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=row["title"])] for row in topics] + 
                     [[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        await message.answer(f"Выбери тему по предмету '{subject_name}' для просмотра результатов:", reply_markup=kb)
        await state.set_state(StudentStates.results_choose_topic)


# ───────────────────────────────
# Просмотр результатов по теме
@router.message(StudentStates.results_choose_topic)
async def show_topic_results(message: Message, state: FSMContext):
    if message.text == "⬅ Назад":
        # Возвращаемся к выбору предмета
        telegram_id = message.from_user.id
        
        with get_db() as conn:
            cursor = conn.cursor()
            # Получаем предметы, по которым у студента есть результаты
            cursor.execute("""
                SELECT DISTINCT s.id, s.name
                FROM subjects s
                JOIN topic t ON s.id = t.subject_id
                JOIN results r ON t.id = r.topic_id
                JOIN users u ON r.student_id = u.id
                WHERE u.telegram_id = ?
                ORDER BY s.name
            """, (telegram_id,))
            
            subjects = cursor.fetchall()
            
            if not subjects:
                await message.answer("У тебя пока нет результатов тестов.")
                return
            
            kb = ReplyKeyboardMarkup(
                keyboard=[[KeyboardButton(text=row["name"])] for row in subjects] + 
                         [[KeyboardButton(text="⬅ Назад")]],
                resize_keyboard=True
            )
            await message.answer("Выбери предмет для просмотра результатов:", reply_markup=kb)
            await state.set_state(StudentStates.results_choose_subject)
        return
    
    topic_title = message.text.strip()
    telegram_id = message.from_user.id
    
    with get_db() as conn:
        cursor = conn.cursor()
        # Получаем результаты по выбранной теме
        cursor.execute("""
            SELECT 
                r.correct_answers,
                r.total_questions,
                r.score,
                r.date,
                t.title,
                s.name as subject_name,
                u.full_name as teacher_name
            FROM results r
            JOIN topic t ON r.topic_id = t.id
            JOIN subjects s ON t.subject_id = s.id
            JOIN users u ON t.teacher_id = u.id
            JOIN users student ON r.student_id = student.id
            WHERE student.telegram_id = ? AND t.title = ?
            ORDER BY r.date DESC
        """, (telegram_id, topic_title))
        
        results = cursor.fetchall()
        
        if not results:
            await message.answer(f"У тебя нет результатов по теме '{topic_title}'.")
            return
        
        # Формируем сообщение с результатами
        result_text = f"📊 <b>Результаты по теме: {topic_title}</b>\n\n"
        
        for i, result in enumerate(results, 1):
            percentage = (result['correct_answers'] / result['total_questions']) * 100 if result['total_questions'] > 0 else 0
            result_text += f"<b>Попытка {i}:</b>\n"
            result_text += f"📚 Предмет: {result['subject_name']}\n"
            result_text += f"👨‍🏫 Преподаватель: {result['teacher_name']}\n"
            result_text += f"📈 Результат: {result['correct_answers']}/{result['total_questions']} ({percentage:.1f}%)\n"
            result_text += f"📅 Дата: {result['date']}\n\n"
        
        # Добавляем кнопку "Назад"
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="⬅ Назад")]],
            resize_keyboard=True
        )
        
        await message.answer(result_text, parse_mode="HTML", reply_markup=kb)
        await state.set_state(StudentStates.results_choose_topic)
