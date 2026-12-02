> 2026-12-02 근거 감사: 새 API를 폐기 대상으로 잘못 읽은 system_prompt·AgentState 오탐을 차단한다. response_format 튜플 형식의 제거를 파라미터 전체 폐기로 확대하지 않는다. 단순 언급은 교육 보완의 근거가 아니다. [교재별 대조 결과](CURRICULUM_EVIDENCE_AUDIT.md).

# AI 동향 수집·반영 안내 (2026-12-02 정리)

EduRenew의 "2차 점수 = AI 동향 정합" 입력을 만드는 수집기다. 현재 상태는 [HANDOFF](HANDOFF.md), 실행 방법은 [README](../README.md)를 따른다.

## 1. 한눈에 보기

```
config.yaml trends ──▶ tools/trend_collector.py ──▶ data/live/trends.json ──▶ python -m edurenew run --trends ...
  (출처 목록)          collect → extract → emerging        (수집일·URL·인용)          ├ 2차 점수(Align) 근거에 병합
                                                                                      ├ 2027 회차 자료에 출처·적용 범위 표시
                                                                                      └ 다루는 회차 없으면 '신규 제안 후보'
```

| 파일 | 역할 |
| --- | --- |
| `config.yaml` → `trends:` | 수집 대상, 감시 주제, 판정 기준값 |
| `edurenew/trends.py` | 수집(`collect`), 규칙 추출(`extract_rule`), LLM 추출(`extract_llm`), 신규 주제(`emerging`), 커리큘럼 반영(`apply_to_curriculum`) |
| `tools/trend_collector.py` | 실행 CLI → `data/live/trends.json` |
| `edurenew/snapshot.py` → `merge_trends` | 수집본을 `signals`에 병합 |
| `edurenew/scoring.py` → `align_score` | 2차 점수 계산 |
| `tests/test_trends.py` | 합성 픽스처로 추출·검증·반영 테스트(네트워크 불필요) |

## 2. 수집 대상 — 무엇을 어디서

**기술 변화(대체·중단) 근거는 공식 출처만 쓴다.** 12/1 한나 결정으로 뉴스레터 The Rundown AI를 **신규 주제 찾기용 보조 출처**로 추가했다. 뉴스는 기술 신호(규칙·LLM의 '대체됨')에는 쓰지 않는다. 블로그·SNS·순위 사이트는 쓰지 않는다. 모든 항목에 수집일·URL을 남긴다.

| 종류 | 대상 (config 기본값) | 가져오는 자료 | 호출 |
| --- | --- | --- | --- |
| GitHub 릴리스 | `langchain-ai/langchain`, `langchain-ai/langgraph`, `anthropics/anthropic-sdk-python`, `openai/openai-python`, `modelcontextprotocol/python-sdk`, `huggingface/transformers` | 최근 릴리스 5개의 제목·본문(릴리스 노트)·게시일·URL | `GET api.github.com/repos/{repo}/releases?per_page=5` (`GITHUB_TOKEN` 있으면 인증, 없으면 시간당 60회 제한) |
| PyPI | `langchain`, `langgraph`, `langchain-core`, `anthropic`, `openai`, `mcp`, `transformers`, `peft` | 최신 버전, 업로드일, summary, description(앞 2만 자) | `GET pypi.org/pypi/{pkg}/json` |
| 뉴스레터(보조) | `news_feeds: [https://www.therundown.ai/feed]`, `news_articles: 10` | RSS 최신 10호의 글 본문(앞 2만 자, 실패 시 피드 요약). source `news:therundown.ai` | `GET` 피드 → 각 글 |
| 공식 문서 원문 | MCP Python SDK `docs/migration.md`, LangChain `migrate/langchain-v1.mdx`, LangChain v1 `README.md` (모두 `raw.githubusercontent.com`) | 마이그레이션 가이드 본문(앞 3만 자, HTML 태그 제거) | `GET` 원문 |

- 출처 하나가 실패해도 전체는 계속 진행한다. 실패한 출처는 결과의 `errors`에 남는다.
- User-Agent: `EduRenew-trend-collector/1.0`, timeout 20초.

## 3. 판정 기준

