"""학습 기록 DB를 다루는 함수 모음 (실제 사용용).
init_db.py는 테스트용이라 매번 지우지만, 여기서는 기록을 계속 쌓는다.
"""
import json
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


# ---------- 코치 판단에 쓰는 조회 함수 ----------

def recent_wrong_count(conn, learner_id, concept, n=3):
    """이 개념의 최근 n번 중 틀린 횟수"""
    row = conn.execute(
        """SELECT COALESCE(SUM(1 - is_correct), 0) FROM (
               SELECT is_correct FROM attempts
               WHERE learner_id = ? AND concept = ?
               ORDER BY id DESC LIMIT ?)""",
        (learner_id, concept, n)).fetchone()
    return row[0]


def used_styles(conn, learner_id, concept):
    """이 개념에서 이미 써 본 설명 방식 목록"""
    return {r[0] for r in conn.execute(
        "SELECT DISTINCT style FROM explanations WHERE learner_id = ? AND concept = ?",
        (learner_id, concept))}


def last_style(conn, learner_id, concept):
    """이 개념에서 가장 최근에 쓴 설명 방식 (없으면 None)"""
    row = conn.execute(
        "SELECT style FROM explanations WHERE learner_id = ? AND concept = ? ORDER BY id DESC LIMIT 1",
        (learner_id, concept)).fetchone()
    return row[0] if row else None


def mark_helped(conn, learner_id, concept, is_correct):
    """직전 설명 뒤에 같은 개념 문제를 맞혔는지(helped)를 기록한다."""
    conn.execute(
        """UPDATE explanations SET helped = ?
           WHERE id = (SELECT id FROM explanations
                       WHERE learner_id = ? AND concept = ? AND helped IS NULL
                       ORDER BY id DESC LIMIT 1)""",
        (int(is_correct), learner_id, concept))
    conn.commit()
    
def style_stats(conn, learner_id):
    """이 학생에게 설명 방식별로 몇 번 썼고, 그중 몇 번 효과가 있었는지 (모든 개념 합산)"""
    return conn.execute(
        "SELECT style, COUNT(*), SUM(helped) FROM explanations "
        "WHERE learner_id = ? AND helped IS NOT NULL GROUP BY style",
        (learner_id,)).fetchall()

# ---------- 학습 기록 화면(대시보드)에 쓰는 조회 함수 ----------

def recent_wrongs(conn, learner_id, n=5):
    """최근에 틀린 기록 n개 (최신 순)"""
    return conn.execute(
        "SELECT question_id, concept, chosen, created_at FROM attempts "
        "WHERE learner_id = ? AND is_correct = 0 ORDER BY id DESC LIMIT ?",
        (learner_id, n)).fetchall()
    


# ---------- 학습 목표 ----------

def save_goal(conn, learner_id, text, exam_date, daily_target, focus_concepts):
    """목표를 저장한다. 이미 있으면 새 내용으로 바꾼다."""
    conn.execute(
        """INSERT INTO goals (learner_id, text, exam_date, daily_target, focus_concepts)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(learner_id) DO UPDATE SET
               text = excluded.text, exam_date = excluded.exam_date,
               daily_target = excluded.daily_target, focus_concepts = excluded.focus_concepts,
               updated_at = datetime('now', 'localtime')""",
        (learner_id, text, exam_date, daily_target, json.dumps(focus_concepts, ensure_ascii=False)))
    conn.commit()


def get_goal(conn, learner_id):
    """저장된 목표를 돌려준다. 없으면 None."""
    row = conn.execute(
        "SELECT text, exam_date, daily_target, focus_concepts FROM goals WHERE learner_id = ?",
        (learner_id,)).fetchone()
    if row is None:
        return None
    return {"text": row[0], "exam_date": row[1], "daily_target": row[2],
            "focus_concepts": json.loads(row[3])}


def today_count(conn, learner_id):
    """오늘 푼 문제 수"""
    row = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE learner_id = ? "
        "AND date(created_at) = date('now', 'localtime')",
        (learner_id,)).fetchone()
    return row[0]

# ---------- 12일차: 학습자 확인, 숙달 판정 ----------

def learner_exists(conn, learner_id):
    """이 번호의 학습자가 DB에 있는지"""
    return conn.execute("SELECT 1 FROM learners WHERE id = ?", (learner_id,)).fetchone() is not None


def correct_streak(conn, learner_id, concept):
    """이 개념에서 가장 최근부터 몇 문제 연속으로 맞혔는지"""
    streak = 0
    for (is_correct,) in conn.execute(
            "SELECT is_correct FROM attempts WHERE learner_id = ? AND concept = ? ORDER BY id DESC",
            (learner_id, concept)):
        if not is_correct:
            break
        streak += 1
    return streak
