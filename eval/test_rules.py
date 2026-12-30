"""평가 1. 코치 규칙이 계획서의 표대로 동작하는가 (시나리오 20개)
Claude API 없이 돌아간다. 가짜 학생 기록을 만들고 coach.decide의 답을 확인한다.
실행: python eval/test_rules.py
"""
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))          # coach.py, db 폴더를 찾을 수 있게

import coach
from db.database import add_attempt, add_explanation, mark_helped, style_stats

SCHEMA = ROOT / "db" / "schema.sql"
ALL = coach.STYLES                      # 설명 방식 5가지


def new_db():
    """시나리오마다 새 임시 DB (실제 기록은 건드리지 않음)"""
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    conn.execute("INSERT INTO learners (id, name) VALUES (1, '학생1'), (2, '학생2')")
    return conn


def solve(conn, concept, results, learner=1):
    """results 예: "OXX" → 맞힘, 틀림, 틀림 순서로 풀이 기록"""
    for r in results:
        add_attempt(conn, learner, {"id": "test", "concept": concept}, 0, r == "O")


def explained(conn, concept, styles, learner=1):
    """이 방식들로 이미 설명했다고 기록"""
    for s in styles:
        add_explanation(conn, learner, concept, s)


def fake_client(style=None, error=False):
    """Claude 대신 쓰는 가짜 클라이언트. style을 고른 것처럼 답한다."""
    def create(**kwargs):
        if error:
            raise ConnectionError("연결 실패")
        block = SimpleNamespace(type="tool_use", name="select_style",
                                input={"style": style, "reason": "테스트"})
        return SimpleNamespace(content=[block])
    return SimpleNamespace(messages=SimpleNamespace(create=create))


FAKE_Q = {"id": "heap-test", "concept": "힙", "question": "테스트 문제",
          "wrong_reasons": {"0": "테스트 착각"}}


# ---------- 시나리오 20개: (이름, 실행 함수, 기대값) ----------

def s01():
    c = new_db(); solve(c, "힙", "X")
    d = coach.decide(c, 1, "힙"); return d["action"], d["style"]

def s02():
    c = new_db(); solve(c, "힙", "OOOX")
    d = coach.decide(c, 1, "힙"); return d["action"], d["style"]

def s03():
    c = new_db(); solve(c, "힙", "XX"); explained(c, "힙", ALL[:1])
    d = coach.decide(c, 1, "힙"); return d["action"], d["style"]

def s04():
    c = new_db(); solve(c, "힙", "XOX"); explained(c, "힙", ALL[:1])
    return coach.decide(c, 1, "힙")["action"]

def s05():
    c = new_db(); solve(c, "힙", "XOOX"); explained(c, "힙", ALL[:1])
    return coach.decide(c, 1, "힙")["action"]

def s06():
    c = new_db(); solve(c, "힙", "XXX"); explained(c, "힙", ALL[:2])
    return coach.decide(c, 1, "힙")["style"]

def s07():
    c = new_db(); solve(c, "힙", "XXX"); explained(c, "힙", ALL)
    d = coach.decide(c, 1, "힙"); return d["action"], d["concept"]

def s08():
    c = new_db(); solve(c, "힙 정렬", "XXX"); explained(c, "힙 정렬", ALL)
    d = coach.decide(c, 1, "힙 정렬"); return d["action"], d["concept"]

def s09():
    c = new_db(); solve(c, "그래프 BFS/DFS", "XXX"); explained(c, "그래프 BFS/DFS", ALL)
    d = coach.decide(c, 1, "그래프 BFS/DFS"); return d["action"], d["concept"]

def s10():
    c = new_db(); solve(c, "스택", "XXX"); explained(c, "스택", ALL)
    d = coach.decide(c, 1, "스택"); return d["action"], d["style"]

def s11():
    c = new_db(); explained(c, "힙", ["비유형"]); solve(c, "힙", "OOX")
    d = coach.decide(c, 1, "힙"); return d["action"], d["style"]

def s12():
    c = new_db(); solve(c, "힙", "XXX", learner=2); explained(c, "힙", ALL, learner=2)
    solve(c, "힙", "X")
    return coach.decide(c, 1, "힙")["action"]

def s13():
    c = new_db(); solve(c, "큐", "XXX"); explained(c, "큐", ALL); solve(c, "스택", "X")
    d = coach.decide(c, 1, "스택"); return d["action"], d["style"]