### 3-1. 기술 신호(entities) — "공식적으로 대체·중단된 코드 심볼"

**규칙 추출** (`extract_rule`, 항상 실행)
1. 문장 단위로 나눈다. 코드 주석(`#`, `//`, `>>>`, `$ `로 시작)은 건너뛴다.
2. 다음 표현이 있는 문장만 본다: `deprecat*`, `remove(d)`, `replaced by`, `no longer supported`, `sunset`, `renamed`, `→`
3. 대체 대상(새 것): `in favor of / use / replaced by / migrate to / switch to / renamed to / →` 바로 뒤 심볼
4. 대상(옛 것): 같은 문장에서 대체 표현보다 앞에 나오는 첫 코드 심볼. 백틱 안 이름, CamelCase, snake_case 중 하나
5. 버리는 것: 4자 미만, 불용어(`await`, `support`, `version` 등), **한 단어 심볼**(`Context`, `prompt`, `httpx`처럼 대문자 전환·밑줄·점이 없는 것). 다른 글에 흔해 잘못 감점할 수 있어서다.
6. 결과: `{"entity": "live:심볼", "match": [마지막 이름], "official_replacement": {"by", "evidence"(문장 원문), "url", "checked"}}`

**LLM 추출** (`--llm`, `.env`에 키가 있을 때만)
- 출처마다 원문(앞 1.2만 자)을 주고 `[{kind: replaced|new_concept, symbol, replacement, quote}]` JSON을 받는다.
- **채택 조건**: `quote`가 20자 이상이고 **원문 안에 그대로 있을 것**(부분문자열 검증). 아니면 버리고 `llm_validation` 로그에 남긴다.
- 규칙 결과와 이름이 겹치면 규칙 결과를 쓴다.

### 3-2. 신규 주제(emerging_topics)

