"""코치의 판단 규칙.

학생이 틀렸을 때 '같은 방식으로 다시 설명할지, 방식을 바꿀지, 선수 개념으로 내려갈지'는
코드 규칙(decide)이 정한다. 방식을 바꿀 때 '남은 방식 중 무엇으로 바꿀지'는
Claude가 학생의 착각과 지난 기록을 보고 고른다(choose_style_with_claude).
"""
import json
from pathlib import Path

from db.database import recent_wrong_count, used_styles, last_style, style_stats

BASE = Path(__file__).parent
CONCEPTS = {c["concept"]: c for c in
            json.loads((BASE / "data" / "concepts.json").read_text(encoding="utf-8"))}

# 설명 방식과, 각 방식으로 설명할 때 Claude에게 줄 구체적인 지시
STYLE_GUIDE = {
    "정의·공식형": "교과서처럼 정의와 규칙을 정확한 용어로 설명해.",
    "비유형": "일상생활의 사물이나 상황에 빗대어 쉽게 설명해. 비유를 하나만 골라 끝까지 써.",
    "단계별 예제형": "작은 예시를 하나 들고, 1단계, 2단계처럼 순서대로 직접 따라가며 설명해.",
    "그림·표형": "텍스트로 그린 간단한 트리나 표를 넣어서 구조가 눈에 보이게 설명해.",
    "오개념 교정형": "학생이 고른 오답이 왜 그럴듯해 보였는지부터 인정하고, 어디서 생각이 엇갈렸는지 바로잡아 줘.",
}
STYLES = list(STYLE_GUIDE)
DEFAULT_STYLE = STYLES[0]
REPEAT_WRONG = 2   # 최근 3번 중 이 횟수 이상 틀리면 '재오답'
MODEL = "claude-haiku-5-5"


def decide(conn, learner_id, concept, chooser=None):
    """틀린 직후에 다음 행동을 정해서 dict로 돌려준다.

    action:
      "same"    - 처음 틀림: 지금 방식 그대로 해설
      "switch"  - 재오답: 아직 안 써 본 방식으로 바꿔서 해설
      "prereq"  - 방식을 다 써도 계속 틀림: 선수 개념으로 내려감

    chooser: 남은 방식 후보 목록을 받아 (방식, 이유)를 돌려주는 함수.
             없으면 후보 중 첫 번째를 고른다. (테스트할 때는 없이 쓴다)
    """
    wrong = recent_wrong_count(conn, learner_id, concept)

    if wrong < REPEAT_WRONG:
        style = last_style(conn, learner_id, concept) or DEFAULT_STYLE
        return {"action": "same", "style": style, "concept": concept,
                "reason": f"최근 3번 중 {wrong}번 틀림 → 지금 방식({style})으로 설명"}

    unused = [s for s in STYLES if s not in used_styles(conn, learner_id, concept)]
    if unused:
        style, why = chooser(unused) if chooser else (unused[0], "")
        reason = f"최근 3번 중 {wrong}번 틀림 (재오답) → 설명 방식을 '{style}'(으)로 바꿈"
        return {"action": "switch", "style": style, "concept": concept,
                "candidates": unused, "reason": reason, "why": why}

    prereqs = CONCEPTS.get(concept, {}).get("prerequisites", [])
    if prereqs:
        return {"action": "prereq", "style": "오개념 교정형", "concept": prereqs[0],
                "reason": f"설명 방식 5가지를 모두 써도 계속 틀림 → 선수 개념 '{prereqs[0]}'부터 확인"}

    return {"action": "same", "style": "오개념 교정형", "concept": concept,
            "reason": "설명 방식을 모두 썼고 선수 개념도 없음 → 오개념 교정형으로 다시 설명"}


# ---------- Claude가 설명 방식을 고르는 부분 (도구 사용) ----------

SELECT_STYLE_TOOL = {
    "name": "select_style",
    "description": "학생에게 다음에 쓸 설명 방식을 하나 고른다.",
    "input_schema": {
        "type": "object",
        "properties": {
            "style": {"type": "string", "description": "고른 설명 방식 이름"},
            "reason": {"type": "string", "description": "이 방식을 고른 이유 (한국어 한 문장, 50자 이내)"},
        },
        "required": ["style", "reason"],
    },
}


def choose_style_with_claude(client, conn, learner_id, question, chosen, candidates):
    """남은 방식 후보 중 이 학생에게 맞을 방식을 Claude가 고르게 한다.
    Claude가 후보 밖의 방식을 고르거나 오류가 나면 첫 번째 후보를 쓴다.
    """
    concept = question["concept"]
    tried = [s for s in STYLES if s in used_styles(conn, learner_id, concept)]
    stats = style_stats(conn, learner_id)
    stats_text = "\n".join(f"- {s}: {n}번 사용, 그중 {h or 0}번은 다음 문제를 맞힘"
                           for s, n, h in stats) or "- 아직 기록 없음"
    options = "\n".join(f"- {s}: {STYLE_GUIDE[s]}" for s in candidates)

    prompt = f"""학생이 '{concept}' 개념을 최근에 여러 번 틀렸어. 설명 방식을 바꿔야 해.
아래 정보를 보고, [고를 수 있는 방식] 중에서 이 학생에게 가장 잘 맞을 방식 하나를 골라
select_style 도구로 알려 줘.

[방금 틀린 문제] {question["question"]}
[학생이 했을 착각] {question["wrong_reasons"].get(str(chosen), "")}
[이 개념에서 이미 써 본 방식] {", ".join(tried) or "없음"}
[이 학생에게 방식별로 효과가 있었던 기록]
{stats_text}

[고를 수 있는 방식]
{options}"""

    fallback = (candidates[0], "후보 중 첫 번째 방식을 사용")
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=2000,
            tools=[SELECT_STYLE_TOOL],
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as e:   # 연결 오류 등
        return candidates[0], f"(방식 선택 중 오류: {e.__class__.__name__}) " + fallback[1]

    for block in response.content:
        if block.type == "tool_use" and block.name == "select_style":
            style = block.input.get("style", "")
            if style in candidates:          # 후보 밖의 방식은 받아들이지 않는다
                return style, block.input.get("reason", "")
            return fallback[0], f"(Claude가 후보에 없는 '{style}'을 골라서) " + fallback[1]
    return fallback