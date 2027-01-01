"""학습 코치 에이전트 - API 서버

React 화면 같은 프론트엔드가 HTTP로 코치를 쓸 수 있게 해 주는 창구.
판단은 coach.py, 기록은 db/database.py, 설명은 Claude가 맡는다.

실행: uvicorn api:app --reload
문서: http://127.0.0.1:8000/docs
"""
import random
from typing import Optional

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import coach
from db.database import (get_conn, get_or_create_learner, add_attempt, add_explanation,
                         concept_summary, last_style, mark_helped,
                         recent_wrongs, style_stats,
                         save_goal, get_goal, today_count,
                         learner_exists, correct_streak)
from quiz import QUESTIONS, MARKS, explain_with_claude

app = FastAPI(title="학습 코치 에이전트 API")

# React 개발 서버(Vite 5173, CRA 3000)에서 이 API를 부를 수 있게 허용
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

QUESTION_BY_ID = {q["id"]: q for q in QUESTIONS}
client = anthropic.Anthropic()
MASTERY = 3   # 같은 개념을 이만큼 연속으로 맞히면 '숙달'


def check_learner(conn, learner_id):
    """없는 학습자 번호면 404로 거절한다. (DB를 지웠거나 다른 컴퓨터에서 접속한 경우)"""
    if not learner_exists(conn, learner_id):
        raise HTTPException(404, "등록되지 않은 학습자예요. 이름을 다시 입력해 주세요.")


def public_question(q):
    """학생에게 보여 줄 문제. 정답·해설·착각 정보는 빼고 보낸다."""
    return {"id": q["id"], "concept": q["concept"], "level": q["level"],
            "question": q["question"], "choices": q["choices"]}


# ---------- 요청 모양 ----------

class LearnerIn(BaseModel):
    name: str


class AnswerIn(BaseModel):
    learner_id: int
    question_id: str
    chosen: int                    # 0~3
    target: Optional[str] = None   # 학생이 처음 고른 목표 개념 (없으면 전체)
    
    

class GoalIn(BaseModel):
    text: str
    exam_date: str                 # "2027-01-15" 모양
    daily_target: int = 10
    focus_concepts: list[str] = []


# ---------- 창구(엔드포인트) ----------

@app.get("/concepts")
def list_concepts():
    """공부할 수 있는 개념 목록"""
    return sorted({q["concept"] for q in QUESTIONS})


@app.post("/learners")
def create_learner(body: LearnerIn):
    """이름으로 학습자를 찾거나 새로 등록하고 id를 돌려준다."""
    conn = get_conn()
    try:
        return {"learner_id": get_or_create_learner(conn, body.name), "name": body.name}
    finally:
        conn.close()


@app.get("/question")
def get_question(concept: Optional[str] = None, exclude: str = ""):
    """문제 하나를 낸다. exclude에 이미 낸 문제 id를 쉼표로 넘기면 그 문제는 피한다."""
    pool = [q for q in QUESTIONS if concept is None or q["concept"] == concept]
    if not pool:
        raise HTTPException(404, f"'{concept}' 개념의 문제가 없어요.")
    seen = set(filter(None, exclude.split(",")))
    fresh = [q for q in pool if q["id"] not in seen]
    if not fresh:
        # 이 개념 문제를 다 냈으면 처음부터 다시. 단, 방금 낸 문제는 바로 또 내지 않는다
        last = exclude.split(",")[-1]
        fresh = [q for q in pool if q["id"] != last] or pool
    return public_question(random.choice(fresh))


@app.post("/answer")
def submit_answer(body: AnswerIn):
    """답을 채점하고 기록한다. 틀리면 코치가 판단하고 Claude가 설명한다.
    응답의 next_concept로 다음 문제를 요청하면 된다."""
    q = QUESTION_BY_ID.get(body.question_id)
    if q is None:
        raise HTTPException(404, "없는 문제예요.")
    if not 0 <= body.chosen < len(q["choices"]):
        raise HTTPException(400, "chosen은 0~3 사이여야 해요.")

    conn = get_conn()
    try:
        check_learner(conn, body.learner_id)
        concept = q["concept"]
        correct = body.chosen == q["answer"]
        add_attempt(conn, body.learner_id, q, body.chosen, correct,
                    last_style(conn, body.learner_id, concept))
        mark_helped(conn, body.learner_id, concept, correct)

        result = {"correct": correct,
                  "answer": q["answer"],
                  "answer_mark": MARKS[q["answer"]]}

        if correct:
            # 선수 개념을 맞혔으면 목표 개념으로 돌아간다
            back = body.target is not None and concept != body.target
            streak = correct_streak(conn, body.learner_id, concept)
            result["next_concept"] = body.target
            result["mastered"] = streak >= MASTERY
            if back:
                result["message"] = f"선수 개념 '{concept}'를 맞혔으니 다시 '{body.target}'(으)로 돌아갈게요."
            elif streak == MASTERY:
                result["message"] = f"'{concept}' {MASTERY}문제 연속 정답! 숙달했어요 🎉 다른 개념도 도전해 보세요."
            else:
                result["message"] = "정답이에요!"
            return result

        decision = coach.decide(
            conn, body.learner_id, concept,
            chooser=lambda cands: coach.choose_style_with_claude(
                client, conn, body.learner_id, q, body.chosen, cands))
        try:
            explanation = explain_with_claude(client, q, body.chosen, decision["style"])
            add_explanation(conn, body.learner_id, concept, decision["style"])
        except anthropic.APIError:
            explanation = q["explanation"]

        result.update({
            "action": decision["action"],          # same / switch / prereq
            "style": decision["style"],
            "reason": decision["reason"],
            "why": decision.get("why", ""),
            "explanation": explanation,
            "next_concept": decision["concept"],
        })
        return result
    finally:
        conn.close()


