"""평가 2. 설명 방식을 바꾸는 것(B)이 난이도만 낮추는 것(A)보다 나은가
가상 학습자 시뮬레이션. Claude API 없이 돌아가고, 결과는 매번 같다(seed 고정).

[가정] 학생마다 '이해가 되는 설명 방식'이 하나씩 있다 (5가지 중 무작위).
  - 그 방식으로 설명을 들으면 개념을 이해한다 → 이후 정답 확률 90%
  - 이해하기 전에는 문제 난이도에 따라 찍어서 맞힘 (레벨3 25%, 레벨2 35%, 레벨1 50%)
A 그룹: 틀리면 난이도를 한 단계 낮추고, 설명은 늘 '정의·공식형'
B 그룹: 우리 코치(coach.decide) 그대로. 난이도는 레벨2 유지

숙달 = 같은 개념 3문제 연속 정답 (계획서 기준). 최대 20문제.
숙달한 뒤 '레벨3 확인 문제' 10개로 진짜 이해했는지 본다.
실행: python eval/simulate_ab.py
"""
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import coach
from db.database import add_attempt, add_explanation

SCHEMA = ROOT / "db" / "schema.sql"
GUESS = {3: 0.25, 2: 0.35, 1: 0.50}   # 이해하기 전, 레벨별로 맞힐 확률
UNDERSTOOD = 0.90                     # 이해한 뒤 맞힐 확률
MAX_Q = 20
N = 300                               # 그룹마다 가상 학습자 수


def run_learner(group, fit_style, rng):
    """가상 학습자 한 명이 '힙'을 공부한다. 결과를 dict로 돌려준다."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    conn.execute("INSERT INTO learners (id, name) VALUES (1, '가상')")

    understood = False
    level = 2
    streak = 0
    for n in range(1, MAX_Q + 1):
        p = UNDERSTOOD if understood else GUESS[level]
        correct = rng.random() < p
        add_attempt(conn, 1, {"id": f"q{n}", "concept": "힙"}, 0, correct)

        if correct:
            streak += 1
            if streak == 3:                          # 숙달
                check = sum(rng.random() < (UNDERSTOOD if understood else GUESS[3])
                            for _ in range(10))
                return {"mastered": True, "questions": n, "understood": understood,
                        "check": check / 10}
            continue

        streak = 0
        if group == "A":
            level = max(1, level - 1)                # 난이도만 낮춤
            style = "정의·공식형"
        else:
            d = coach.decide(conn, 1, "힙")          # 우리 코치의 판단
            style = d["style"]
            if d["action"] != "prereq":
                add_explanation(conn, 1, "힙", style)
        if style == fit_style:
            understood = True

    return {"mastered": False, "questions": MAX_Q, "understood": understood, "check": None}


def summarize(results):
    m = [r for r in results if r["mastered"]]
    return {
        "숙달한 비율": f"{len(m) / len(results) * 100:.0f}%",
        "숙달까지 평균 문제 수": f"{sum(r['questions'] for r in m) / len(m):.1f}" if m else "-",
        "실제로 이해한 비율": f"{sum(r['understood'] for r in results) / len(results) * 100:.0f}%",
        "숙달 후 레벨3 확인 정답률": f"{sum(r['check'] for r in m) / len(m) * 100:.0f}%" if m else "-",
    }


if __name__ == "__main__":
    rng = random.Random(42)
    fits = [rng.choice(coach.STYLES) for _ in range(N)]   # 두 그룹에 같은 학생들을 넣는다
    table = {}
    for group in ("A", "B"):
        g_rng = random.Random(7)
        table[group] = summarize([run_learner(group, f, g_rng) for f in fits])

    names = {"A": "A: 난이도만 낮춤", "B": "B: 설명 방식 바꿈 (우리 코치)"}
    lines = ["| 지표 | " + " | ".join(names[g] for g in table) + " |", "|---|---|---|"]
    for key in table["A"]:
        lines.append(f"| {key} | {table['A'][key]} | {table['B'][key]} |")
    report = "\n".join(lines)
    print(f"가상 학습자 {N}명씩, 개념 '힙', 최대 {MAX_Q}문제\n")
    print(report)

    out = ROOT / "eval" / "results.md"
    out.write_text(f"# 평가 2 결과 (가상 학습자 시뮬레이션)\n\n가상 학습자 {N}명씩, 개념 '힙', 최대 {MAX_Q}문제, seed 고정\n\n"
                   + report + "\n\n가정: 학생마다 이해가 되는 설명 방식이 하나씩 있다. "
                   "실제 학생 결과가 아니라, 이 가정에서 코치 규칙이 의도대로 동작하는지 보는 시뮬레이션이다.\n",
                   encoding="utf-8")
    print(f"\n결과를 {out.relative_to(ROOT)}에 저장했어요.")