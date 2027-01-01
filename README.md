# 학습 코치 에이전트 (Study Coach Agent)

학습 목표와 최근 오답을 기억하고, 같은 개념을 다시 틀리면 **난이도를 낮추는 대신 설명 방식을 바꿔 주는** LLM 학습 코치 에이전트입니다.

- 백엔드(이 저장소): Python, FastAPI, SQLite, Claude API (tool use), MCP 서버
- 프론트엔드: [study-coach-web](https://github.com/s-jeongyeon/study-coach-web) (React)
- 개발 기간: 2026.12 ~ 2027.01 (개인 프로젝트)

![문제 풀이 화면: 두 번째 오답에서 설명 방식을 바꾼 모습](docs/images/web-quiz-switch.png)

## 왜 만들었나

보통 학습 앱은 학생이 틀리면 더 쉬운 문제를 냅니다. 하지만 개념을 몰라서가 아니라 **설명이 자기한테 맞지 않아서** 틀리는 경우도 많습니다. 이럴 때는 쉬운 문제를 풀어도 같은 개념에서 또 막힙니다.
그래서 이 코치는 같은 개념의 재오답을 "설명이 맞지 않는다"는 신호로 보고, 난이도는 그대로 둔 채 설명 방식을 바꿉니다.

AI 동아리에서 AI 코딩 도구로 학습 앱을 만들었을 때, 연동 오류가 생겨도 AI가 생성한 코드의 동작을 제가 정확히 설명할 수 없었습니다.
그래서 이 프로젝트는 **Claude와 함께 계획과 DB 구조부터 정한 뒤** 코드를 만들고, 결과를 직접 실행해 확인하는 방식으로 혼자 진행했습니다.

## 코치가 판단하는 방법

| 상황 | 코치 행동 | 난이도 |
|---|---|---|
| 처음 틀림 | 지금 방식으로 다시 설명 | 유지 |
| 같은 개념 재오답 (최근 3번 중 2번 이상 틀림) | 아직 안 써 본 설명 방식으로 바꿈 | 유지 |
| 설명 방식 5가지를 모두 써도 틀림 | 선수 개념으로 내려감 (예: 힙 → 이진 트리) | 선수 개념 |
| 선수 개념을 맞힘 | 원래 개념으로 돌아감 | 유지 |
| 같은 개념 3문제 연속 정답 | 숙달로 표시 | - |

설명 방식 5가지: 정의·공식형, 비유형, 단계별 예제형, 그림·표형, 오개념 교정형

### 판단은 코드, 선택과 문장은 LLM

```mermaid
flowchart TD
    A[학생이 틀림] --> B{최근 3번 중<br/>2번 이상 틀림?}
    B -- 아니오 --> S[같은 방식으로 설명]
    B -- 예 --> C{안 써 본 방식<br/>남아 있음?}
    C -- 예 --> D[코드가 후보 목록을 만듦]
    D --> E[Claude가 select_style 도구로<br/>후보 중 하나와 이유를 고름]
    E --> F{후보 안의 방식?}
    F -- 예 --> G[그 방식으로 Claude가 설명]
    F -- 아니오/오류 --> H[첫 번째 후보로 대체]
    H --> G
    C -- 아니오 --> P[선수 개념으로 이동]
```

- **재오답인지, 방식을 바꿀지, 선수 개념으로 갈지**는 `coach.py`의 코드 규칙이 정합니다. 같은 상황에서 결과가 매번 달라지면 안 되는 판단이기 때문입니다.
- **남은 방식 중 무엇을 쓸지**는 Claude가 학생이 고른 오답의 착각과 지난 기록(방식별 효과)을 보고 tool use로 고릅니다. 후보 밖의 방식을 고르거나 연결 오류가 나면 첫 번째 후보로 대체합니다.
- **설명 문장**은 Claude가 만들지만, 정답과 기준 해설은 문제은행에서 가져오고 Claude는 그 내용을 지정된 방식으로 바꿔 말하게만 했습니다. API 오류가 나면 기준 해설을 그대로 보여 줍니다.

## 전체 구조

```mermaid
flowchart LR
    W[React 화면<br/>study-coach-web] -->|/api 요청| F[FastAPI 서버<br/>api.py]
    F --> K[코치 규칙<br/>coach.py]
    K -->|방식 선택·설명 생성| L[Claude API]
    F <--> D[(SQLite<br/>coach.sqlite)]
    F --> Q[문제은행<br/>questions.json]
    M[Claude Desktop] -->|MCP 도구 호출| S[mcp_server.py] -->|읽기 전용| D
```

| 폴더/파일 | 역할 |
|---|---|
| `data/` | 개념 10개와 선수 개념(`concepts.json`), 문제 40개(`questions.json`) |
| `db/schema.sql` | DB 설계: 학습자, 풀이 기록, 설명 기록, 학습 목표 |
| `db/database.py` | 학습 기록 저장·조회 함수 |
| `coach.py` | 코치 판단 규칙, Claude가 설명 방식을 고르는 도구(tool use) |
| `quiz.py` | Claude 설명 생성, 터미널에서 문제를 푸는 프로그램 |
| `api.py` | React 화면이 쓰는 FastAPI 서버 |
| `mcp_server.py` | 학습 기록 DB를 Claude Desktop에 연결하는 MCP 서버 |
| `eval/` | 평가 스크립트와 결과 |
| `check_leak.py` | AI에게 보내는 문제에 정답을 알 수 있는 정보가 있는지 검사 |
| `test_coach.py` | 코치 판단 순서 테스트 |

### API

| 창구 | 하는 일 |
|---|---|
| `GET /concepts` | 개념 목록 |
| `POST /learners` | 이름으로 학습자 등록 |
| `GET /question` | 문제 하나 (정답 제외) |
| `POST /answer` | 채점 → 틀리면 코치 판단과 Claude 설명 |
| `GET /learners/{id}/dashboard` | 학습 리포트 (정답률, 숙달·복습 개념, 설명 방식별 효과, 최근 오답) |
| `GET`·`PUT /learners/{id}/goal` | 학습 목표 조회·저장, 오늘 푼 문제 수 |

### DB 구조

| 테이블 | 저장하는 내용 |
|---|---|
| `learners` | 학습자 |
| `attempts` | 문제를 풀 때마다 한 줄 (정답 여부, 직전에 받은 설명 방식) |
| `explanations` | 설명할 때마다 한 줄 (설명 방식, 다음 문제를 맞혔는지 `helped`) |
| `goals` | 학습 목표, 시험 날짜, 하루 목표, 집중 개념 |

## 화면

| 학습 기록 | 학습 목표 |
|---|---|
| ![학습 기록](docs/images/web-dashboard.png) | ![학습 목표](docs/images/web-goals.png) |

학습 기록 화면의 **"나에게 잘 맞는 설명 방식"**은 그 방식으로 설명을 들은 뒤 같은 개념의 다음 문제를 맞힌 비율입니다.

## 평가

### 평가 1. 코치 규칙이 계획대로 동작하는가

처음 틀림, 재오답, 방식 소진, 선수 개념 이동, 다른 학생·다른 개념 기록 분리, Claude가 후보 밖을 고르거나 연결이 끊긴 경우 등 **시나리오 20개를 자동 테스트**했습니다. (Claude API 없이 실행)

- 결과: **20개 중 20개 통과**
- 재오답 기준을 일부러 바꿔 보면 4개가 실패로 잡히는 것도 확인했습니다.

```bash
python eval/test_rules.py
```

### 평가 2. 설명 방식 전환이 난이도 낮추기보다 나은가 (시뮬레이션)

가상 학습자 300명을 두 그룹에 똑같이 넣고 비교했습니다. A는 틀리면 난이도만 낮추고, B는 이 코치의 규칙을 그대로 씁니다.

| 지표 | A: 난이도만 낮춤 | B: 설명 방식 바꿈 |
|---|---|---|
| 숙달한 비율 | 83% | 100% |
| 숙달까지 평균 문제 수 | 8.2 | 7.2 |
| 실제로 이해한 비율 | 22% | 82% |
| 숙달 후 어려운 문제(레벨3) 정답률 | 44% | 77% |

A는 쉬운 문제를 맞혀 숙달처럼 보였지만, 어려운 문제에서는 정답률이 44%에 그쳤습니다.

> **한계:** 실제 학생 실험이 아니라 "학생마다 이해가 되는 설명 방식이 하나씩 있다"는 가정 아래의 시뮬레이션입니다. 이 가정에서 코치 규칙이 의도대로 동작하는지를 보여 줄 뿐이고, 실제 효과는 사용자 테스트로 확인해야 합니다.

```bash
python eval/simulate_ab.py
```

## 점검하며 고친 점

- **가린 정답을 알아낼 수 있던 문제:** MCP 서버가 정답은 빼고 보냈지만 오답별 이유(`wrong_reasons`)를 함께 보내, 40문제 모두 정답을 알 수 있었습니다. 보내도 되는 항목만 정하는 방식(`PUBLIC_KEYS`)으로 바꾸고, `check_leak.py`로 40개에서 0개가 된 것을 확인했습니다.
- **없는 학습자 번호로 기록이 저장되던 문제:** DB를 새로 만들면 브라우저에 남은 옛 학습자 번호로도 채점이 되었습니다. 서버에서 학습자를 확인해 404로 거절하고, 화면은 이름을 다시 받도록 고쳤습니다.

## 실행 방법

```bash
# 1. 설치
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. API 키: .env.example을 복사해 .env를 만들고 키를 넣기 (.env는 GitHub에 올리지 않음)

# 3. 서버 실행 → http://127.0.0.1:8000/docs
uvicorn api:app --reload
```

화면은 [study-coach-web](https://github.com/s-jeongyeon/study-coach-web)에서 `npm install` → `npm run dev` 후 http://localhost:5173 으로 접속합니다.

## MCP 서버

Claude가 학습 기록을 직접 조회할 수 있도록 [MCP(Model Context Protocol)](https://modelcontextprotocol.io) 서버를 만들었습니다.
사용자가 "내가 제일 약한 개념이 뭐야?"라고 물으면, Claude가 필요한 도구를 스스로 골라 DB를 조회한 뒤 답합니다.

| 도구 | 하는 일 |
|---|---|
| `list_learners` | 등록된 학습자와 학습 목표 조회 |
| `list_concepts` | 문제은행의 개념 목록 조회 |
| `get_weak_concepts` | 정답률이 낮은 개념 순으로 조회 |
| `get_recent_mistakes` | 최근 틀린 문제를 문제 내용과 함께 조회 |
| `get_questions_by_concept` | 개념별 문제를 무작위로 가져오기 (정답 제외) |
| `get_style_effectiveness` | 설명 방식별로 다음 문제를 맞힌 비율 조회 |

- **읽기 전용 접근:** DB를 `mode=ro`로 열어, AI가 실수로라도 학습 기록을 바꾸거나 지울 수 없게 했습니다.
- **필요한 정보만 전달:** 보내도 되는 항목(`PUBLIC_KEYS`)만 보내, AI가 정답을 미리 알 수 없게 했습니다.
- **학습자별 조회:** 모든 조회는 학습자 이름으로 범위를 좁혀, 다른 학습자의 기록이 섞이지 않게 했습니다.

```bash
pip install "mcp[cli]"
npx @modelcontextprotocol/inspector .venv\Scripts\python mcp_server.py   # 도구 테스트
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

**질문: "정연이 제일 약한 개념이 뭐야?"**

![약한 개념 조회](docs/images/claude-weak-concept.png)

**질문: "내가 최근에 힙에서 틀린 문제 보여 주고, 비슷한 힙 문제 2개 내 줘. 정답은 말하지 마."**

![여러 도구를 이어서 사용](docs/images/claude-multi-tool.png)

Claude가 MCP로 조회한 결과(가장 약한 개념, 푼 문제 수, 맞힌 문제 수, 정답률)를 DB를 직접 SQL로 조회한 값과 대조해 모두 일치하는 것을 확인했습니다.

![DB 직접 조회 결과](docs/images/db-verify.png)

## 다음 단계

- 동아리원 3~5명의 실제 사용 테스트로 설명 방식 전환의 효과 확인
- 생성된 설명 30개를 체크리스트(내용이 맞는가, 요청한 방식대로 썼는가)로 채점
- 틀린 개념을 1일·3일·7일 뒤에 다시 내는 복습 일정
