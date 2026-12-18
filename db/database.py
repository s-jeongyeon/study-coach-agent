"""학습 기록 DB를 다루는 함수 모음 (실제 사용용).
init_db.py는 테스트용이라 매번 지우지만, 여기서는 기록을 계속 쌓는다.
"""
import sqlite3
from pathlib import Path

DB_DIR = Path(__file__).parent
DB_PATH = DB_DIR / "coach.sqlite"      # 실제 기록 파일 (테스트용 learner.sqlite와 따로)
SCHEMA = DB_DIR / "schema.sql"


def get_conn():
    """DB를 열고, 테이블이 없으면 만든다. (기존 기록은 지우지 않음)"""
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    return conn


def get_or_create_learner(conn, name):
    """이름으로 학습자를 찾고, 없으면 새로 등록한 뒤 id를 돌려준다."""
    row = conn.execute("SELECT id FROM learners WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    cur = conn.execute("INSERT INTO learners (name, goal) VALUES (?, ?)", (name, "자료구조 기말 대비"))
    conn.commit()
    return cur.lastrowid


def add_attempt(conn, learner_id, question, chosen, is_correct, style_used=None):
    """문제를 한 번 풀 때마다 풀이 일기에 한 줄 적는다."""
    conn.execute(
        "INSERT INTO attempts (learner_id, question_id, concept, chosen, is_correct, style_used) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (learner_id, question["id"], question["concept"], chosen, int(is_correct), style_used))
    conn.commit()


def add_explanation(conn, learner_id, concept, style):
    """설명을 한 번 할 때마다 설명 기록장에 한 줄 적는다."""
    conn.execute(
        "INSERT INTO explanations (learner_id, concept, style) VALUES (?, ?, ?)",
        (learner_id, concept, style))
    conn.commit()


def concept_summary(conn, learner_id):
    """개념별로 몇 문제 풀었고 몇 개 맞혔는지 돌려준다."""
    return conn.execute(
        "SELECT concept, COUNT(*), SUM(is_correct) FROM attempts "
        "WHERE learner_id = ? GROUP BY concept ORDER BY concept",
        (learner_id,)).fetchall()