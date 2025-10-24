# services/stats.py
import sqlite3
from config import DB_PATH

def get_group_average(group_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT AVG(score) FROM results r
        JOIN users u ON r.student_id = u.id
        WHERE u.group_id = ?
    """, (group_id,))
    avg = cursor.fetchone()[0]
    conn.close()
    return round(avg or 0, 2)

def get_student_progress(student_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT t.title, r.score
        FROM results r
        JOIN topic t ON r.topic_id = t.id
        WHERE r.student_id = ?
    """, (student_id,))
    results = cursor.fetchall()
    conn.close()
    return results
