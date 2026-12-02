"""원문과 공식 문서를 대조한 수업 설계. 인용 존재와 내용 타당성을 구별한다.

기술 설명·목표·실습·평가는 검토한 설계서에서 함께 가져온다. 생성 모델이
문장 하나를 인용하고 무관한 주장·합격선·과제를 덧붙이는 경로를 사용하지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path


def load_plans(cfg: dict) -> dict | None:
    name = cfg.get("materials", {}).get("verified_plan_path")
    if not name:
        return None
    path = Path(name)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    return json.loads(path.read_text(encoding="utf-8"))


def validate_plan(plan: dict, sources: dict) -> list[str]:
    errors = []
    goals = {g["id"]: g for g in plan.get("goals", [])}
    if not goals or any(not g.get("text") or not g.get("criterion") for g in goals.values()):
        errors.append("학습 목표와 관찰 가능한 통과 기준 누락")
    covered = {g for lab in plan.get("labs", []) for g in lab.get("goal_ids", [])}
    if set(goals) != covered:
        errors.append("목표와 실습의 대응 누락 또는 존재하지 않는 목표")
    for concept in plan.get("concepts", []):
        refs = concept.get("sources", [])
        if not refs or any(s not in sources or not sources[s].get("checked_on") for s in refs):
            errors.append("개념의 대조한 출처 누락")
        if any(sources.get(s, {}).get("kind") in {"feedback", "historical_lesson"} for s in refs):
            errors.append("수요·과거 교재를 기술 설명의 정답 근거로 사용")
    for lab in plan.get("labs", []):
        if not lab.get("source_ids") or any(s not in sources for s in lab["source_ids"]):
            errors.append("실습의 대조한 출처 누락")
        if not lab.get("steps") or any(not lab.get(k) for k in ("expected", "check", "troubleshooting")):
            errors.append("실습·기대 결과·확인·실패 점검 누락")
    return errors


def reviewed_body(cfg: dict, snap, item: dict) -> tuple[dict | None, str]:
    data = load_plans(cfg)
    if data is None:
        return None, "검토 설계 미설정"
    key = item.get("source")
    if not key and item.get("title", "").startswith("GraphRAG") and any("FB-12" in x for x in item.get("changes", [])):
        key = "feedback:GraphRAG"
    plan = data["lessons"].get(key)
    if plan is None:
        return None, "대조한 학습 설계·기술 근거 없음"
    errors = validate_plan(plan, data["sources"])
    if errors:
        raise ValueError("; ".join(errors))

    def citation(source_id):
        s = data["sources"][source_id]
        return f"[{s['title']}]({s['url']})" if s.get("url") else s["title"]

    goals = [{"goal": g["text"], "criterion": g["criterion"], "from_change": None} for g in plan["goals"]]
    concepts = [{**c, "explanation": c["explanation"] + "\n\n근거: " + " · ".join(citation(x) for x in c["sources"])} for c in plan["concepts"]]
    labs = [{**lab, "title": lab["title"] + " (목표 " + ", ".join(lab["goal_ids"]) + ")", "code": ""} for lab in plan["labs"]]
    activities = [
        " · ".join(plan["preparation"]),
        " · ".join(c["title"] for c in concepts),
        labs[0]["title"] + "의 정상·실패 결과를 먼저 대조한다.",
        " · ".join(lab["title"] for lab in labs),
        "목표별 제출 증거와 실패·미실행 범위를 대조한다.",
    ]
    schedule = cfg["materials"]["schedule"]
    if len(schedule) != len(activities):
        raise ValueError("검토 설계의 수업 단계와 설정 시간표가 다름")
    source = snap.session(item.get("source") or "")
    purpose = f"{key}: {plan['basis']}"
    if source and source.get("notion_url"):
        purpose = f"[{key}]({source['notion_url']}): {plan['basis']}"
    why = (plan["decision"] + "\n\n편성·수요 근거: " + purpose
           + "\n\n기술 설명은 아래 공식 출처로 별도 대조했다. 과거 교재·피드백을 기술 정답으로 간주하지 않는다."
           + "\n\n설계 기준: " + citation("design") + " · " + citation("objectives")
           + "\n\n검토일: " + data["checked_on"] + ". 실제 코드 실행·교육 효과 실험과는 구별한다.")
    return {
        "why": why, "goals": goals, "preparation": plan["preparation"],
        "concepts": concepts, "labs": labs,
        "parts": [{**part, "activity": activity} for part, activity in zip(schedule, activities)],
        "assignment": "각 목표의 통과 기준을 관찰할 수 있는 실습 기록과 해석을 제출한다. 실패·미실행을 성공으로 표시하지 않는다.",
        "submission": [f"{g['id']}: {g['text']}에 대한 결과와 근거" for g in plan["goals"]],
        "pass_criteria": [f"{g['id']}: {g['criterion']}" for g in plan["goals"]],
    }, "원문·공식문서 대조 재작성(목표·실습·평가 연결 확인)"
