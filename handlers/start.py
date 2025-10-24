from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
import sqlite3
from datetime import datetime
from config import DB_PATH

router = Router()

# ───────────────────────────────
# FSM состояния
class Registration(StatesGroup):
    waiting_for_full_name = State()
    waiting_for_role = State()
    waiting_for_group_choice = State()
    waiting_for_new_group_name = State()


# ───────────────────────────────
# Подключение к базе
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ───────────────────────────────
# Главное меню
def main_menu_kb():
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


def get_personalized_menu_kb(role: str):
    """Возвращает персонализированное меню в зависимости от роли"""
    if role == 'teacher':
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="🎓 Указать группу")],
                [KeyboardButton(text="📊 Результаты группы")],
                [KeyboardButton(text="👤 Оценки студента")],
                [KeyboardButton(text="📈 Статистика группы")]
            ],
            resize_keyboard=True
        )
    else:  # student
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="📖 Выбрать преподавателя")],
                [KeyboardButton(text="📊 Мои результаты")]
            ],
            resize_keyboard=True
        )


# ───────────────────────────────
# Команда /start
@router.message(F.text == "/start")
async def cmd_start(message: Message, state: FSMContext):
    # Полностью очищаем состояние при команде /start
    await state.clear()
    
    telegram_id = message.from_user.id

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT role FROM users WHERE telegram_id = ?", (telegram_id,))
        user = cursor.fetchone()

    if user:
        kb = get_personalized_menu_kb(user['role'])
        role_text = "преподаватель" if user['role'] == 'teacher' else "студент"
        await message.answer(
            f"👋 Привет! Ты уже зарегистрирован как {role_text}.",
            reply_markup=kb
        )
    else:
        await message.answer("Введите своё ФИО полностью (например: Иванов Иван Иванович):")
        await state.set_state(Registration.waiting_for_full_name)


@router.message(F.text == "🏠 Главное меню")
async def return_to_main_menu(message: Message, state: FSMContext):
    """Возврат в главное меню"""
    # Очищаем состояние
    await state.clear()
    
    telegram_id = message.from_user.id

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT role FROM users WHERE telegram_id = ?", (telegram_id,))
        user = cursor.fetchone()

    if user:
        kb = get_personalized_menu_kb(user['role'])
        role_text = "преподаватель" if user['role'] == 'teacher' else "студент"
        await message.answer(
            f"🏠 Главное меню\n\nВы зарегистрированы как {role_text}.",
            reply_markup=kb
        )
    else:
        await message.answer("Вы не зарегистрированы. Используйте /start для регистрации.")


# ───────────────────────────────
# Ввод ФИО
@router.message(Registration.waiting_for_full_name)
async def process_full_name(message: Message, state: FSMContext):
    full_name = message.text.strip()
    if len(full_name.split()) < 2:
        await message.answer("Введите фамилию и имя полностью.")
        return

    await state.update_data(full_name=full_name)

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="👨‍🏫 Преподаватель"), KeyboardButton(text="🎓 Студент")]],
        resize_keyboard=True
    )
    await message.answer("Выберите свою роль:", reply_markup=kb)
    await state.set_state(Registration.waiting_for_role)


# ───────────────────────────────
# Выбор роли
@router.message(Registration.waiting_for_role)
async def choose_role(message: Message, state: FSMContext):
    text = message.text
    if text not in ["👨‍🏫 Преподаватель", "🎓 Студент"]:
        await message.answer("Пожалуйста, выберите роль кнопкой.")
        return

    role = "teacher" if text == "👨‍🏫 Преподаватель" else "student"
    telegram_id = message.from_user.id
    data = await state.get_data()
    full_name = data["full_name"]

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO users (telegram_id, full_name, role, date_registered) VALUES (?, ?, ?, ?)",
            (telegram_id, full_name, role, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        conn.commit()

    if role == "teacher":
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="➕ Добавить группу")]],
            resize_keyboard=True
        )
        await message.answer(
            f"{full_name}, ты зарегистрирован как преподаватель.\nДобавь группу, для которой будешь создавать тесты:",
            reply_markup=kb
        )
        await state.set_state(Registration.waiting_for_new_group_name)
    else:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM groups")
            groups = cursor.fetchall()

        if groups:
            kb = ReplyKeyboardMarkup(
                keyboard=[[KeyboardButton(text=row["name"])] for row in groups],
                resize_keyboard=True
            )
            await message.answer("Выберите свою группу:", reply_markup=kb)
            await state.set_state(Registration.waiting_for_group_choice)
        else:
            await message.answer("Пока нет доступных групп. Обратитесь к преподавателю.")
            await state.clear()


# ───────────────────────────────
# Добавление группы преподавателем
# Подсказка при нажатии кнопки "Добавить группу"
@router.message(Registration.waiting_for_new_group_name, F.text == "➕ Добавить группу")
async def hint_add_group(message: Message, state: FSMContext):
    await message.answer("Введите название новой группы сообщением (например: 20Ипо8383).")


# ───────────────────────────────
# Добавление новой группы преподавателем
@router.message(Registration.waiting_for_new_group_name, F.text != "➕ Добавить группу")
async def add_group_name(message: Message, state: FSMContext):
    group_name = message.text.strip()
    telegram_id = message.from_user.id

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        if cursor.fetchone():
            kb = get_personalized_menu_kb('teacher')
            await message.answer("Такая группа уже существует ✅", reply_markup=kb)
            await state.clear()
            return

        cursor.execute("INSERT INTO groups (name) VALUES (?)", (group_name,))
        conn.commit()
        kb = get_personalized_menu_kb('teacher')
        await message.answer(f"Группа '{group_name}' успешно добавлена ✅", reply_markup=kb)

        cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
        teacher = cursor.fetchone()
        cursor.execute("SELECT id FROM groups WHERE name = ?", (group_name,))
        group = cursor.fetchone()

        if teacher and group:
            cursor.execute(
                "INSERT OR IGNORE INTO teacher_groups (teacher_id, group_id) VALUES (?, ?)",
                (teacher["id"], group["id"])
            )
            conn.commit()

    await state.clear()

# ───────────────────────────────
# Студент выбирает группу
@router.message(Registration.waiting_for_group_choice)
async def select_group_for_student(message: Message, state: FSMContext):
    group_name = message.text.strip()
    telegram_id = message.from_user.id

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM groups WHERE name = ?', (group_name,))
        group = cursor.fetchone()

        if group:
            cursor.execute("UPDATE users SET group_id = ? WHERE telegram_id = ?", (group["id"], telegram_id))
            conn.commit()
            # Показываем персонализированное меню для студента
            kb = get_personalized_menu_kb('student')
            await message.answer(f"Ты добавлен в группу {group_name} 🎉", reply_markup=kb)
        else:
            await message.answer("Такой группы не найдено. Проверь правильность написания.")

    await state.clear()