def s14():
    c = new_db(); solve(c, "힙", "XX"); explained(c, "힙", ["정의·공식형", "그림·표형"])
    return coach.decide(c, 1, "힙")["candidates"]

def s15():
    c = new_db(); solve(c, "힙", "XX"); explained(c, "힙", ALL[:1])
    d = coach.decide(c, 1, "힙", chooser=lambda cands: ("그림·표형", "표가 잘 맞음"))
    return d["style"], d["why"]

def s16():
    c = new_db(); solve(c, "힙", "XX")
    style, _ = coach.choose_style_with_claude(fake_client("단계별 예제형"), c, 1, FAKE_Q, 0,
                                              ["비유형", "단계별 예제형"])
    return style

def s17():
    c = new_db()
    style, _ = coach.choose_style_with_claude(fake_client("정의·공식형"), c, 1, FAKE_Q, 0,
                                              ["비유형", "단계별 예제형"])
    return style

def s18():
    c = new_db()
    style, _ = coach.choose_style_with_claude(fake_client(error=True), c, 1, FAKE_Q, 0,
                                              ["비유형", "단계별 예제형"])
    return style

def s19():
    c = new_db(); explained(c, "힙", ["비유형"]); mark_helped(c, 1, "힙", True)
    return c.execute("SELECT helped FROM explanations").fetchone()[0]

def s20():
    c = new_db()
    explained(c, "힙", ["비유형"]); mark_helped(c, 1, "힙", True)
    explained(c, "큐", ["비유형"]); mark_helped(c, 1, "큐", False)
    explained(c, "스택", ["정의·공식형"])              # 아직 결과 모름 → 통계에서 빠져야 함
    return sorted(style_stats(c, 1))


SCENARIOS = [
    ("처음 틀림 → 기본 방식 그대로", s01, ("same", "정의·공식형")),
    ("맞히다가 한 번 틀림 → 그대로", s02, ("same", "정의·공식형")),
    ("최근 3번 중 2번 틀림 → 방식 바꿈", s03, ("switch", "비유형")),
    ("틀림·맞힘·틀림(3번 중 2번) → 바꿈", s04, "switch"),
    ("최근 3번 중 1번만 틀림 → 그대로", s05, "same"),
    ("2가지 써 봄 → 세 번째 방식으로", s06, "단계별 예제형"),
    ("5가지 다 써도 틀림(힙) → 이진 트리로", s07, ("prereq", "이진 트리")),
    ("5가지 다 써도 틀림(힙 정렬) → 힙으로", s08, ("prereq", "힙")),
    ("선수 개념이 2개(그래프) → 첫 번째(스택)", s09, ("prereq", "스택")),
    ("선수 개념 없음(스택) → 오개념 교정형", s10, ("same", "오개념 교정형")),
    ("처음 틀림이면 마지막에 쓴 방식 유지", s11, ("same", "비유형")),
    ("다른 학생 기록은 영향 없음", s12, "same"),
    ("다른 개념 기록은 영향 없음", s13, ("same", "정의·공식형")),
    ("후보에는 안 써 본 방식만", s14, ["비유형", "단계별 예제형", "오개념 교정형"]),
    ("Claude가 고른 방식을 그대로 씀", s15, ("그림·표형", "표가 잘 맞음")),
    ("Claude 선택(후보 안) → 받아들임", s16, "단계별 예제형"),
    ("Claude가 후보 밖을 고름 → 첫 후보로", s17, "비유형"),
    ("Claude 연결 오류 → 첫 후보로", s18, "비유형"),
    ("설명 뒤 맞힘 → helped = 1 기록", s19, 1),
    ("방식별 효과 통계 (결과 모르는 건 제외)", s20, [("비유형", 2, 1)]),
]


if __name__ == "__main__":
    passed = 0
    for i, (name, fn, want) in enumerate(SCENARIOS, start=1):
        try:
            got = fn()
        except Exception as e:          # 오류가 나도 멈추지 않고 '실패'로 센다
            got = f"오류: {e.__class__.__name__} {e}"
        ok = got == want
        passed += ok
        print(f"{i:2}. {'통과' if ok else '실패'} | {name}" + ("" if ok else f"\n     기대: {want}\n     실제: {got}"))
    print(f"\n결과: {len(SCENARIOS)}개 중 {passed}개 통과")