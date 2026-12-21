"""코치의 판단 규칙.
학생이 틀렸을 때 '같은 방식으로 다시 설명할지, 방식을 바꿀지, 선수 개념으로 내려갈지'를 정한다.
판단은 코드가 하고, 설명 문장은 Claude가 만든다.
"""
import json
from pathlib import Path

from db.database import recent_wrong_count, used_styles, last_style

BASE = Path(__file__).parent
CONCEPTS = {c["concept"]: c for c in
            json.loads((BASE / "data" / "concepts.json").read_text(encoding="utf-8"))}

STYLES = ["정의·공식형", "비유형", "단계별 예제형", "그림·표형", "오개념 교정형"]
DEFAULT_STYLE = STYLES[0]
REPEAT_WRONG = 2   # 최근 3번 중 이 횟수 이상 틀리면 '재오답'


def decide(conn, learner_id, concept):
    """틀린 직후에 다음 행동을 정해서 dict로 돌려준다.

    action:
      "same"    - 처음 틀림: 지금 방식 그대로 해설
      "switch"  - 재오답: 아직 안 써 본 방식으로 바꿔서 해설
      "prereq"  - 방식을 다 써도 계속 틀림: 선수 개념으로 내려감
    """
    wrong = recent_wrong_count(conn, learner_id, concept)

    if wrong < REPEAT_WRONG:
        style = last_style(conn, learner_id, concept) or DEFAULT_STYLE
        return {"action": "same", "style": style, "concept": concept,
                "reason": f"최근 3번 중 {wrong}번 틀림 → 지금 방식({style})으로 설명"}

    unused = [s for s in STYLES if s not in used_styles(conn, learner_id, concept)]
    if unused:
        style = unused[0]
        return {"action": "switch", "style": style, "concept": concept, "candidates": unused,
                "reason": f"최근 3번 중 {wrong}번 틀림 (재오답) → 설명 방식을 '{style}'(으)로 바꿈"}

    prereqs = CONCEPTS.get(concept, {}).get("prerequisites", [])
    if prereqs:
        return {"action": "prereq", "style": "오개념 교정형", "concept": prereqs[0],
                "reason": f"설명 방식 5가지를 모두 써도 계속 틀림 → 선수 개념 '{prereqs[0]}'부터 확인"}

    return {"action": "same", "style": "오개념 교정형", "concept": concept,
            "reason": "설명 방식을 모두 썼고 선수 개념도 없음 → 오개념 교정형으로 다시 설명"}