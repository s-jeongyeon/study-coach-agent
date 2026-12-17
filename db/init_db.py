"""학습 기록 DB를 만들고, 가짜 기록으로 핵심 쿼리 두 개를 확인하는 스크립트.
사용법: 터미널에서  python db/init_db.py
"""
import sqlite3
from pathlib import Path

DB_DIR = Path(__file__).parent
DB_PATH = DB_DIR / "learner.sqlite"
SCHEMA = DB_DIR / "schema.sql"

STYLES = ["정의·공식형", "비유형", "단계별 예제형", "그림·표형", "오개념 교정형"]


def create_db():
    if DB_PATH.exists():
        DB_PATH.unlink()  # 테스트용이라 매번 새로 만든다
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    return conn


def insert_fake_data(conn):
    conn.execute("INSERT INTO learners (id, name, goal) VALUES (1, '테스트 학생', '자료구조 기말 대비')")
    # 힙: 정답 → 오답 → 오답 (최근 3번 중 2번 틀림 = 재오답)
    # 시간 순서를 확실히 하려고 created_at을 직접 넣는다
    attempts = [
        (1, "heap-01", "힙", 0, 1, None,     "2026-12-18 10:00:00"),
        (1, "heap-06", "힙", 1, 0, None,     "2026-12-18 10:05:00"),
        (1, "heap-07", "힙", 0, 0, "정의·공식형", "2026-12-18 10:10:00"),
        # 스택: 정답 2번 (재오답 아님)
        (1, "stack-01", "스택", 1, 1, None,  "2026-12-18 10:20:00"),
        (1, "stack-02", "스택", 3, 1, None,  "2026-12-18 10:25:00"),
    ]
    conn.executemany(
        "INSERT INTO attempts (learner_id, question_id, concept, chosen, is_correct, style_used, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)", attempts)
    # 힙에 대해 이미 두 가지 방식으로 설명해 봄
    conn.executemany(
        "INSERT INTO explanations (learner_id, concept, style, helped) VALUES (?, ?, ?, ?)",
        [(1, "힙", "정의·공식형", 0), (1, "힙", "비유형", None)])
    conn.commit()


def recent_wrong_count(conn, learner_id, concept, n=3):
    """쿼리 1: 이 개념의 최근 n번 중 틀린 횟수"""
    row = conn.execute(
        """SELECT COALESCE(SUM(1 - is_correct), 0) FROM (
               SELECT is_correct FROM attempts
               WHERE learner_id = ? AND concept = ?
               ORDER BY created_at DESC, id DESC LIMIT ?)""",
        (learner_id, concept, n)).fetchone()
    return row[0]


def unused_styles(conn, learner_id, concept):
    """쿼리 2: 이 개념에서 아직 안 써 본 설명 방식"""
    used = {r[0] for r in conn.execute(
        "SELECT DISTINCT style FROM explanations WHERE learner_id = ? AND concept = ?",
        (learner_id, concept))}
    return [s for s in STYLES if s not in used]


def main():
    conn = create_db()
    insert_fake_data(conn)

    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print("만든 테이블:", ", ".join(tables))

    ok = True
    for concept, expected in [("힙", 2), ("스택", 0)]:
        got = recent_wrong_count(conn, 1, concept)
        repeat = "재오답 → 설명 방식 전환" if got >= 2 else "재오답 아님"
        mark = "OK" if got == expected else "확인 필요"
        ok &= got == expected
        print(f"[쿼리 1] {concept}: 최근 3번 중 {got}번 틀림 ({repeat}) ... {mark}")

    left = unused_styles(conn, 1, "힙")
    expected_left = ["단계별 예제형", "그림·표형", "오개념 교정형"]
    mark = "OK" if left == expected_left else "확인 필요"
    ok &= left == expected_left
    print(f"[쿼리 2] 힙에서 아직 안 써 본 방식: {', '.join(left)} ... {mark}")

    conn.close()
    print(f"\nDB 파일: {DB_PATH}")
    print("[통과] DB가 제대로 만들어졌어요." if ok else "[확인 필요] 결과가 예상과 달라요.")


if __name__ == "__main__":
    main()