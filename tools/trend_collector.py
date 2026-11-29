"""AI 동향 수집기 — 공식 출처를 모아 data/live/trends.json 을 만든다.

    python tools/trend_collector.py                  # 수집(인터넷 필요) → data/live/trends.json
    python tools/trend_collector.py --llm            # LLM 추출 추가(.env 키 필요, 인용 검증 통과분만)
    python -m edurenew run --trends data/live/trends.json --approve all   # 2차 점수·자료에 반영

수집 대상은 config.yaml 의 trends 절(github_repos, pypi_packages, pages, watch_topics).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edurenew.snapshot import load_config  # noqa: E402
from edurenew.trends import build_trends, collect  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "live" / "trends.json"))
    ap.add_argument("--llm", action="store_true", help="LLM 추출도 사용(인용 검증)")
    ap.add_argument("--today", default=None, help="수집일 표기(기본: 오늘)")
    a = ap.parse_args(argv)
    cfg = load_config()
    if a.today:
        cfg["reference_date"] = a.today
    else:
        from datetime import date
        cfg["reference_date"] = date.today().isoformat()
    llm = None
    if a.llm:
        from edurenew.llm import LLM
        llm = LLM(cfg, ROOT)
    items = collect(cfg)
    t = build_trends(cfg, items, llm)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"수집 {t['items']}건 · 기술 신호 {len(t['entities'])}건 · 신규 주제 {len(t['emerging_topics'])}건 · 실패 {len(t['errors'])}건 → {a.out}")
    for e in t["errors"][:5]:
        print("  실패:", e)
    return 0 if t["items"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
