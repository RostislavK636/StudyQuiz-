# utils/helpers.py
import time
import sqlite3
from datetime import datetime
from config import DB_PATH

def format_date(dt: str):
    """Превращаем строку из БД в красивый формат."""
    try:
        return datetime.strptime(dt, "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
    except Exception:
        return dt

def clean_text(text: str):
    """Удаляем лишние пробелы и символы."""
    return text.strip()

def _exec(sql, params=()):
    """Выполнение SQL запроса с автоматическим управлением соединением"""
    con = sqlite3.connect(DB_PATH)
    try:
        con.execute(sql, params)
        con.commit()
    finally:
        con.close()

def log_latency(action: str, start_t: float, user_id: int | None = None, topic_id: int | None = None):
    """Логирование латентности действий бота"""
    dt_ms = int((time.time() - start_t) * 1000)
    _exec(
        "INSERT INTO tech_logs(user_id, topic_id, action, latency_ms, ts) VALUES (?,?,?,?,?)",
        (user_id, topic_id, action, dt_ms, int(time.time()))
    )

def mark_start_attempt(student_id: int, topic_id: int):
    """Отметка начала попытки прохождения теста"""
    _exec("""
      INSERT INTO results(student_id, topic_id, correct_answers, total_questions, score, date, start_ts)
      VALUES(?, ?, 0, 0, 0, DATE('now'), strftime('%s','now'))
      ON CONFLICT(student_id, topic_id) DO UPDATE SET
        start_ts = COALESCE(results.start_ts, excluded.start_ts)
    """, (student_id, topic_id))

def mark_finish_attempt(student_id: int, topic_id: int, correct: int, total: int, score: int):
    """Отметка завершения попытки прохождения теста"""
    _exec(
        """
        UPDATE results
        SET correct_answers=?, total_questions=?, score=?, end_ts=strftime('%s','now')
        WHERE student_id=? AND topic_id=?;
        """,
        (correct, total, score, student_id, topic_id)
    )
