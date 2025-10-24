#!/usr/bin/env python3
import sqlite3
from datetime import datetime

def view_all_metrics():
    """Просмотр всех метрик в удобном формате"""
    con = sqlite3.connect('data/exam.db')
    cur = con.cursor()
    
    print("=" * 60)
    print("📊 ПОЛНЫЙ ОТЧЕТ ПО МЕТРИКАМ БОТА")
    print("=" * 60)
    
    # 1. Общая статистика
    print("\n🔢 ОБЩАЯ СТАТИСТИКА:")
    cur.execute("SELECT COUNT(*) FROM users WHERE role='student'")
    students_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users WHERE role='teacher'")
    teachers_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM topic")
    topics_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM results")
    results_count = cur.fetchone()[0]
    
    print(f"  👥 Студентов: {students_count}")
    print(f"  👨‍🏫 Преподавателей: {teachers_count}")
    print(f"  📚 Тем: {topics_count}")
    print(f"  📝 Результатов тестов: {results_count}")
    
    # 2. Статистика по латентности
    print("\n⚡ СТАТИСТИКА ЛАТЕНТНОСТИ:")
    cur.execute("SELECT COUNT(*) FROM tech_logs")
    logs_count = cur.fetchone()[0]
    print(f"  📊 Всего записей в логах: {logs_count}")
    
    if logs_count > 0:
        cur.execute("SELECT action, COUNT(*), AVG(latency_ms), MIN(latency_ms), MAX(latency_ms) FROM tech_logs GROUP BY action")
        latency_stats = cur.fetchall()
        for action, count, avg_lat, min_lat, max_lat in latency_stats:
            print(f"  🔸 {action}: {count} записей, avg={avg_lat:.1f}ms, min={min_lat}ms, max={max_lat}ms")
    
    # 3. Статистика по темам
    print("\n📚 СТАТИСТИКА ПО ТЕМАМ:")
    cur.execute("""
        SELECT t.id, t.title, 
               COUNT(r.id) as attempts,
               ROUND(AVG(r.score), 1) as avg_score,
               ROUND(AVG((r.end_ts-r.start_ts)/60.0), 1) as avg_minutes
        FROM topic t
        LEFT JOIN results r ON t.id = r.topic_id AND r.end_ts IS NOT NULL
        GROUP BY t.id, t.title
        ORDER BY attempts DESC
    """)
    topic_stats = cur.fetchall()
    
    for topic_id, title, attempts, avg_score, avg_minutes in topic_stats:
        print(f"  📖 Тема {topic_id}: '{title}'")
        print(f"     Попыток: {attempts}, Средний балл: {avg_score}%, Время: {avg_minutes} мин")
    
    # 4. Топ студентов по результатам
    print("\n🏆 ТОП СТУДЕНТОВ:")
    cur.execute("""
        SELECT u.full_name, 
               COUNT(r.id) as attempts,
               ROUND(AVG(r.score), 1) as avg_score,
               MAX(r.score) as best_score
        FROM users u
        JOIN results r ON u.id = r.student_id
        WHERE u.role = 'student'
        GROUP BY u.id, u.full_name
        ORDER BY avg_score DESC
        LIMIT 5
    """)
    top_students = cur.fetchall()
    
    for name, attempts, avg_score, best_score in top_students:
        print(f"  🥇 {name}: {attempts} попыток, средний балл {avg_score}%, лучший {best_score}%")
    
    # 5. Последние активности
    print("\n🕒 ПОСЛЕДНИЕ АКТИВНОСТИ:")
    cur.execute("""
        SELECT action, user_id, topic_id, latency_ms, 
               datetime(ts, 'unixepoch', 'localtime') as local_time
        FROM tech_logs 
        ORDER BY ts DESC 
        LIMIT 10
    """)
    recent_activities = cur.fetchall()
    
    for action, user_id, topic_id, latency, local_time in recent_activities:
        print(f"  🔸 {local_time}: {action} (user:{user_id}, topic:{topic_id}, {latency}ms)")
    
    # 6. Completion по группам
    print("\n📈 COMPLETION ПО ГРУППАМ:")
    cur.execute("""
        SELECT g.name, 
               COUNT(DISTINCT u.id) as total_students,
               COUNT(DISTINCT r.student_id) as completed_students,
               ROUND(100.0 * COUNT(DISTINCT r.student_id) / COUNT(DISTINCT u.id), 1) as completion_pct
        FROM groups g
        LEFT JOIN users u ON g.id = u.group_id AND u.role = 'student'
        LEFT JOIN results r ON u.id = r.student_id AND r.end_ts IS NOT NULL
        GROUP BY g.id, g.name
        HAVING total_students > 0
    """)
    completion_stats = cur.fetchall()
    
    for group_name, total, completed, pct in completion_stats:
        print(f"  📊 {group_name}: {completed}/{total} = {pct}%")
    
    con.close()
    print("\n" + "=" * 60)
    print("✅ Отчет завершен!")
    print("=" * 60)

if __name__ == "__main__":
    view_all_metrics()
