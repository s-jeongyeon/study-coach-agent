# 학습 코치 에이전트 (Study Coach Agent)

학습 목표와 최근 오답을 기억하고, 같은 개념을 다시 틀리면 **난이도를 낮추는 대신 설명 방식을 바꿔 주는** 학습 코치 에이전트입니다.
이 저장소에는 학습 기록 DB와 Python 코드, 그리고 학습 기록을 Claude에 연결하는 **MCP 서버**가 들어 있습니다.

- 프론트엔드(React): [study-coach-web](https://github.com/s-jeongyeon/study-coach-web)
- 개발 기간: 2026.12 ~ 진행 중

## 왜 만들었나

AI 동아리에서 AI 코딩 도구로 학습 앱을 만들었을 때, 연동 오류가 생겨도 AI가 생성한 코드의 동작을 제가 정확히 설명할 수 없었습니다.
그래서 이 프로젝트는 **계획서, DB 구조, 화면 구성을 먼저 직접 설계한 뒤** 구현하고, AI가 만든 코드는 이해하고 확인한 뒤에만 반영하는 방식으로 진행하고 있습니다.

## 구조

```mermaid
flowchart LR
    U[사용자] -->|질문| C[Claude Desktop]
    C -->|도구 호출 MCP| S[mcp_server.py]
    S -->|SELECT만 실행<br/>읽기 전용| D[(coach.sqlite<br/>학습 기록)]
    S -->|정답 칸 제거| Q[questions.json<br/>문제은행]
    S -->|조회 결과| C
    C -->|답변| U
```

| 폴더/파일 | 역할 |
|---|---|
| `data/` | 개념 목록(`concepts.json`), 문제은행(`questions.json`) |
| `db/schema.sql` | DB 설계: 학습자, 풀이 기록, 설명 기록, 개념별 상태 |
| `db/database.py` | 학습 기록 저장·조회 함수 |
| `coach.py` | 오답 기록을 보고 다음 설명 방식을 고르는 코치 로직 |
| `quiz.py` | 터미널에서 문제를 푸는 프로그램 |
| `mcp_server.py` | 학습 기록 DB를 Claude에 연결하는 MCP 서버 |

### DB 구조

| 테이블 | 저장하는 내용 |
|---|---|
| `learners` | 학습자와 학습 목표 |
| `attempts` | 문제를 풀 때마다 한 줄 (정답 여부, 직전에 받은 설명 방식) |
| `explanations` | 설명할 때마다 한 줄 (설명 방식, 다음 문제를 맞혔는지) |
| `concept_state` | 개념별 현재 상태 (연속 정답 수, 숙달 여부) |

## MCP 서버

Claude가 학습 기록을 직접 조회할 수 있도록 [MCP(Model Context Protocol)](https://modelcontextprotocol.io) 서버를 만들었습니다.
사용자가 "내가 제일 약한 개념이 뭐야?"라고 물으면, Claude가 필요한 도구를 스스로 골라 DB를 조회한 뒤 답합니다.

### 도구 목록

| 도구 | 하는 일 |
|---|---|
| `list_learners` | 등록된 학습자와 학습 목표 조회 |
| `list_concepts` | 문제은행의 개념 목록 조회 |
| `get_weak_concepts` | 정답률이 낮은 개념 순으로 조회 (연속 정답 수, 숙달 여부 포함) |
| `get_recent_mistakes` | 최근 틀린 문제를 문제 내용과 함께 조회 |
| `get_questions_by_concept` | 개념별 문제를 무작위로 가져오기 (정답 제외) |
| `get_style_effectiveness` | 설명 방식별로 다음 문제를 맞힌 비율 조회 |

### 설계에서 신경 쓴 점

- **읽기 전용 접근**: DB를 `mode=ro`로 열어, AI가 실수로라도 학습 기록을 바꾸거나 지울 수 없게 했습니다.
- **정답 비공개**: 문제를 보여 줄 때 정답 칸을 빼고 보내, AI가 정답을 먼저 알려 주지 않게 했습니다.
- **학습자별 조회**: 모든 조회는 학습자 이름으로 범위를 좁혀, 다른 학습자의 기록이 섞이지 않게 했습니다.

### 실행 방법

```bash
python -m venv .venv
.venv\Scripts\python -m pip install "mcp[cli]"

# 도구 테스트 (MCP Inspector)
npx @modelcontextprotocol/inspector .venv\Scripts\python mcp_server.py
```

Claude Desktop 설정 파일(`claude_desktop_config.json`)에 추가:

```json
{
  "mcpServers": {
    "study-coach": {
      "command": "<프로젝트 경로>\\.venv\\Scripts\\python.exe",
      "args": ["<프로젝트 경로>\\mcp_server.py"]
    }
  }
}
```

## 사용 예시

**질문: "정연이 제일 약한 개념이 뭐야?"**

![약한 개념 조회](docs/images/claude-weak-concept.png)

**질문: "내가 최근에 힙에서 틀린 문제 보여 주고, 비슷한 힙 문제 2개 내 줘. 정답은 말하지 마."**

![여러 도구를 이어서 사용](docs/images/claude-multi-tool.png)

## 검증

Claude가 MCP로 조회한 결과가 DB 원본과 같은지, DB를 직접 SQL로 조회해 대조했습니다.

| 항목 | Claude 답변 (MCP 경유) | DB 직접 조회 | 결과 |
|---|---|---|---|
| 가장 약한 개념 | 힙 | 힙 | 일치 |
| 푼 문제 수 | 28 | 28 | 일치 |
| 맞힌 문제 수 | 8 | 8 | 일치 |
| 정답률 | 28.6% | 8 ÷ 28 = 28.6% | 일치 |

전체 기록에는 다른 학습자(테스트용)의 풀이도 있었지만, MCP 서버는 요청한 학습자의 기록만 골라 조회한 것을 확인했습니다.

![DB 직접 조회 결과](docs/images/db-verify.png)

## 앞으로 할 일

- [ ] React 화면과 Python 서버 연결
- [ ] 화면에서 AI 설명 기능 연결
- [ ] 설명 방식별 효과(`get_style_effectiveness`)를 대시보드로 시각화
