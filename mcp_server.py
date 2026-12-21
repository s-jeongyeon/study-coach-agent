"""학습 코치 MCP 서버 — Claude가 학습 기록 DB(coach.sqlite)를 '조회'만 할 수 있게 연결한다.

위치: study-coach 폴더 맨 위 (coach.py, quiz.py와 같은 곳)
실행: python mcp_server.py   (보통은 직접 실행하지 않고 Claude Desktop이 실행함)

안전장치
- DB를 읽기 전용(mode=ro)으로 연다. 도구가 실수로라도 기록을 고치거나 지울 수 없다.
- 문제를 보여 줄 때 정답 칸은 빼고 보낸다.
- stdout에는 아무것도 print 하지 않는다. (MCP 통신 통로라서 print하면 연결이 깨짐)
"""
import json
import random
import sqlite3
from pathlib import Path

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

ROOT = Path(__file__).parent
DB_PATH = ROOT / "db" / "coach.sqlite"
QUESTIONS_PATH = ROOT / "data" / "questions.json"
CONCEPTS_PATH = ROOT / "data" / "concepts.json"

# questions.json에서 정답을 담고 있을 수 있는 칸 이름 (실제 이름과 다르면 여기에 추가)
ANSWER_KEYS = {"answer", "answer_index", "correct", "correct_index", "solution", "explanation"}

mcp = _Server("study-coach")


# ---------- 내부 도우미 ----------

def _conn():
    """학습 기록 DB를 읽기 전용으로 연다."""
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DB 파일이 없습니다: {DB_PATH} (quiz.py로 문제를 한 번 풀면 생깁니다)")
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _learner_id(conn, learner_name):
    row = conn.execute("SELECT id FROM learners WHERE name = ?", (learner_name,)).fetchone()
    if row is None:
        names = [r["name"] for r in conn.execute("SELECT name FROM learners")]
        raise ValueError(f"'{learner_name}' 학습자가 없습니다. 등록된 학습자: {names}")
    return row["id"]


def _load_json(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    # [ {...}, {...} ] 형태와 {"questions": [...]} 형태 둘 다 처리
    if isinstance(data, dict) and len(data) == 1 and isinstance(next(iter(data.values())), list):
        data = next(iter(data.values()))
    return data


def _questions():
    return _load_json(QUESTIONS_PATH)


def _hide_answer(q):
    return {k: v for k, v in q.items() if k not in ANSWER_KEYS}


# ---------- Claude가 쓸 수 있는 도구 ----------

@mcp.tool()
def list_learners() -> list[dict]:
    """등록된 학습자 목록과 각자의 학습 목표를 보여 준다. 학습자 이름을 모를 때 먼저 호출한다."""
    with _conn() as conn:
        rows = conn.execute("SELECT name, goal, created_at FROM learners ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@mcp.tool()
def list_concepts() -> list:
    """문제은행에 있는 개념 목록을 보여 준다. get_questions_by_concept에 넣을 개념 이름을 확인할 때 쓴다."""
    if CONCEPTS_PATH.exists():
        return _load_json(CONCEPTS_PATH)
    return sorted({q["concept"] for q in _questions()})


@mcp.tool()
def get_weak_concepts(learner_name: str, limit: int = 5) -> list[dict]:
    """학습자가 약한 개념을 정답률이 낮은 순서로 보여 준다.

    각 개념마다 푼 문제 수, 맞힌 수, 정답률(%), 연속 정답 수, 숙달 여부를 돌려준다.
    """
    with _conn() as conn:
        lid = _learner_id(conn, learner_name)
        rows = conn.execute(
            """SELECT a.concept,
                      COUNT(*)                          AS solved,
                      SUM(a.is_correct)                 AS correct,
                      ROUND(100.0 * SUM(a.is_correct) / COUNT(*), 1) AS accuracy,
                      COALESCE(s.streak, 0)             AS streak,
                      COALESCE(s.mastered, 0)           AS mastered
               FROM attempts a
               LEFT JOIN concept_state s
                      ON s.learner_id = a.learner_id AND s.concept = a.concept
               WHERE a.learner_id = ?
               GROUP BY a.concept
               ORDER BY accuracy ASC, solved DESC
               LIMIT ?""",
            (lid, limit)).fetchall()
    return [dict(r) for r in rows]


@mcp.tool()
def get_recent_mistakes(learner_name: str, limit: int = 10) -> list[dict]:
    """학습자가 최근에 틀린 문제를 최신순으로 보여 준다. 문제 내용도 함께 붙인다(정답은 빼고)."""
    by_id = {str(q["id"]): q for q in _questions()}
    with _conn() as conn:
        lid = _learner_id(conn, learner_name)
        rows = conn.execute(
            """SELECT question_id, concept, chosen, style_used, created_at
               FROM attempts
               WHERE learner_id = ? AND is_correct = 0
               ORDER BY id DESC
               LIMIT ?""",
            (lid, limit)).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        q = by_id.get(str(r["question_id"]))
        item["question"] = _hide_answer(q) if q else None
        result.append(item)
    return result


@mcp.tool()
def get_questions_by_concept(concept: str, count: int = 3) -> list[dict]:
    """특정 개념의 문제를 무작위로 count개 가져온다. 정답은 빼고 보낸다."""
    pool = [q for q in _questions() if q.get("concept") == concept]
    if not pool:
        raise ValueError(f"'{concept}' 개념의 문제가 없습니다. list_concepts로 개념 이름을 확인하세요.")
    return [_hide_answer(q) for q in random.sample(pool, min(count, len(pool)))]


@mcp.tool()
def get_style_effectiveness(learner_name: str) -> list[dict]:
    """설명 방식(비유형, 단계별 예제형 등)별로 이 학습자에게 몇 번 썼고, 그 뒤 문제를 맞힌 비율이 얼마인지 보여 준다."""
    with _conn() as conn:
        lid = _learner_id(conn, learner_name)
        rows = conn.execute(
            """SELECT style,
                      COUNT(*)     AS used,
                      SUM(helped)  AS helped,
                      ROUND(100.0 * SUM(helped) / COUNT(*), 1) AS help_rate
               FROM explanations
               WHERE learner_id = ? AND helped IS NOT NULL
               GROUP BY style
               ORDER BY help_rate DESC""",
            (lid,)).fetchall()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    mcp.run()  # 기본값 stdio: Claude Desktop과 표준입출력으로 통신
