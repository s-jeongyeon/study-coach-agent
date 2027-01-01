from mcp_server import _questions, _hide_answer

questions = _questions()
leaked = 0
for q in questions:
    sent = _hide_answer(q)
    if "answer" in sent or "explanation" in sent or "wrong_reasons" in sent:
        leaked += 1
print(f"{len(questions)}문제 중 정답을 알 수 있는 문제: {leaked}개")
