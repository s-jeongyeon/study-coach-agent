"""학습 코치 에이전트 - 터미널 퀴즈

문제를 내고 채점한 뒤, 틀리면 Claude가 기준 해설과 학생의 착각을 바탕으로
다시 설명한다. 모든 풀이와 설명은 SQLite에 기록된다.

실행: python quiz.py
"""

import json
import random
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from db.database import (get_conn, get_or_create_learner, add_attempt,
                         add_explanation, concept_summary)

load_dotenv()
BASE = Path(__file__).parent
QUESTIONS = json.loads((BASE / "data" / "questions.json").read_text(encoding="utf-8"))
MARKS = ["①", "②", "③", "④"]
MODEL = "claude-haiku-5-5"
DEFAULT_STYLE = "정의·공식형"   # 처음 틀렸을 때 쓰는 기본 설명 방식


def explain_with_claude(client, question, chosen, style):
    """기준 해설과 학생의 착각을 Claude에게 주고, 정해진 방식으로 다시 설명하게 한다."""
    wrong_reason = question["wrong_reasons"].get(str(chosen), "")
    prompt = f"""학생이 아래 문제를 틀렸어. 기준 해설의 내용만 사용해서, '{style}' 방식으로 다시 설명해 줘.

[문제] {question["question"]}
[보기] {" / ".join(f"{MARKS[i]} {c}" for i, c in enumerate(question["choices"]))}
[정답] {MARKS[question["answer"]]} {question["choices"][question["answer"]]}
[학생이 고른 답] {MARKS[chosen]} {question["choices"][chosen]}
[학생이 했을 착각] {wrong_reason}
[기준 해설] {question["explanation"]}

규칙:
- 기준 해설에 없는 새로운 사실을 지어내지 말 것
- 학생의 착각을 먼저 짚고, 왜 틀렸는지 알려 줄 것
- 한국어로, 5문장 이내로"""
    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system="너는 대학생의 자료구조 공부를 돕는 친절한 과외 선생님이야.",
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    if not text.strip():
        print(f"[알림] Claude 답이 비었어요 (받은 내용: {[b.type for b in response.content]}, 멈춘 이유: {response.stop_reason})")
        return f"(기본 해설을 보여 줄게요)\n{question['explanation']}"
    return text


def pick_question(concept=None):
    """개념을 고르면 그 개념에서, 아니면 전체에서 문제 하나를 무작위로 고른다."""
    pool = [q for q in QUESTIONS if concept is None or q["concept"] == concept]
    return random.choice(pool)


def ask(question):
    """문제를 보여 주고 학생 답(0~3)을 받는다. q를 누르면 None."""
    print(f"\n[{question['concept']} · 레벨 {question['level']}] {question['question']}")
    for i, c in enumerate(question["choices"]):
        print(f"  {MARKS[i]} {c}")
    while True:
        ans = input("답 번호(1~4, 끝내려면 q): ").strip()
        if ans.lower() == "q":
            return None
        if ans in ("1", "2", "3", "4"):
            return int(ans) - 1        # 화면은 1~4, 코드 안에서는 0~3
        print("1, 2, 3, 4 중에서 골라 주세요.")


def main():
    print("=== 학습 코치 에이전트 ===")
    client = anthropic.Anthropic()
    conn = get_conn()

    name = input("이름을 입력하세요: ").strip() or "학생"
    learner_id = get_or_create_learner(conn, name)

    concepts = sorted({q["concept"] for q in QUESTIONS})
    print("\n공부할 개념을 고르세요 (그냥 Enter = 전체 무작위)")
    for i, c in enumerate(concepts, 1):
        print(f"  {i}. {c}")
    sel = input("번호: ").strip()
    concept = concepts[int(sel) - 1] if sel.isdigit() and 1 <= int(sel) <= len(concepts) else None

    while True:
        q = pick_question(concept)
        chosen = ask(q)
        if chosen is None:
            break
        correct = chosen == q["answer"]
        add_attempt(conn, learner_id, q, chosen, correct)

        if correct:
            print("✅ 정답이에요!")
        else:
            print(f"❌ 아쉬워요. 정답은 {MARKS[q['answer']]}번이에요.")
            print("\n💬 선생님 설명:")
            try:
                print(explain_with_claude(client, q, chosen, DEFAULT_STYLE))
                add_explanation(conn, learner_id, q["concept"], DEFAULT_STYLE)
            except anthropic.APIError as e:
                print(f"(Claude 연결 오류라서 기본 해설을 보여 줄게요: {e.__class__.__name__})")
                print(q["explanation"])

    print("\n📊 오늘까지의 기록")
    for c, total, right in concept_summary(conn, learner_id):
        print(f"  {c}: {total}문제 중 {right}개 정답")
    conn.close()


if __name__ == "__main__":
    main()