@app.get("/learners/{learner_id}/summary")
def learner_summary(learner_id: int):
    """개념별로 몇 문제 풀고 몇 개 맞혔는지"""
    conn = get_conn()
    try:
        return [{"concept": c, "total": t, "correct": r or 0}
                for c, t, r in concept_summary(conn, learner_id)]
    finally:
        conn.close()
        


@app.get("/learners/{learner_id}/dashboard")
def learner_dashboard(learner_id: int):
    """학습 기록 화면에 필요한 것을 한 번에 돌려준다.
    ① 전체 요약 ② 개념별 정답률 ③ 최근 오답 ④ 설명 방식별 효과"""
    conn = get_conn()
    try:
        check_learner(conn, learner_id)
        # ② 개념별 정답률 (+ 최근 3문제 연속 정답이면 숙달)
        concepts = []
        for c, t, r in concept_summary(conn, learner_id):
            r = r or 0
            concepts.append({"concept": c, "total": t, "correct": r,
                             "accuracy": round(r / t * 100),
                             "mastered": correct_streak(conn, learner_id, c) >= MASTERY})

        # ① 전체 요약
        total = sum(c["total"] for c in concepts)
        correct = sum(c["correct"] for c in concepts)

        # ③ 최근 오답 (문제 글과 정답은 서버의 문제은행에서 찾아 붙인다)
        wrongs = []
        for qid, concept, chosen, created_at in recent_wrongs(conn, learner_id):
            q = QUESTION_BY_ID.get(qid)
            if q is None:
                continue
            wrongs.append({"question_id": qid, "concept": concept,
                           "question": q["question"],
                           "my_answer": q["choices"][chosen],
                           "answer": q["choices"][q["answer"]],
                           "created_at": created_at})

        # ④ 설명 방식별 효과: 그 설명을 받고 다음 문제를 맞힌 비율
        styles = []
        for style, used, helped in style_stats(conn, learner_id):
            helped = helped or 0
            styles.append({"style": style, "used": used, "helped": helped,
                           "rate": round(helped / used * 100)})
        styles.sort(key=lambda s: (-s["rate"], -s["used"]))

        return {"total": total, "correct": correct,
                "rate": round(correct / total * 100) if total else 0,
                "concepts": concepts, "recent_wrong": wrongs, "styles": styles}
    finally:
        conn.close()
        


@app.get("/learners/{learner_id}/goal")
def read_goal(learner_id: int):
    """저장된 목표와 오늘 푼 문제 수. 목표가 없으면 goal은 null."""
    conn = get_conn()
    try:
        check_learner(conn, learner_id)
        return {"goal": get_goal(conn, learner_id),
                "today_count": today_count(conn, learner_id)}
    finally:
        conn.close()


@app.put("/learners/{learner_id}/goal")
def write_goal(learner_id: int, body: GoalIn):
    """목표를 저장한다 (있으면 덮어쓴다)."""
    if body.daily_target < 1:
        raise HTTPException(400, "하루 목표는 1문제 이상이어야 해요.")
    known = {q["concept"] for q in QUESTIONS}
    unknown = [c for c in body.focus_concepts if c not in known]
    if unknown:
        raise HTTPException(400, f"없는 개념이에요: {', '.join(unknown)}")
    conn = get_conn()
    try:
        check_learner(conn, learner_id)
        save_goal(conn, learner_id, body.text, body.exam_date,
                  body.daily_target, body.focus_concepts)
        return {"goal": get_goal(conn, learner_id),
                "today_count": today_count(conn, learner_id)}
    finally:
        conn.close()