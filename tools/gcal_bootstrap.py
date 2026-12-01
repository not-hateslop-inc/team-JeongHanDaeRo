"""공통 캘린더 사본 만들기: 원본 공개 ICS(읽기 전용) → 한나 계정의 새 캘린더 → .env GCAL_COPY_ID 저장.

실행: python tools/gcal_bootstrap.py   (이미 GCAL_COPY_ID가 있으면 새로 만들지 않는다. 다시 만들려면 --force)
"""
from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edurenew import llm  # noqa: E402,F401 — .env 로드
from edurenew.gcal import GCalClient, create_copy, ics_url, parse_ics, set_env  # noqa: E402
from edurenew.snapshot import load_config  # noqa: E402


def main() -> int:
    cfg = load_config()
    if os.getenv("GCAL_COPY_ID") and "--force" not in sys.argv:
        print("이미 사본 캘린더가 있습니다(.env GCAL_COPY_ID). 새로 만들려면 --force")
        return 0
    with urllib.request.urlopen(ics_url(cfg["gcal"]["original_id"]), timeout=30) as r:
        events = parse_ics(r.read().decode("utf-8"))
    res = create_copy(GCalClient(), cfg, events)
    set_env(ROOT / ".env", "GCAL_COPY_ID", res["id"])
    print(f"사본 캘린더 생성: 원본 일정 {res['imported']}건 가져옴 → .env GCAL_COPY_ID 저장. 구글 캘린더 왼쪽 목록에서 확인")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
