"""Claude API 연결 테스트"""
import os
from dotenv import load_dotenv
import anthropic

load_dotenv()  # .env 파일에서 API 키를 읽어 옴

if not os.getenv("ANTHROPIC_API_KEY"):
    print("[오류] .env 파일에서 ANTHROPIC_API_KEY를 찾을 수 없어요.")
    raise SystemExit(1)

client = anthropic.Anthropic()  # 키는 자동으로 가져옴

response = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=200,
    messages=[{"role": "user", "content": "힙(heap)을 중학생도 이해할 수 있게 한 문장으로 설명해 줘."}],
)

print("Claude의 답:")
print("".join(block.text for block in response.content if block.type == "text"))