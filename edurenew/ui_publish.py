"""담당자 화면의 명시적 발행 요청. 실행 당시 사본 설정을 사용한다."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from .notion_api import NotionError, notion_id
from .gcal import sync_sessions
from .notion_sink import publish_to_notion
from .publish import publish
from .notion_targets import publication_config
from .demo_mail import send_demo


def notion_destination(state: dict) -> dict[str, str]:
    if state.get("source") != "notion":
        raise NotionError("노션 사본으로 점검한 결과만 노션에 발행할 수 있습니다. 세션 데이터를 notion으로 선택하고 다시 점검하세요.")
    cfg = publication_config(state["cfg"].get("notion", {}))
    source = notion_id(cfg.get("sessions_db") or "")
    target = notion_id(cfg.get("target_db") or source)
    originals = {notion_id(x) for x in cfg.get("original_ids", [])}
    docs = notion_id(cfg["knowledge_db"]) if cfg.get("knowledge_db") else None
    if {source, target, docs} & originals:
        raise NotionError("해커톤 원본에는 발행할 수 없습니다. 사본 주소를 확인하세요.")
    result = {"기존 세션 판정": source, "승인한 교육 초안": target}
    if docs:
        result["교육·지식 문서 판정"] = docs
    return {label: f"https://www.notion.so/{value.replace('-', '')}" for label, value in result.items()}


def save_approved(state: dict, *, to_notion: bool, out_root: Path | None = None, client=None, calendar_client=None,
                  demo_session: str | None = None) -> dict:
    """로컬 결과를 보존한 뒤 사본에 발행. 실패 시 같은 승인 결과로 재시도한다."""
    if to_notion:
        notion_destination(state)
        cfg = state["cfg"]
        approval = state.get("approval", {})
        if state.get("user") not in cfg.get("approvers", ["김헤슬", "노헤슬"]) or approval.get("by") != state.get("user"):
            raise NotionError("승인 권한이 있는 사용자가 검토한 결과만 발행할 수 있습니다.")
        if not approval.get("approved"):
            raise NotionError("승인된 초안이 없어 노션에 발행하지 않았습니다.")
    out = publish(state, out_root)
    result = {"local_dir": str(out), "to_notion": to_notion, "notion": None, "error": None}
    if to_notion:
        write_cfg = copy.deepcopy(state["cfg"])
        # 화면에서 '노션 사본'을 선택하고 발행 버튼을 누른 이번 요청에만 허용한다.
        # 파일과 실행 상태의 allow_write 기본값은 바꾸지 않는다.
        write_cfg["notion"]["allow_write"] = True
        try:
            result["notion"] = publish_to_notion(write_cfg, state, client)
        except Exception as exc:
            result["error"] = "노션 발행 중 오류가 발생했습니다. 일부 항목은 반영됐을 수 있습니다. 연결 권한과 사본 상태를 확인한 뒤 같은 결과로 재시도하세요."
            result["error_type"] = type(exc).__name__
        result["calendar"] = None
        if not result["error"] and os.getenv("GCAL_COPY_ID"):
            # 노션 사본이 갱신된 같은 승인 결과로 캘린더 사본도 맞춘다. 캘린더 실패는 노션 결과를 되돌리지 않는다.
            try:
                result["calendar"] = sync_sessions(state["cfg"], state, calendar_client)
            except Exception as exc:
                result["calendar"] = {"error": f"캘린더 사본 반영 실패({type(exc).__name__}) — 노션은 반영됨, 같은 결과로 재시도하세요"}
        (out / "notion_publish.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if demo_session is not None and not result["error"]:
        result["mail"] = send_demo_result(state, out, demo_session)
    return result


def send_demo_result(state: dict, run_dir: Path, session: str) -> dict:
    """메일 실패는 저장·노션 발행 결과와 분리하며 서버 예외 원문을 노출하지 않는다."""
    try:
        return send_demo(state, run_dir, session)
    except Exception as exc:
        return {"error": f"시연 메일 발송 실패({type(exc).__name__}). SMTP·수신 주소·승인 결과·발송 기록을 확인한 뒤 메일만 재시도하세요."}
