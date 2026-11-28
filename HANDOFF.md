# HANDOFF — EduRenew 인수인계 (2026-11-28 기준)

claude.ai 대화에서 만든 작업을 Claude Code로 넘기기 위한 문서다. 규칙은 `CLAUDE.md`, 내일 할 일 원본은 `TODO_1129.md`.

---

## 1. 과제 개요
- **대회**: HATESLOP 5기 엔지니어 트랙 미니 해커톤 「제1회 홍철톤」. 과제 노션: https://app.notion.com/p/1-42375c7c556281e5bed0e853c0abf636
- **팀**: 정한대로 — 이한나(Hannah), 윤정인. 저장소: https://github.com/not-hateslop-inc/team-JeongHanDaeRo
- **가상 회사**: 주식회사 헤이트슬롭, 3개 부서(교육·지식관리 / 재무·회계 / 운영·기획). **메인 부서: 교육·지식관리부.**
- **인물**: 김헤슬(교육 담당, 실행 사용자·승인자) · 이헤슬(재무, 전체 열람·승인 권한 없음) · 박헤슬(운영) · 노헤슬(최종 승인자)
- **마감**: plan.md 11/26 23:00 (제출 완료) · **MVP 코드 + README 12/3 18:00** · **라이브 시연 12/3 19:00** · 최종 제출 시 저장소 **Public**
- **채점**: 문제정의·차별점 20 (세 부서 데이터 활용 명시) · **AI 활용·구현 30** (5기 세션 주제 적용) · MVP 완성도 25 (데이터 상태 처리) · 실용성·발전가능성 25
- **README 필수 항목**: 해결한 문제 / 핵심 기능 / 실행 방법 / AI와 5기 세션 주제 적용 / 시연 순서. 선택: 라이선스(전원 동의 시), "PR 환영" + 검토자 GitHub 아이디

## 2. 사용자가 원하는 것 (핵심 컨셉)
1. **1차 노후도 점수**(문헌 근거) → 오래된 자료를 쳐냄
2. **2차 AI 동향 점수** — AI 관련 웹사이트를 조사해 최신 동향으로 자료를 다시 평가
3. 두 점수 합산 → 기준 이하면 수정 / 이전 버전 표시
4. 변경량으로 **A/B/C 상황 등급** → 사람이 결정
5. **재무(예산)·운영(회사 캘린더·행사)** 전 과정 반영
6. (11/27 추가) **다음 반기 교육 세션 갱신 + 교육 자료까지 자동 생성**
7. (11/28 추가) **노션에서 바로 읽고 노션에 쓰는 에이전트** — 지금은 스냅샷 파일로만 동작
8. 사용자 성향: 짧은 답 선호, 직접 반영("검토만 말고 md에 반영해"), 팀 이름 '정한대로'

## 3. 현재 상태
- **PR #1** `feat/edurenew-agent` → `main`, 13 커밋. 18개 테스트 통과.
  - 마지막 커밋: `llm: load .env automatically, default model claude-sonnet-5-5`
  - **이 HANDOFF.md, CLAUDE.md, TODO_1129.md는 아직 원격에 없을 수 있다.** 없으면 커밋해서 올린다.
- 현재 스냅샷 결과:
  - 판정: 이전 버전 표시 26 · 유지 14 · 수정 2 (EDU-2026-H2-08·11, OPS-035 타임아웃) · 확인 필요 7
  - 등급 B (개편 필요 지수 0.234). 노헤슬 결정 안건 2건: Fine-tuning+Serving 통합, GraphRAG 심화 신규
  - 예산 초과 288,602원 (2026-H1 기준: 기준분 588,235 + 증분 18,382 + 버퍼 181,985 = 788,602 vs 편성 500,000). 2026-H2 기준이면 580,412원
  - 빨강 경보: 워크숍(가정 5/22) 직전 '미니 해커톤' 회차가 OPS-035 타임아웃 미충족
