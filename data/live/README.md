# data/live — AI 동향 수집 결과

`python tools/trend_collector.py`가 공식 출처(GitHub releases, PyPI, 공식 마이그레이션 가이드 원문)를 수집해 `trends.json`을 만든다.

- 반영: `python -m edurenew run --trends data/live/trends.json --approve all`
- 모든 신호에 수집일·URL·원문 인용이 남는다. 실패한 출처는 `errors`에 기록된다.
- 이 폴더의 `trends.json`(2026-11-28)은 개발 환경에서 GitHub API가 막혀 PyPI·마이그레이션 가이드만으로 만든 예시다. `GITHUB_TOKEN`을 넣고 다시 수집하면 릴리스 노트까지 포함된다.
