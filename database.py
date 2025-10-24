import sqlite3
from config import DB_PATH


def create_tables():
    """Явная инициализация БД и всех таблиц. Вызывать при старте бота."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # ───────────────────────────────
    # Таблица пользователей
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER UNIQUE,
        full_name TEXT,
        role TEXT CHECK(role IN ('teacher', 'student')),
        group_id INTEGER,
        date_registered TEXT
    )
    ''')

    # ───────────────────────────────
    # Таблицы для групп и связи преподавателей с группами
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS teacher_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        teacher_id INTEGER,
        group_id INTEGER,
        FOREIGN KEY (teacher_id) REFERENCES users(id),
        FOREIGN KEY (group_id) REFERENCES groups(id)
    )
    ''')

    # ───────────────────────────────
    # Таблица предметов
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        date_created TEXT
    )
    ''')

    # ───────────────────────────────
    # Таблица связи предметов с группами
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS group_subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id INTEGER,
        subject_id INTEGER,
        teacher_id INTEGER,
        date_created TEXT,
        FOREIGN KEY (group_id) REFERENCES groups(id),
        FOREIGN KEY (subject_id) REFERENCES subjects(id),
        FOREIGN KEY (teacher_id) REFERENCES users(id)
    )
    ''')

    # ───────────────────────────────
    # Таблица тем (обновленная с предметами)
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS topic (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        teacher_id INTEGER,
        group_id INTEGER,
        subject_id INTEGER,
        title TEXT,
        date_created TEXT,
        FOREIGN KEY (teacher_id) REFERENCES users(id),
        FOREIGN KEY (group_id) REFERENCES groups(id),
        FOREIGN KEY (subject_id) REFERENCES subjects(id)
    )
    ''')

    # ───────────────────────────────
    # Таблица вопросов
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER,
        question_text TEXT,
        options TEXT,              -- JSON-строка с вариантами
        correct_answer TEXT,
        FOREIGN KEY (topic_id) REFERENCES topic(id)
    )
    ''')

    # ───────────────────────────────
    # Таблица результатов
    # ───────────────────────────────
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        topic_id INTEGER,
        correct_answers INTEGER,
        total_questions INTEGER,
        score REAL,
        date TEXT,
        FOREIGN KEY (student_id) REFERENCES users(id),
        FOREIGN KEY (topic_id) REFERENCES topic(id)
    )
    ''')

    # ───────────────────────────────
    # Миграция данных для поддержки предметов
    # ───────────────────────────────
    migrate_subjects_data(cursor)
    
    conn.commit()
    conn.close()
    print("Таблицы БД проверены/созданы.")


def migrate_subjects_data(cursor):
    """Миграция существующих данных для поддержки предметов"""
    try:
        # Проверяем, есть ли уже предметы
        cursor.execute("SELECT COUNT(*) FROM subjects")
        subjects_count = cursor.fetchone()[0]
        
        if subjects_count == 0:
            # Создаем базовые предметы
            default_subjects = [
                ("Базы данных", "Основы проектирования и работы с базами данных"),
                ("Программирование", "Основы программирования и алгоритмов"),
                ("Математика", "Математические дисциплины"),
                ("Информатика", "Основы информатики и вычислительной техники")
            ]
            
            for name, description in default_subjects:
                cursor.execute(
                    "INSERT INTO subjects (name, description, date_created) VALUES (?, ?, ?)",
                    (name, description, "2025-01-01 00:00:00")
                )
            
            print("Созданы базовые предметы.")
        
        # Проверяем, нужно ли добавить subject_id в существующие темы
        cursor.execute("PRAGMA table_info(topic)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'subject_id' not in columns:
            # Добавляем колонку subject_id
            cursor.execute("ALTER TABLE topic ADD COLUMN subject_id INTEGER")
            
            # Устанавливаем дефолтный предмет для существующих тем
            cursor.execute("SELECT id FROM subjects WHERE name = 'Базы данных' LIMIT 1")
            default_subject = cursor.fetchone()
            if default_subject:
                cursor.execute(
                    "UPDATE topic SET subject_id = ? WHERE subject_id IS NULL",
                    (default_subject[0],)
                )
            
            print("Добавлена колонка subject_id в таблицу topic.")
        
        # Миграция связей предметов с группами
        cursor.execute("SELECT COUNT(*) FROM group_subjects")
        group_subjects_count = cursor.fetchone()[0]
        
        if group_subjects_count == 0:
            # Создаем связи для существующих тем
            cursor.execute("""
                SELECT DISTINCT t.group_id, t.subject_id, t.teacher_id
                FROM topic t
                WHERE t.group_id IS NOT NULL AND t.subject_id IS NOT NULL
            """)
            existing_relations = cursor.fetchall()
            
            for group_id, subject_id, teacher_id in existing_relations:
                cursor.execute("""
                    INSERT OR IGNORE INTO group_subjects (group_id, subject_id, teacher_id, date_created)
                    VALUES (?, ?, ?, ?)
                """, (group_id, subject_id, teacher_id, "2025-01-01 00:00:00"))
            
            print("Созданы связи предметов с группами.")
            
    except Exception as e:
        print(f"Ошибка при миграции данных: {e}")


def run_migrations():
    """Выполнение миграций БД для добавления метрик"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Создаем таблицу tech_logs если не существует
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS tech_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            topic_id INTEGER,
            action TEXT NOT NULL,
            latency_ms INTEGER NOT NULL,
            ts INTEGER NOT NULL
        )
        ''')
        
        # Проверяем наличие колонок start_ts и end_ts в таблице results
        cursor.execute("PRAGMA table_info(results)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'start_ts' not in columns:
            cursor.execute("ALTER TABLE results ADD COLUMN start_ts INTEGER")
            print("Добавлена колонка start_ts в таблицу results.")
        
        if 'end_ts' not in columns:
            cursor.execute("ALTER TABLE results ADD COLUMN end_ts INTEGER")
            print("Добавлена колонка end_ts в таблицу results.")
        
        # Добавляем уникальное ограничение для student_id + topic_id если его нет
        cursor.execute("PRAGMA index_list(results)")
        indexes = cursor.fetchall()
        has_unique_constraint = any('student_id' in str(idx) and 'topic_id' in str(idx) for idx in indexes)
        
        if not has_unique_constraint:
            try:
                cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_results_student_topic ON results(student_id, topic_id)")
                print("Добавлено уникальное ограничение student_id + topic_id в таблицу results.")
            except Exception as e:
                print(f"Не удалось добавить уникальное ограничение: {e}")
        
        conn.commit()
        print("Миграции БД выполнены успешно.")
        
    except Exception as e:
        print(f"Ошибка при выполнении миграций: {e}")
        conn.rollback()
    finally:
        conn.close()