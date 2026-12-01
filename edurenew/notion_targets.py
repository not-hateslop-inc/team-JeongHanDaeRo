"""읽기 설정과 별도로 지정한 발행 사본. 개인 ID는 로컬 설정에만 둔다."""
from copy import deepcopy

from .notion_api import NotionError, notion_id


def publication_config(ncfg: dict, *, require_separate: bool = False) -> dict:
    targets = ncfg.get("publish")
    if not targets:
        if require_separate or ncfg.get("require_separate_publish", False):
            raise NotionError("발행용 사본 설정(notion.publish)이 없습니다. 읽기용과 다른 사본을 지정하세요.")
        return deepcopy(ncfg)  # 기존 CLI 설정과 호환. 화면은 항상 분리 설정을 요구한다.
    reads = {notion_id(ncfg[k]) for k in ("sessions_db", "knowledge_db", "events_db", "ops_db") if ncfg.get(k)}
    originals = {notion_id(x) for x in ncfg.get("original_ids", [])}
    out = deepcopy(ncfg)
    for key in ("sessions_db", "knowledge_db", "events_db", "ops_db"):
        value = targets.get(key)
        if (key == "sessions_db" or ncfg.get(key)) and not value:
            raise NotionError(f"발행용 {key} 설정이 없습니다. 읽기용 DB로 대신 쓰지 않습니다.")
        out[key] = notion_id(value) if value else ""
        if out[key] and out[key] in reads | originals:
            raise NotionError("발행용 DB가 읽기용 또는 원본 DB와 같습니다. 별도 사본을 지정하세요.")
    values = [out[k] for k in ("sessions_db", "knowledge_db", "events_db", "ops_db") if out[k]]
    if len(values) != len(set(values)):
        raise NotionError("종류가 다른 발행용 DB에 같은 주소를 지정할 수 없습니다.")
    out["target_db"] = out["sessions_db"]
    return out
