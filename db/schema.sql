-- 학습 코치 에이전트 DB 구조
-- learners: 학습자와 목표
CREATE TABLE IF NOT EXISTS learners (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    goal        TEXT,
    created_at  TEXT DEFAULT (datetime('now', 'localtime'))
);

-- attempts: 문제 하나를 풀 때마다 한 줄 (가장 중요한 기록)
CREATE TABLE IF NOT EXISTS attempts (
    id           INTEGER PRIMARY KEY,
    learner_id   INTEGER NOT NULL REFERENCES learners(id),
    question_id  TEXT NOT NULL,
    concept      TEXT NOT NULL,
    chosen       INTEGER NOT NULL,
    is_correct   INTEGER NOT NULL,          -- 1 = 정답, 0 = 오답
    style_used   TEXT,                      -- 직전에 받은 설명 방식 (첫 풀이면 NULL)
    created_at   TEXT DEFAULT (datetime('now', 'localtime'))
);

-- explanations: 설명을 할 때마다 한 줄
CREATE TABLE IF NOT EXISTS explanations (
    id          INTEGER PRIMARY KEY,
    learner_id  INTEGER NOT NULL REFERENCES learners(id),
    concept     TEXT NOT NULL,
    style       TEXT NOT NULL,              -- 정의·공식형, 비유형, 단계별 예제형, 그림·표형, 오개념 교정형
    helped      INTEGER,                    -- 다음 문제를 맞혔으면 1, 틀렸으면 0, 아직 모르면 NULL
    created_at  TEXT DEFAULT (datetime('now', 'localtime'))
);

-- concept_state: 개념별 현재 상태 (빠르게 판단하기 위한 성적표)
CREATE TABLE IF NOT EXISTS concept_state (
    learner_id  INTEGER NOT NULL REFERENCES learners(id),
    concept     TEXT NOT NULL,
    level       INTEGER DEFAULT 1,
    streak      INTEGER DEFAULT 0,          -- 연속 정답 수
    mastered    INTEGER DEFAULT 0,          -- 숙달하면 1
    PRIMARY KEY (learner_id, concept)
);


-- goals: 학습자의 목표 (학생 한 명당 한 줄)
CREATE TABLE IF NOT EXISTS goals (
    learner_id      INTEGER PRIMARY KEY REFERENCES learners(id),
    text            TEXT NOT NULL,          -- 예: 자료구조 기말 대비
    exam_date       TEXT NOT NULL,          -- 예: 2027-01-15
    daily_target    INTEGER DEFAULT 10,     -- 하루에 풀 문제 수
    focus_concepts  TEXT DEFAULT '[]',      -- 집중할 개념 목록 (JSON 글자로 저장)
    updated_at      TEXT DEFAULT (datetime('now', 'localtime'))
);