- `config trends.watch_topics`의 주제별 키워드가 **서로 다른 출처 `min_sources`(기본 2)곳 이상**에 나오면 신규 주제로 본다. 공식 출처는 저장소·패키지 단위, 뉴스레터는 호(글) 단위로 센다(여러 호에 반복되면 '뜨는 주제'). `signals`에 '공식 N · 뉴스 M'을 적는다.
- 다루는 2027 회차가 없으면 슬롯 밖 제안으로 남긴다. 기술·학습 설계 근거를 대조하기 전 강의 본문은 만들지 않는다(`materials/proposals/<반기>-PROP-NN.md`, 승인·발행 대상 아님, 노헤슬 안건).
- 기술 신호가 이전 반기 회차의 실습 저장소에만 있으면 후속 2027 자료에 '이 저장소를 다시 쓰면 교체' 참고만 붙이고 판정은 유지한다(PR #24).
- 기본 감시 주제 8개: GraphRAG · MCP · A2A·멀티 에이전트 · 컨텍스트 엔지니어링 · 구조화 출력 · 에이전트 평가 · Computer Use·브라우저 에이전트 · 에이전트 스킬(12/2 키워드를 `agent skills`, `SKILL.md`로 좁힘 — 일반 단어 `skills` 과다 탐지 방지)
- LLM이 찾은 `new_concept`는 감시 주제에 임시로 추가해 같은 기준으로 판단한다.
- 결과: `{"topic", "keywords", "signals", "urls"(최대 5), "quotes"(최대 3)}`

## 4. 점수·자료 반영 방식

1. **병합** (`merge_trends`)
   - 이미 아는 신호(같은 entity 이름이나 같은 match 심볼)면 근거(`live_evidence`)만 덧붙인다. 같은 사실로 두 번 감점하지 않기 위해서다.
   - 새 신호만 `entities`에 추가한다.
2. **2차 점수** (`align_score`)
   - 세션 본문 + 실습 저장소 README에 신호의 `match` 심볼이 있으면 그 신호가 해당 세션에 걸린 것으로 본다(대소문자 구분).
   - 걸린 신호 중 공식 대체 비율 `P_rep`, 사내 정책상 쇠퇴 비율 `P_dec`로 `Align = 100 × (1 − 0.6·P_rep − 0.4·P_dec)`
   - 최종 정렬값 = `(1 − w)·건강도 + w·Align`, `w = 0.35 × c₂`
   - 마이그레이션 게이트로 이미 반영한 core 기술은 제외한다.
3. **2027 커리큘럼·자료** (`apply_to_curriculum`, 수집 근거 URL이 있는 것만)
   - 이전 버전 실습에 새 신호가 걸린 회차: 자료에 "최신 동향 반영: 옛것 → 새것 — 근거 URL"을 넣고, 조치를 유지에서 보완으로 바꾼다.
   - 신규 주제를 다루는 회차가 있을 때: 뒤쪽 회차에 수집 후보와 근거 출처만 표시한다. 반복 언급만으로 조치를 보완으로 바꾸거나 목표·과제를 추가하지 않는다.
   - 다루는 회차가 없을 때: 리포트에 **신규 제안 후보**(노헤슬 결정 안건)로 올린다. 슬롯은 자동으로 늘리지 않는다.
4. **리포트**: "AI 동향 반영" 절에 수집일, 출처 수, 새 신호 목록, 주제별 반영 회차와 제안 후보를 싣는다.
5. **입력 해시**: 동향 파일이 바뀌면 결과 폴더도 달라져서 이전 결과가 보존된다.

## 5. 실행

```bash
python tools/trend_collector.py                    # 수집 → data/live/trends.json
python tools/trend_collector.py --llm              # + LLM 추출(인용 검증)
python tools/trend_collector.py --today 2026-12-02 # 수집일 표기 고정(시연용)
python -m edurenew run --trends data/live/trends.json --approve all
python -m pytest -q tests/test_trends.py
```

### trends.json 구조
```json
{"collected_at": "2026-11-28", "sources": ["url", ...], "items": 11, "errors": ["url: 사유", ...],
 "entities": [{"entity": "live:FastMCP", "family": "MCP", "match": ["FastMCP"], "core": false,
               "official_replacement": {"status": "deprecated", "by": "MCPServer", "evidence": "원문 문장", "url": "...", "checked": "2026-11-28"},
               "live_evidence": [{"url": "...", "quote": "...", "published": ""}]}],
 "emerging_topics": [{"topic": "구조화 출력", "keywords": [...], "signals": [...], "urls": [...], "quotes": [...]}],
 "llm_validation": [{"url": "...", "accepted": 1, "proposed": 2}]}
```

## 6. 현재 수집본 (`data/live/trends.json`, 2026-12-01 재수집, 규칙 추출)

- 12/1: 51건(공식 41 + The Rundown AI 10호), 실패 0, 기술 신호 19(`trust_remote_code` 추가), 신규 주제 1(구조화 출력 → 제안 자료). Rundown 10호는 감시 주제와 겹치는 글이 없었다(규제·하드웨어·로봇 등 일반 뉴스). `--llm`으로 새 개념을 뽑아도 여러 호에 반복된 개념이 없었고, 공식 출처에서 'Client' 같은 잡음 주제가 나와 커밋본은 규칙 추출 결과다.

2026-12-02에는 이 저장본으로 오프라인 재실행했다. 세션 판정은 이전 버전 27·유지 13·수정 2·확인 필요 7, 등급 B 0.234·승인 12건이다. 새 수집·LLM 추출은 하지 않았다.

아래는 11/29 당시 코드의 수집·점수 영향 기록이다. 현재 결과는 위 재실행을 따른다.


- 성공 17곳(항목 41건): GitHub 릴리스 6개 저장소 × 5건 + PyPI 8개 + 공식 문서 원문 3개. 실패 0건
- 기술 신호 18건. 주요 신호: `FastMCP → MCPServer`, `McpError → MCPError`, `RequestParams.Meta → RequestParamsMeta`, `past_key_values → cache`(transformers), `create_react_agent → create_agent`
- 신규 주제 1건: 구조화 출력 (다루는 2027 회차 없음 → 신규 제안 후보)
- 점수 영향: 등급 B 0.234로 동향 없는 실행과 같다. `FastMCP`가 H1-11·12의 2차 점수 근거로 잡히지만 2027 기반 회차가 아니다.
- 11/29 오탐 정리(§8의 3번): 첫 재수집에서 신호 29건 중 11건이 오탐이었다. 그대로 두면 2027 회차 10개가 보완으로 바뀌고 등급 지수가 0.32로 올랐다.
  - PR 목록 줄(`* Remove … (#123) by @x`)의 remove는 내부 정리 → 대체 대상이 없으면 버림 (`GitHub`, `no_grad`, `hf_token` 등)
  - 파이썬 경고 클래스·서비스 이름은 `STOP` (`DeprecationWarning`, `GitHub`)
  - 점 심볼의 끝 조각이 한 단어면 전체로 매칭 (`modeling_attn_mask_utils.py`가 `py`로 잘려 모든 회차에 걸리던 문제)
  - 회귀 테스트: `tests/test_trends.py::test_rule_extraction_drops_known_false_positives`
- macOS python.org 파이썬에서 `CERTIFICATE_VERIFY_FAILED`가 나면 `SSL_CERT_FILE=$(python -m certifi)`를 붙여 실행한다.

## 7. 알려진 한계

| 한계 | 영향 | 개선 방향 |
| --- | --- | --- |
| 규칙 추출 오탐·누락 | 예: `system_prompt → middleware`처럼 대체 방향이 틀린 문장, 표 안의 여러 심볼 중 첫 번째만 채택 | 사람 확인용 인용 병기(이미 함), LLM 모드 병행, `STOP`·패턴 보강 |
| `match`가 단순 부분문자열·대소문자 구분 | `FastMCP` 같은 심볼은 정확하지만 짧은 이름은 오탐 가능 | 단어 경계 정규식, import 문 기반 매칭 |
| 키워드 기반 주제 탐지 | 문맥·교육 필요성까지 보장하지 못함 | 12/2 `agent skills`, `SKILL.md`로 좁혔으며 추가 검토 필요 |
| PyPI description은 변화 정보가 적음 | 신호 대부분이 마이그레이션 가이드에서 나옴 | GitHub 릴리스(토큰)와 CHANGELOG 원문 추가 |
| README 앞 6000자만 스냅샷 | 저장소 깊은 코드의 심볼을 못 봄 | `tools/build_repo_snapshot.py`에 import 목록 추가 |
| 신규 주제 기준이 '출처 2곳 언급' | 언급 빈도·최신성 가중 없음 | 게시일 가중, 최근 N개월 필터 |

## 8. 수집 개선 이력과 후속 과제

1. **(11/29 완료, §6) GitHub 릴리스 포함 재수집**: `.env`에 `GITHUB_TOKEN` → `python tools/trend_collector.py --today <시연일>` → `errors`가 비었는지 확인하고 `data/live/trends.json`을 커밋한다.
   - 수용 기준: GitHub 6곳 수집 성공, 리포트 출처 수 17곳 이상
2. **(12/1 시도, §6) LLM 추출 검증**: 공식 출처에서 'Client'·'LangGraph' 같은 잡음 주제가 나와 커밋본에는 쓰지 않음. 개념 이름 필터가 필요하다. 원래 계획: `--llm`으로 실행하고 `llm_validation`에서 채택·폐기 수를 확인한다. README 5기 주제 표에 "인용 검증으로 N건 폐기"를 기록한다.
3. **(11/29 완료, §6) 오탐 정리**: 수집본의 기술 신호를 사람이 검토해 오탐 패턴을 `STOP`·정규식에 반영하고, `tests/test_trends.py`에 회귀 케이스를 추가한다.
4. **(12/2 완료) 감시 주제 보강**: `에이전트 스킬` 키워드를 `agent skills`, `SKILL.md`로 좁힘. 필요하면 교육 세션 주제 계열(Agent·RAG·MCP·학습·튜닝·평가)과 1:1로 맞추기.
5. **출처 확장(선택)**: LangGraph·Anthropic·OpenAI의 CHANGELOG 원문(raw)을 `pages`에 추가. 공식 저장소 파일만 넣는다.
- 지켜야 할 것: 기술 변화 근거는 공식 출처만(뉴스레터는 신규 주제용), 수집일·URL·인용 필수, 금액·일정 계산과 무관, 테스트는 네트워크 없이 통과해야 함
