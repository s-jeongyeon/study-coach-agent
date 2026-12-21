"""코치 판단 규칙 테스트 (Claude API 없이 실행됨)
가짜 학생이 '힙'을 계속 틀렸을 때 설명 방식이 순서대로 바뀌는지 확인한다.
실행: python test_coach.py
"""
import sqlite3
from pathlib import Path

import coach
from db.database import add_attempt, add_explanation

SCHEMA = Path(__file__).parent / "db" / "schema.sql"

# 실제 기록(coach.sqlite)을 건드리지 않도록 메모리 안에 임시 DB를 만든다
conn = sqlite3.connect(":memory:")
conn.executescript(SCHEMA.read_text(encoding="utf-8"))
conn.execute("INSERT INTO learners (id, name) VALUES (1, '테스트')")

expected = ["정의·공식형", "비유형", "단계별 예제형", "그림·표형", "오개념 교정형", "이진 트리로 이동"]
fake_q = {"id": "heap-test", "concept": "힙"}

ok = True
for i, want in enumerate(expected, start=1):
    add_attempt(conn, 1, fake_q, chosen=0, is_correct=False)      # 힙을 또 틀림
    d = coach.decide(conn, 1, "힙")
    got = "이진 트리로 이동" if d["action"] == "prereq" else d["style"]
    mark = "OK" if got == want else "확인 필요"
    ok &= got == want
    print(f"{i}번째 틀림 → {got:<10} (예상: {want}) ... {mark}")
    if d["action"] != "prereq":
        add_explanation(conn, 1, "힙", d["style"])                # 그 방식으로 설명했다고 기록

print("\n[통과] 코치 판단 순서가 맞아요." if ok else "\n[확인 필요] 순서가 예상과 달라요.")