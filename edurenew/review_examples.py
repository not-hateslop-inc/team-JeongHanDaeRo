"""사용자가 승인한 판단과 안내. 미응답 평가 라벨은 읽지 않는다."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "data/eval/reviewed_examples.json"


def reviewed_examples() -> list[dict]:
    if not PATH.exists():
        return []
    data = json.loads(PATH.read_text(encoding="utf-8"))
    return [e for e in data.get("examples", []) if e.get("action") in ("유지", "수정", "이전 버전 표시", "통합", "확인 필요")]


def guidance(source_ids: list[str]) -> list[str]:
    return [line for e in reviewed_examples() if e["edu_id"] in source_ids for line in e.get("guidance", [])]


def prompt_examples(scope: str = "d3") -> str:
    data = json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}
    if not data.get("prompt_examples_applied"):
        return ""
    # 최종 조치를 D3 점수로 바꾸지 않고, 비슷한 사례를 읽는 방법만 제공한다.
    examples = [{"context": e["review_context"], "human_action": e["action"], "follow_up": e["follow_up"]}
                for e in reviewed_examples() if e.get("prompt_scope", "d3") == scope]
    if not examples:
        return ""
    return "\n사용자가 승인한 판단 예시(정답 강제 아님, 현재 본문과 근거를 다시 확인):\n" + json.dumps(examples, ensure_ascii=False)