- 샘플 출력은 `outputs/run-76e7504a1d14-9944a3f3/` (report.md, materials/*.md, trace.jsonl 등)
- GitHub 업로드: 이전 세션은 git push 권한이 없어 웹 업로드로 올렸다. Claude Code에서는 `git clone` → `git checkout feat/edurenew-agent` → 일반 커밋·푸시하면 된다.

## 4. 데이터 출처 (모두 읽기 전용으로 수집, `data/snapshot/`)
| 파일 | 출처 | 비고 |
| --- | --- | --- |
| `sessions.json` | Notion 정기 교육 세션 DB 49건 (11/27) | 원본 속성: EDU-ID, 세션명, 반기, 교육일, 작성일, 난이도, 상태, 주제 계열, 실습 저장소, 과제, 담당자, 담당 부서, 이전 버전, 다음 버전, 선수 세션, 후속 세션, 관련 문서. 레코드마다 `notion_page_id` 있음 |
| `session_context.json` | 세션 페이지 본문 | **발췌만** ('왜 이 세션' + 행사·비용·키 문장) |
| `repos.json` | GitHub `not-hateslop-inc` edu-* 24개 | `tools/build_repo_snapshot.py <clone폴더>`로 재생성. 플래그·근거 파일:줄 포함 |
| `events.json` | 운영·기획부 목록 + 세션 본문 + 회계 일정 ID | EVT-001~017. **2027-H1 행사는 가정값** |
| `ops_rules.json` | 운영 문서 OPS-022·024·025·033·035 발췌 | OPS-035 = Agent 실습 안전장치 (중단 조건·타임아웃·Trace 필수, 재시도·키 표기 권장) |
| `feedback.json` | 교육·지식 문서 DB 회고·피드백 FB-01~13 | type: 내용/메타데이터(FB-10)/운영(FB-13) |
| `signals.json` | **손으로 넣은 동향 4건** | pypistats·radar 비어 있음, `emerging_topics`는 코드에서 미사용 |
| `finance/*.csv` | 회계 구글 시트 (ID `1Adfyu2guK1JCacHwyz3zZoWtpF5fx_lFcVGc3zjfkOw`) | 예산·거래·정산·지급예정·권한(POL) |

- 교육·지식 문서 DB(54건)는 스냅샷에 넣지 않았다.
- 수집 요령(참고):
  - 공개 노션은 브라우저에서 `/api/v3/loadCachedPageChunkV2`, `/api/v3/queryCollection` 응답으로 읽었다. 비공식 방식이라 운영용으로는 쓰지 않는다.
  - 구글 시트는 `/spreadsheets/d/<ID>/gviz/tq?tqx=out:csv&sheet=<시트명>`으로 받았다.

### 실제 데이터에서 찾은 결함 (시연 근거)
- `TXN-2026-H1-001` 3월 교육 API 150,000원이 '개발 도구비'로 잘못 분류됨. 분류 기준 475k vs 예산 연결 기준 625k
- `TXN-2026-H1-019` 목적 빈칸, `CLM-2025-H2-001` 증빙 빈칸, `PAY-2026-H2-003` 일정 ID 빈칸, `PAY-2026-H2-019` 검토 중
- 버전 relation 누락 4건 (예: H1-01 본문은 25H2-01·02 통합이라 쓰는데 25H2-02의 다음 버전이 빔), 자기 자신을 가리키는 다음 버전 2건
- OPS-035: `edu-2026h2-langgraph-agent`(H2-08), `edu-2026h2-mini-hackathon`(H2-11) 타임아웃 없음. `edu-2026h2-agent-loop`은 사용 키 표기 없음(보완)
- FB-10 "실습 저장소가 속성에 안 보임" → '확인 후 수정 예정'이었으나 H2-06·07·10 여전히 빈칸. H2-06은 `edu-2026h2-context-rag`로 역채움 가능
- 5/23 워크숍(EVT-011) 사고: 교육용 키를 행사에 써서 API 한도 소진 → OPS-024 회의, OPS-035 제정. 회계: TXN-2026-H1-007·008, CLM-2026-H1-004

## 5. 설계 결정 (바꾸려면 근거 필요)
- **점수 체계**:
  - D1 시간(지식 반감기) · D2 실습(libyears, README 대체 안내) · D3 내용(QM Rubric 4.4, LLM 모드) · D4 무결성(ROT) · D5 회고(Kirkpatrick L1)
  - 가중치 22/22/22/11/22
  - 2차 Align = 100(1 − 0.6·P_rep − 0.4·P_dec), 비중 w = 0.35 × c₂(신호 커버리지)
- **조치 우선순위**: 다음 버전 있음 → 이전 버전 표시 / 미실시 회차 → 확인 필요 / 커버리지 < 0.5 → 확인 필요 / 마이그레이션 게이트 → 수정 / OPS-035 필수 누락 → 수정 / 점수 < 60 → 수정 / 내용 회고 미반영 → 수정 / 그 외 유지
- **등급**: 기존 회차의 수정(1)·보완(0.25)만 지수에 넣는다. 신규·통합은 노헤슬 안건, 확인 필요는 보류로 따로 센다. A ≤ 0.15 < B ≤ 0.35 < C
- **재무**:
  - 기준 반기 = 전 회차 '완료'인 가장 최근 반기(2026-H1, 하드코딩 아님). 진행 중 반기(2026-H2)는 비교로 싣는다.
  - 분류 차이는 '정정 권고'로 표시한다(금액이 예산에 연결돼 있어 확정).
  - '판정 보류'는 산식에 쓰인 행의 증빙·목적이 누락됐을 때만.
  - 열람 권한: POL-003 김헤슬은 교육부 기록만, POL-002 이헤슬은 전체.
- **승인**: 기본 0건, 승인자는 김헤슬·노헤슬만. 확인 필요 회차는 승인 대상에서 제외. 결과 폴더 키 = 스냅샷 해시 + (사용자·예산·승인·반려·뒤집기) 해시 → 같은 입력이면 같은 폴더(멱등)
- **캘린더**: 2027-H1은 3~6월 목요일 17개에서 5/13 부처님오신날을 빼 16 슬롯. 발표회 직전 리허설, 워크숍·해커톤 직전 Agent 회차를 배치. 상반기에는 하반기 회고 회차를 뺀다.
- **교육 자료**:
  - 머리 속성표 → 왜 이 세션(이전 버전 발췌는 '지난 반기 기준' 표시) → 학습 목표(변경 사항에서 생성) + 통과 기준 → 120분 배분표 → 과제 → OPS-035 체크리스트 → 비용 요소(ID만, 금액 없음) → 변경 이력
  - OPS-035 체크리스트는 Agent 회차에 전체, API 실습에 축약본을 붙인다.
- **AgentOps**: recursion_limit 25, LLM 호출 상한 120, timeout 60초, max_retries 2, 프롬프트+모델 해시 캐시, temperature 0, trace.jsonl

## 6. 리뷰 이력 (Claude 아레나 3명 × 3라운드, 11/27)
- **R1에서 찾은 결함**:
  - 등급 C 과대
  - 미실시 회차 100점
  - 게이트 이중 감점
  - 폴더 덮어쓰기(이헤슬 run이 김헤슬 결과를 덮음)
  - 예산 항상 보류
  - 승인 기본값 all
  - reject 파싱 크래시
  - LLM 미연결
  - 자료 품질 문제('준비 중' 누출, 목표 불일치, 시간표 없음)
- **R2**: 상호 피드백 → Top 8 합의. MCP 서버·본격 Tool Calling은 12/3까지 과하다고 컷
- **R3**: 사본에서 수용 기준 검증 → 확인 필요 회차 승인 제외, 보류 회차 점수 '-', 통과 기준 추가, 호출 상한 120 반영
- **R3 이후 남은 지적**:
  - LLM 실호출 결과가 없다 (AI 활용 30점 방어 약함)
  - κ 미계산
  - 연결 정답 세트 dev=test

## 7. 남은 일 (우선순위순)

### A. 노션 직접 연동 (사용자 최우선 요청)
- **배경**:
  - 해커톤 노션은 운영진 소유라 integration을 붙일 수 없고, 원본에 쓰면 안 된다.
  - → 사용자가 자기 워크스페이스에 **복제**하고, 내부 integration(읽기·삽입·수정)을 사본에 연결한다.
  - 토큰은 `.env`의 `NOTION_TOKEN`에 넣는다.
- **조사 결과**:
  - 노션 공식 API: integration은 공유된 페이지에만 접근한다.
  - 공식 MCP 서버: 호스팅 `mcp.notion.com`은 OAuth, 로컬 `@notionhq/notion-mcp-server`는 토큰 방식이고 종료 가능성이 있다.
  - 웹훅: page.properties_updated 등을 받으려면 공개 HTTPS 서버가 필요하다.
  - Notion Custom Agents: Business 플랜·크레딧 필요, 코드 구현이 아니라 비교용으로만 언급한다.
- **할 일**:
  1. `edurenew/notion_source.py`: 세션 DB 조회(페이지네이션) + 페이지 본문 블록 읽기 → `sessions.json`·`session_context` 형식으로 변환한다.
     - relation은 page id라서 같은 DB에서 page id → EDU-ID 매핑이 필요하다.
     - 속성 이름은 `config.yaml`의 `notion.property_map`에 둔다(위 4절 속성명 기본값).
  2. `snapshot.load_snapshot(cfg, inject, source="snapshot"|"notion")`, CLI `--source notion`. 스냅샷 모드는 시연 안전장치로 유지한다.
  3. `edurenew/notion_sink.py`: 승인된 결과만 **사본**에 쓴다.
     - 2027 세션 행 생성, 교육 자료를 하위 페이지로(마크다운 → 블록, 블록당 2000자·요청당 100블록 제한)
     - 판정 근거를 댓글로, 이전 버전 회차에 표시
     - 같은 EDU-ID가 이미 있으면 갱신한다(멱등).
  4. 노션 읽기·쓰기를 MCP 도구로 노출한다(FastMCP 또는 공식 서버 활용) → README 5기 MCP 주제에 추가.
  5. 테스트: 가짜 transport(응답 JSON 고정)로 변환·쓰기 요청 형태를 검증한다. 실제 토큰 없이 통과해야 한다.
  6. 속도 제한(평균 초당 3회) → 호출 간격, 429면 Retry-After.
- **수용 기준**: 노션 사본에서 세션 1건 수정 → `python -m edurenew run --source notion --approve all` → 판정 변화 + 노션 사본에 결과 페이지·댓글 생성

### B. AI 동향 수집 → 2차 점수 → 자료 발전 (원래 컨셉인데 미구현)
1. `tools/trend_collector.py`: 공식 출처만 수집하고 수집일·URL을 저장한다.
   - LangChain·LangGraph·Anthropic·OpenAI 릴리스 노트/changelog
   - GitHub releases API (`langchain-ai/langchain`, `langchain-ai/langgraph` 등)
   - PyPI JSON (`https://pypi.org/pypi/<pkg>/json`: 최신 버전, 지원 중단 안내)
   - Hugging Face 인기 논문
2. LLM으로 "대체된 것 / 새 개념"을 JSON으로 추출한다. **원문 인용 검증 통과분만** 채택하고, 오프라인 폴백은 키워드 규칙(deprecated, removed, replaced by)이다.
3. 결과를 `signals.json`에 병합(출처 URL 유지)해서 2차 점수에 반영한다.
4. `emerging_topics`를 실제로 사용한다.
   - 다루는 세션이 없으면 '신규 제안 후보'(노헤슬 안건)
   - 일부만 다루면 해당 교육 자료에 "최신 동향 반영" 절 + 변경 이력
5. 리포트에 "수집 동향 N건 → 영향받은 세션" 표를 넣는다.
6. 테스트: 고정 HTML/JSON 픽스처로 추출·인용 검증·점수 변화를 확인한다.
- **수용 기준**: 동향 1건 추가 시 2차 점수·커리큘럼·교육 자료가 함께 바뀌고 출처 URL이 남음

### C. LLM 실제 실행
- `pip install anthropic`, `.env`에 `ANTHROPIC_API_KEY`(+ 선택 `EDURENEW_MODEL=claude-sonnet-5-5`)
- `python -m edurenew run --approve all --json`을 실행해 `"llm_mode": "anthropic"`인지 확인하고, `trace.jsonl`의 `llm_d3_accepted`·`llm_calls`를 본다.
- 첫 실행은 약 60회 호출한다. 응답은 `.cache/llm/`에 쌓여 재실행 시 재생된다. 실키로는 아직 한 번도 안 돌렸으니 오류가 나면 `llm.py`의 `_call`부터 본다.

### D. 문서·제출
- README "현재 결과"·시연 순서·5기 주제 표를 A·B·C 반영해 갱신한다. plan.md는 제출 본문을 유지하고 §14만 갱신한다.
- 팀원 GitHub 아이디·검토 담당을 기입한다(사용자에게 받기).
- 저장소 Public 전환, PR 머지는 사용자·팀원이 한다.
- 선택: κ 라벨 10건(`data/eval/labels_template.csv`, `tools/kappa.py`), 라이선스, 2027 행사 일정 확인.

## 8. 시연 대본 (A·B 완료 후 목표)
1. 노션 사본의 세션 하나를 수정 → 2. `run --source notion` → 3. 동향 수집 결과가 2차 점수에 반영 → 4. 노션 사본에 2027 세션·교육 자료 페이지 생성, 판정 근거 댓글 → 5. `--inject-missing-evidence TXN-2026-H1-002`로 예산만 '보류' → 6. `--user 이헤슬`은 승인 0건 → 7. Streamlit에서 판정 뒤집기 → changelog 기록
- 장애 대비: 노션·인터넷이 안 되면 스냅샷 모드로 같은 흐름을 진행한다.

## 9. 참고 자료 (claude.ai 쪽)
- 프로젝트 "hateslop" 문서:
  - `claude/과제/홍철톤_plan_최종.md` (최종 기획서)
  - `홍철톤_점수체계_기획안2종.md`
  - `홍철톤_교육지식관리부_아이디에이션.md`
  - `홍철톤_구현_PR1_요약.md`
  - `홍철톤_1129_할일.md`
- 부서 간 데이터 연결 보고서 대조 검토 (Claude Doc): https://claude.ai/artifact/FDX5YWUVBRFWdv2nNYqPZz
- EDU-Ledger 최종안: https://claude.ai/artifact/CC8fJruayohfUEjjFqwVj7
- 근거 문헌: CIPP · QM Higher Ed Rubric 4.4 · ROT content audit · 지식 반감기(Machlup) · libyears/CHAOSS · Kirkpatrick · ATD keep/update/eliminate · APM RAG status · LangChain v1 마이그레이션 문서(docs.langchain.com/oss/python/migrate/langchain-v1)

## 10. Claude Code 첫 프롬프트 예시
```
HANDOFF.md와 CLAUDE.md를 읽고 현재 상태를 확인해 줘. pytest가 18 passed인지, run --approve all 결과가 HANDOFF 3절과 같은지 본 다음,
7절 A(노션 연동)부터 시작하자. 노션 사본 주소는 <URL>이고 토큰은 .env에 넣어 뒀어.
```
