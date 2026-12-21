"""학습 코치 에이전트 - 터미널 퀴즈

문제를 내고 채점한 뒤, 틀리면 Claude가 기준 해설과 학생의 착각을 바탕으로 다시 설명한다.
같은 개념을 최근 3번 중 2번 이상 틀리면 난이도 대신 설명 방식을 바꾸고,
설명 방식을 모두 써도 계속 틀리면 선수 개념으로 내려간다. 모든 기록은 SQLite에 저장된다.

실행: python quiz.py
"""
import json
import random
from pathlib import Path

import anthropic
from dotenv import load_dotenv

import coach
from db.database import (get_conn, get_or_create_learner, add_attempt, add_explanation,
                         concept_summary, last_style, mark_helped)

load_dotenv()
BASE = Path(__file__).parent
QUESTIONS = json.loads((BASE / "data" / "questions.json").read_text(encoding="utf-8"))
MARKS = ["①", "②", "③", "④"]
MODEL = "claude-haiku-5-5"

# 설명 방식마다 Claude에게 줄 구체적인 지시
STYLE_GUIDE = {
    "정의·공식형": "교과서처럼 정의와 규칙을 정확한 용어로 설명해.",
    "비유형": "일상생활의 사물이나 상황에 빗대어 쉽게 설명해. 비유를 하나만 골라 끝까지 써.",
    "단계별 예제형": "작은 예시를 하나 들고, 1단계, 2단계처럼 순서대로 직접 따라가며 설명해.",
    "그림·표형": "텍스트로 그린 간단한 트리나 표를 넣어서 구조가 눈에 보이게 설명해.",
    "오개념 교정형": "학생이 고른 오답이 왜 그럴듯해 보였는지부터 인정하고, 어디서 생각이 엇갈렸는지 바로잡아 줘.",
}


def explain_with_claude(client, question, chosen, style):
    """기준 해설과 학생의 착각을 Claude에게 주고, 정해진 방식으로 다시 설명하게 한다."""
    wrong_reason = question["wrong_reasons"].get(str(chosen), "")
    prompt = f"""학생이 아래 문제를 틀렸어. 기준 해설의 내용만 사용해서 '{style}' 방식으로 다시 설명해 줘.
'{style}' 방식이란: {STYLE_GUIDE[style]}

[문제] {question["question"]}
[보기] {" / ".join(f"{MARKS[i]} {c}" for i, c in enumerate(question["choices"]))}
[정답] {MARKS[question["answer"]]} {question["choices"][question["answer"]]}
[학생이 고른 답] {MARKS[chosen]} {question["choices"][chosen]}
[학생이 했을 착각] {wrong_reason}
[기준 해설] {question["explanation"]}

규칙:
- 기준 해설에 없는 새로운 사실을 지어내지 말 것
- 학생의 착각을 먼저 짚고, 왜 틀렸는지 알려 줄 것
- 한국어로, 6문장 이내로"""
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


def pick_question(concept, seen):
    """개념(None이면 전체)에서 이번 수업에 아직 안 낸 문제를 무작위로 고른다."""
    pool = [q for q in QUESTIONS if concept is None or q["concept"] == concept]
    fresh = [q for q in pool if q["id"] not in seen]
    return random.choice(fresh or pool)   # 다 냈으면 처음부터 다시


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


def choose_concept():
    concepts = sorted({q["concept"] for q in QUESTIONS})
    print("\n공부할 개념을 고르세요 (그냥 Enter = 전체 무작위)")
    for i, c in enumerate(concepts, 1):
        print(f"  {i}. {c}")
    sel = input("번호: ").strip()
    return concepts[int(sel) - 1] if sel.isdigit() and 1 <= int(sel) <= len(concepts) else None


def main():
    print("=== 학습 코치 에이전트 ===")
    client = anthropic.Anthropic()
    conn = get_conn()

    name = input("이름을 입력하세요: ").strip() or "학생"
    learner_id = get_or_create_learner(conn, name)

    target = choose_concept()     # 학생이 고른 목표 개념 (None = 전체)
    current = target              # 지금 문제를 낼 개념 (선수 개념으로 내려가면 바뀜)
    seen = set()

    while True:
        q = pick_question(current, seen)
        seen.add(q["id"])
        chosen = ask(q)
        if chosen is None:
            break

        concept = q["concept"]
        correct = chosen == q["answer"]
        add_attempt(conn, learner_id, q, chosen, correct, last_style(conn, learner_id, concept))
        mark_helped(conn, learner_id, concept, correct)   # 직전 설명이 도움이 됐는지 기록

        if correct:
            print("✅ 정답이에요!")
            if current is not None and current != target:
                print(f"🧭 선수 개념 '{current}'를 맞혔으니 다시 '{target}'(으)로 돌아갈게요.")
                current = target
            continue

        print(f"❌ 아쉬워요. 정답은 {MARKS[q['answer']]}번이에요.")
        decision = coach.decide(conn, learner_id, concept)
        print(f"🧭 코치 판단: {decision['reason']}")

        print(f"\n💬 선생님 설명 ({decision['style']}):")
        try:
            print(explain_with_claude(client, q, chosen, decision["style"]))
            add_explanation(conn, learner_id, concept, decision["style"])
        except anthropic.APIError as e:
            print(f"(Claude 연결 오류라서 기본 해설을 보여 줄게요: {e.__class__.__name__})")
            print(q["explanation"])

        current = decision["concept"]   # 같은 개념 한 문제 더, 또는 선수 개념으로

    print("\n📊 오늘까지의 기록")
    for c, total, right in concept_summary(conn, learner_id):
        print(f"  {c}: {total}문제 중 {right}개 정답")
    conn.close()


if __name__ == "__main__":
    main()