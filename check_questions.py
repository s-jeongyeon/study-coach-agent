"""문제은행(data/questions.json) 형식 검사 스크립트.
사용법: 터미널에서  python check_questions.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).parent
QUESTIONS = BASE / "data" / "questions.json"
CONCEPTS = BASE / "data" / "concepts.json"
REQUIRED = ["id", "concept", "level", "type", "question",
            "choices", "answer", "explanation", "wrong_reasons"]


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"[오류] {path.name} 을(를) 읽을 수 없어요: {e.lineno}번째 줄, {e.colno}번째 칸 근처")
        print("       쉼표(,)가 빠졌거나 괄호가 안 닫혔는지 확인하세요.")
        sys.exit(1)


def main():
    questions = load(QUESTIONS)
    concepts = {c["concept"] for c in load(CONCEPTS)}
    errors = []

    ids = Counter(q.get("id") for q in questions)
    for qid, n in ids.items():
        if n > 1:
            errors.append(f"id '{qid}' 가 {n}번 나와요. id는 문제마다 달라야 해요.")

    for i, q in enumerate(questions, start=1):
        name = q.get("id", f"{i}번째 문제")
        missing = [k for k in REQUIRED if k not in q]
        if missing:
            errors.append(f"{name}: 빠진 항목 {missing}")
            continue
        if q["concept"] not in concepts:
            errors.append(f"{name}: concept '{q['concept']}' 이(가) concepts.json에 없어요 (띄어쓰기 확인)")
        if q["level"] not in (1, 2, 3):
            errors.append(f"{name}: level은 1, 2, 3 중 하나여야 해요 (지금: {q['level']})")
        if len(q["choices"]) != 4:
            errors.append(f"{name}: 보기가 {len(q['choices'])}개예요. 4개여야 해요.")
        if len(set(q["choices"])) != len(q["choices"]):
            errors.append(f"{name}: 똑같은 보기가 있어요.")
        if not (isinstance(q["answer"], int) and 0 <= q["answer"] < len(q["choices"])):
            errors.append(f"{name}: answer는 0~{len(q['choices']) - 1} 사이 숫자여야 해요 (지금: {q['answer']})")
        else:
            expected = {str(k) for k in range(len(q["choices"]))} - {str(q["answer"])}
            got = set(q["wrong_reasons"].keys())
            if got != expected:
                errors.append(f"{name}: wrong_reasons 번호는 {sorted(expected)} 이어야 해요 (지금: {sorted(got)})")

    # 개념별 현황
    print("개념별 문제 수 (레벨 1 / 2 / 3)")
    for c in sorted(concepts):
        lv = Counter(q.get("level") for q in questions if q.get("concept") == c)
        total = sum(lv.values())
        mark = "" if total else "  ← 아직 없음"
        print(f"  {c:<12} {total:>2}문제  ({lv[1]} / {lv[2]} / {lv[3]}){mark}")
    print(f"\n전체 {len(questions)}문제")

    if errors:
        print(f"\n[오류 {len(errors)}개]")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    print("\n[통과] 형식 오류가 없어요.")


if __name__ == "__main__":
    main()