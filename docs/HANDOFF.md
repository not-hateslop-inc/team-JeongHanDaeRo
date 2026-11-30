# HANDOFF — EduRenew 인수인계 (2026-11-30 갱신)

Codex와 Claude Code에서 작업을 이어가기 위한 상태·결정·검증 이력 문서다. 공통 규칙은 [AGENTS.md](../AGENTS.md), 협업과 Git 절차는 [git-workflow.md](git-workflow.md)를 따른다. Claude Code는 루트 `CLAUDE.md`에서 공통 규칙을 불러온다. 과거 할 일 원본은 `docs/TODO_1129.md`다.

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
7. (11/28 추가) **노션에서 바로 읽고 노션에 쓰는 에이전트** — 11/29 실제 사본에서 동작 확인
8. 사용자 성향: 짧은 답 선호, 직접 반영("검토만 말고 md에 반영해"), 팀 이름 '정한대로'

## 3. 현재 상태
- **PR #1** `feat/edurenew-agent` → `main`. 테스트 **38개 통과**(노션·동향·MCP·재무 시트 포함, 네트워크·토큰 없이 가짜 응답으로).
- **11/28 추가 구현 (7절 A·B는 코드 완료, 실제 환경 실행만 남음)**
  - 노션: `edurenew/notion_api.py`(urllib 클라이언트, 속도 제한·재시도), `notion_source.py`(`--source notion`), `notion_sink.py`(`--publish-notion`, 멱등, 원본 ID·allow_write 가드), `tests/fake_notion.py`·`test_notion.py`
  - 동향: `edurenew/trends.py`, `tools/trend_collector.py`, `run --trends`, `config.yaml trends`, `tests/test_trends.py`. 실제 수집본 `data/live/trends.json`(11/29 재수집, GitHub 릴리스 포함 17곳) → `FastMCP → MCPServer`가 H1-11·12 2차 점수 근거로 잡힘
  - MCP: `edurenew/mcp_server.py`(mcp 2.x MCPServer / 1.x FastMCP), `.mcp.json`, `tests/test_mcp.py`(mcp 미설치면 skip)
- 현재 스냅샷 결과(변화 없음): 이전 버전 표시 26 · 유지 14 · 수정 2(H2-08·11) · 확인 필요 7 · 등급 B 0.234 · 예산 초과 288,602원 · 빨강 경보(워크숍 직전 미니 해커톤 OPS-035)
- 샘플 출력(오프라인 재생성): `outputs/run-d02485dfda39-9944a3f3/`(기본), `outputs/run-056c2faf1a9f-9944a3f3/`(동향 반영). 나머지 run 폴더는 gitignore
- **11/29 실제 환경 실행**
  - 노션: `tools/notion_bootstrap.py`로 "이한나의 Notion"에 사본 DB 생성(세션 49 · relation 102, `config notion.sessions_db`). `run --source notion` 판정 = 스냅샷 모드. `--publish-notion` 1회차 2027 행 13건 생성·판정 댓글 29건, 2회차 생성 0·댓글 0(멱등). 2회차는 본문 블록을 하나씩 지워 API 513회 — 느리지만 정상
  - LLM: `.env` `OPENAI_API_KEY`(학회 키, 기본 모델 gpt-4o-mini)로 실호출 40회, D3 인용 검증 채택 36건 → **등급 B 0.328 · 수정 3 · 확인 필요 6 · 승인 13건**(오프라인은 0.234). 캐시는 `.cache/llm/`(gitignore) — 시연 PC에서 한 번 돌려 둘 것
  - 동향: GitHub 포함 17곳 재수집, 오탐 정리 후 등급 영향 없음(docs/TRENDS.md 6절)
  - 세 부서 연동: 운영 행사(EVT 21)·운영 문서(OPS 5) 노션 사본 DB(`notion.events_db`·`ops_db`, `tools/notion_bootstrap.py --ops-only`), `--finance sheet`로 회계 시트 바로 읽기(예산 24·거래 79·정산·지급예정 66). `--source notion --finance sheet` 결과도 B 0.234·예산 초과 288,602원. `--publish-notion`은 세션 행에 관련 행사·근거 운영 문서 relation, 비용 기록 ID(금액 없음)를 씀
  - 검증용으로 노션 사본의 2027 워크숍 날짜를 4/15로 바꾸면 빨강 '행사×OPS-035' 경보가 사라지고, 5/22로 되돌리면 다시 뜸(되돌려 둠)
  - 사본에 판정 댓글 29건이 한 번 중복으로 남음(노션 API는 댓글 삭제 불가 → 노션 화면에서 직접 삭제). 이후 회차·판정이 같으면 다시 달지 않음
  - 테스트는 `.env` 키가 있어도 오프라인으로 돈다(`tests/conftest.py`). 38 passed
  - **4명 알림 메일**(`edurenew/messages.py`, `remind`): 기획 4명 토론 합의안 — 역할별 라우팅(세션 48/49가 김헤슬 담당이라 담당자별이 아닌 역할별), ID만, POL-003 검사, 중복 기록 `outputs/sent_messages.json`. 사용자 결정: 채널은 이메일, 시연 때 실제 발송. **받는 주소(가상 이메일)와 SMTP는 사용자가 나중에 정해 `.env`에 넣음**(MAIL_TO_KIM·LEE·PARK·NOH, MAIL_FROM, SMTP_*)
  - `notion.allow_write`는 커밋본에서 false. 시연 직전 로컬에서만 true
  - macOS python.org 파이썬은 `SSL_CERT_FILE=$(python -m certifi)` 필요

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

### A. 노션 직접 연동 — 11/29 실제 사본 완료(아래는 다시 만들 때 순서)
1. 사용자: notion.so/my-integrations에서 내부 integration(읽기·삽입·수정) 생성 → 내 워크스페이스에 빈 페이지 하나 만들고 integration 연결 → `.env`에 `NOTION_TOKEN`
2. (11/29) 손 복제 대신 `python tools/notion_bootstrap.py --parent <그 페이지 URL>` → 스냅샷 49건으로 사본 DB 생성(속성·본문 발췌·relation). 출력된 DB ID를 `config.yaml notion.sessions_db`에. 상태는 select로 만든다.
   - 해커톤 원본을 손으로 복제했다면 그 주소를 넣고, 속성 이름이 다르면 `notion.property_map`(기본값은 `notion_source.DEFAULT_MAP`)
3. `python -m edurenew run --source notion --approve all` → 결과가 스냅샷 모드와 같아야 정상(같은 데이터면 판정 동일)
4. 쓰기: `notion.allow_write: true` → `--publish-notion` → 사본에 2027 행·본문·판정 댓글. 두 번 실행해 중복이 안 생기는지 확인
- 확인할 위험: 사본 DB의 relation이 복제 과정에서 원본 페이지를 가리키는 경우(→ 'DB 밖 relation 무시' 메모가 뜸), status 속성 옵션('초안' 없으면 건너뜀), 블록 2000자·100개 제한(처리함)

### B. AI 동향 수집 — 코드 완료
- 노트북에서 `GITHUB_TOKEN` 넣고 `python tools/trend_collector.py` → GitHub 릴리스 노트까지 수집. `--llm`이면 LLM 추출(인용 검증)
- 11/29: GitHub 포함 재수집·오탐 정리 완료(docs/TRENDS.md 6절). 남은 개선: `watch_topics` 보강, `--llm` 추출 검증

### C. LLM 실제 실행
- `pip install anthropic`, `.env`에 `ANTHROPIC_API_KEY`(+ 선택 `EDURENEW_MODEL=claude-sonnet-5-5`)
- `python -m edurenew run --approve all --json`을 실행해 `"llm_mode": "anthropic"`인지 확인하고, `trace.jsonl`의 `llm_d3_accepted`·`llm_calls`를 본다.
- 첫 실행은 약 60회 호출한다. 응답은 `.cache/llm/`에 쌓여 재실행 시 재생된다. 11/29 OpenAI 키로 한 번 실행했다(3절). 오류가 나면 `llm.py`의 `_call`부터 본다.

### D. 문서·제출
- README "현재 결과"·시연 순서·5기 주제 표를 A·B·C 반영해 갱신한다. plan.md는 제출 본문을 유지하고 §14만 갱신한다.
- 팀원 GitHub 아이디·검토 담당을 기입한다(사용자에게 받기).
- 저장소 Public 전환은 별도 요청에 따라 진행한다. PR 병합은 사용자·팀원이 직접 하거나, main 반영을 요청받은 에이전트가 필수 검사·충돌 확인 후 Squash merge와 원격 main 반영 확인까지 수행한다. 작업 완료만으로 자동 병합하지 않는다.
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
docs/HANDOFF.md와 CLAUDE.md를 읽고 현재 상태를 확인해 줘. pytest가 48 passed인지, run --approve all 결과가 HANDOFF 3절과 같은지 본 다음,
7절 A(노션 연동)부터 시작하자. 노션 사본 주소는 <URL>이고 토큰은 .env에 넣어 뒀어.
```

## 11. 로컬에서 직접 추가할 파일 (웹 업로드 도구가 막은 2개)
`.mcp.json` (Claude Code가 EduRenew MCP 서버를 자동 등록):
```json
{
  "mcpServers": {
    "edurenew": { "command": "python", "args": ["-m", "edurenew.mcp_server"] }
  }
}
```
`.env.example` (키 이름만, 값은 비움):
```
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
EDURENEW_MODEL=
NOTION_TOKEN=
GITHUB_TOKEN=
```

## 12. 11/30 정인 작업 — 노션 판정 표시
- 브랜치: `codex/notion-verdict-properties`.
- 발행 시 세션 사본에 `판정`·`업데이트 필요`·`고칠 곳`·`새 버전(2027 초안)`·`검토 완료` 열을 생성한다. 판정 이유·초안 변경 이력을 표시하고 승인된 새 초안에 연결한다. 사람의 검토 완료 값과 기존 다음 버전 속성은 덮어쓰지 않는다.
- 정인 개발용 사본에서 실제 검증: 기존 49건 판정 기록, 승인 초안 12건 생성. H2-08은 수정·업데이트 필요 체크, OPS-035 타임아웃 보완 문구, EDU-2027-H1-08 연결 확인.
- 같은 결과를 두 번 발행해 기존 49건의 표시 값이 동일함을 확인했다. 2회차 새 행 0·새 댓글 0. 기존 본문 전체 재작성 방식 때문에 재발행은 느리다.
- 테스트: `python -X utf8 -m pytest -q` → 39 passed, 1 skipped(MCP 미설치). 판정 변경 시 체크 해제, 검토 완료 보존, 미승인 초안 연결 제외, 금액 가림, 승인 0건 쓰기 차단, 속성 충돌·원본 쓰기 거부 포함.
- 실제 검증 기록은 로컬 `.cache/notion-verdict-verification.json`(gitignore). 정인 DB ID는 로컬 `config.yaml` 변경이므로 커밋에서 제외한다. `notion.allow_write`·`messaging.allow_send`는 false 유지.

## 13. 11/30 후속 작업 — 메일 실제 수신·Windows 자동 실행

- 브랜치: `codex/email-reminders-scheduler`. 노션 판정 표시는 PR #3으로 main에 병합 완료. 한나 시연 사본은 이번 작업에서 수정하지 않았다.
- 김헤슬 역할의 발신·수신 주소와 Gmail SMTP를 로컬 `.env`에 연결했다. 실제 주소·앱 비밀번호·토큰·개발용 DB ID는 커밋하지 않는다. 다른 세 역할은 주소를 비워 두어 건너뛴다.
- 공통 인사·준비 사항·비용 참조 문구를 다듬고 Date·Message-ID를 추가했다. 역할별 개별 문구 전체를 새로 쓴 것은 아니다.
- 지연 실행에서 D-3를 보낸 다음 오래된 D-14가 다시 선택되는 문제를 수정했다. 같은 발송 기록에 대한 프로세스 잠금, 원자적 저장, 기록 형식 검사, CLI 오류 시 계정 응답 비노출을 추가했다.
- `remind`의 날짜 기본값은 실제 한국 날짜다. 시연은 `--today`와 별도 `--ledger`를 사용한다. 운영 발송 기록을 삭제하지 않는다.
- 현재 개발 PC에 `EduRenew-DailyReminders`를 매일 한국 시간 09:00으로 등록했다. 로그인 상태에서 실행, 화면 잠금 허용, 놓친 실행은 사용 가능 시 처리, 동시 예약 실행은 무시한다. 승인 결과 경로를 고정하므로 교육일·승인 결과 변경 시 다시 연결한다. 노션을 매일 읽거나 자동 승인하지 않는다.
- 실제 검증: D-14·D-3 날짜를 지정해 테스트 메일 각 1통 발송, Gmail 받은편지함에서 두 Message-ID를 확인했다. 재실행·D-3 다음 날 추가 발송 0통. 예약 작업도 실제 날짜로 수동 시작해 종료 코드 0과 재발송 없음을 확인했다. 사용자가 요청한 추가 테스트 메일 1통도 수신 확인했다.
- 테스트: `python -X utf8 -m pytest -q` → **47 passed, 1 skipped**(MCP 미설치). 스냅샷 오프라인 실행도 B 0.234·승인 12건으로 동일하다.
- 증적은 로컬 `.cache/reminders/`에만 있다. 09시 도래·절전 복귀·잠금 상태를 각각 기다린 실기 검증은 아직 하지 않았다.
- 12절의 발송 차단 상태에서 변경하여 **현재 로컬** `messaging.allow_send`는 true다. 커밋본은 false를 유지한다. 노션 쓰기는 켜지 않았다. `EDURENEW_LLM=offline`을 로컬과 실행기에서 적용한다.
- 상세 설정·등록·수동 실행·일시 중지·해제·검증 한계·한나 PC 시연 적용 순서: [REMINDERS.md](REMINDERS.md). Windows 예약 작업은 Git으로 배포되지 않으므로 한나 PC에는 별도 등록한다. 개발 PC와 중복 운영하지 않는다.

## 14. 11/30 한나(Claude) 작업 — 판정 검증(κ)과 LLM D3 보완

- **κ 라벨**: `data/eval/labels_template.csv` 10건을 사람 대리(Claude)로 채움. 근거는 note 열. 오프라인·LLM 모드 모두 **일치율 1.00, κ=1.00**.
  - 한계: 10건 중 8건이 '다음 버전 있음 → 이전 버전 표시' 규칙으로 정해지는 회차라 κ가 높게 나올 수밖에 없다. 판정이 실제로 갈리는 최신 회차(2026 하반기 01~11)를 라벨에 추가해야 의미 있는 검증이 된다. 한나 라벨과 대조 예정.
- **LLM D3 검토(문제)**: 수정 전 LLM 모드는 D3 36건이 **전부 1.00(최대로 낡음)** 이었다. '사내 실습용 API Key 배부', 'Agent에는 최대 실행 횟수를 넣어 주세요' 같은 정책·운영 문장을 근거로 낡았다고 판정. H2-10은 OPS-035 정책 문장('API Key 사용량 70% 알림')을 근거로 '확인 필요 → 수정'으로 바뀜.
  - 원인: 프롬프트에 채점 기준이 없고 기술 신호 전체 목록을 매 회차에 붙여 '대체됨'으로 유도, 검증은 인용이 본문에 있는지만 확인.
- **수정(`edurenew/scoring.py`)**: 본문에 실제로 나오는 신호만 프롬프트에 넣음, 채점 기준 명시(정책·운영·일정·키 관리는 기술 낡음 아님, 확신 없으면 0), `symbol`(낡은 기술 이름) 요구. 낡음 판정(score>0)은 인용에 그 기술 이름(단어 단위, 대소문자 무시)이 있어야 채택. 인용은 score 0이어도 필수.
- **결과(OpenAI gpt-4o-mini 실호출)**: D3 채택 38/39 — 0.0 36건, 1.0 1건(25H2-13 AgentExecutor, 적절), 0.5 1건(26H1-08: AgentExecutor를 떠난다는 회고 인용 — 경계 사례). **H2-10은 유지**(메타데이터 정비 목록만). 등급 B 0.234로 오프라인과 같아짐(승인 13건, 확인 필요 6).
- 남은 문제: 오프라인 규칙 D3도 26H1-08을 'AgentExecutor를 주제로 다룸'으로 오탐(본문은 AgentExecutor에서 LangGraph로 옮긴다는 내용). 판정은 다음 버전 규칙으로 정해져 영향 없음.
- 테스트: `python -X utf8 -m pytest -q` 48 passed(MCP 포함). D3 회귀 테스트에 정책 문장 근거 차단·신호 이름 허용 추가.

## 15. 11/30 한나(Claude) 작업 — 회사 자료 전체 수집과 교육·지식 문서 판정

### 회사 자료 점검(해커톤 노션 전체 대조)
| 부서 | 원본 자료 | 이전 | 11/30 |
| --- | --- | --- | --- |
| 교육·지식관리부 | 정기 교육 세션 DB 49건 | 스냅샷·사본 | 그대로 |
| 교육·지식관리부 | **교육·지식 문서 DB 54건** | 없음(회고 13건만 발췌) | 본문 전문 수집(`knowledge_docs.json`), 사본 DB 추가, 판정 |
| 교육·지식관리부 | GitHub `not-hateslop-inc` edu-* 24개 | 스냅샷 | 그대로 |
| 운영·기획부 | 운영 행사·업무 DB 9건 | 4건 날짜 빠짐 | EVT-001·005·007·013 날짜 보완, 사본에도 채움 |
| 운영·기획부 | 운영 문서 DB 36건 | 5건 발췌 | 36건 본문 전문(`ops_docs.json`), 사본에 31건 추가 |
| 재무·회계부 | 회계 시트 5탭 | 스냅샷 부분집합 + `--finance sheet` | 그대로 |
| 재무·회계부 | 문제 상황 문서 | 근거로만 | 그대로 |
| 운영·기획부 | 채용관리 데이터 | 제외(plan §5) | 제외 유지 |
| 공통 | Google Calendar | 미사용(config 직접 입력) | 미사용(남은 일) |

- 크로스체크: 문서 54건 세션 연결 미해결 0, 회고 FB-01~13은 회고 문서 본문 건수와 일치(문구만 요약), OPS 5건 발췌는 원문에 있음(022·025는 요약 문장). 본문의 날짜 멘션(‣)은 실제 날짜로 변환.
- 수집: `python tools/build_docs_snapshot.py`(공개 노션 읽기 전용, 비공식 요청이라 실행 중 파이프라인은 스냅샷만 읽음).

### 에이전트 적용과 보완
- 교육·지식 문서 판정(`scoring.score_docs`): 회의록·회고·커리큘럼 개요 = 근거 자료, 나머지는 관련 세션 이전 버전 → 이전 버전 표시 / 대체된 기술 언급 → 수정 / 관련 세션 수정 → 수정 / 그 외 세션 판정. 결과: 이전 버전 29 · 근거 11 · 유지 7 · 수정 4 · 확인 필요 3. 리포트 절과 `docs_scores.json`, 발행 때 사본 문서 행에 판정·업데이트 필요·고칠 곳(검토 완료는 사람).
- 운영 문서 36건을 OPS 규칙 목록에 보충(게이트 정의 5건은 그대로). 교육 문서의 EVT/OPS 언급도 연결 근거로 쓰되 반기 전체 문서(개요·회고·회의록)는 제외(모든 회차에 붙어 정밀도 0.58 → 0.38로 떨어지던 잡음).
- 실제 사본: `--source notion` 오프라인 = 스냅샷 모드(B 0.234, 문서 판정 동일). 사본에 쓰는 발행(`--publish-notion`)은 이번에 실행하지 않음(가짜 노션 테스트로 확인).
- 테스트 49 passed.

### 계획(plan.md §9~§11) 대비 상태
- **된 것**: 49건 점수·등급·경보, 세 부서 실제 근거(노션 사본 세션·운영·문서, 회계 시트), 판정 근거·원본 ID, 초안→승인→발행·변경 이력, 확인 필요·판정 보류, 산출서(기준분/증분/버퍼·가정 표시), 실행 제어(recursion_limit·호출 상한), 재현성(같은 해시 같은 폴더), 연결 정확도(재현율 1.0·정밀도 0.58), 민감도, κ(10건 1.00), 노션 판정 열, 4명 알림 메일.
- **안 된 것**: 이전 사본 되돌리기, '실행 미검증' 라벨, 공통 캘린더 연동('일정 검증 불가'), κ·놓친 사례의 화면 표시, 판정이 갈리는 회차 라벨, 학습자 안내 화면(P2), 시연 입력의 참가자 수.
- **앞으로 할 일(우선순위)**: ① 판정별 업데이트 지침(무엇을·어디를·무슨 근거로) → 노션 '고칠 곳'과 2027 자료에 반영 ② 2027 자료에 이전 버전의 과제 안내문·사전 준비 문서 반영 ③ 오프라인 D3 규칙 오탐(26H1-08 'AgentExecutor를 떠난다'를 낡음으로) ④ κ 라벨을 2026 하반기 회차로 확장, 한나 라벨과 대조 ⑤ Streamlit에 κ·문서 판정 표시 ⑥ README 시연 순서 갱신, 팀원 GitHub 아이디·라이선스·Public 전환.

## 16. 11/30 판정 열 보완 — 한나 시연 사본에 실제 발행

- 한나 사본에 처음 발행(`--source notion --approve all --publish-notion`, 오프라인)해 판정 열을 확인: 세션 49·문서 54 판정, 2027 초안 12행 갱신, 댓글 0(중복 방지). 발행 뒤 커밋본 `allow_write: false` 유지.
- 확인 중 찾은 문제 3개를 고침(`notion_sink.verdict_lines`, `scoring.score_docs`):
  1. '이전 버전 표시'도 업데이트 필요로 체크되던 것 → **업데이트 필요는 '수정'만**. 이전 버전은 '· 이전 버전 기준 — 후속: …' 안내(고칠 대상 아님, 11/21 결정).
  2. 문서가 세션의 실습 코드 사유(OPS-035 등)를 그대로 물려받던 것 → **과제 안내문·사전 준비만 물려받음**. 개념 정리 등은 유지(예: 'MCP 용어 정리', '교육 자료실 정리 방향 논의'). 문서 수정 4 → 2.
  3. '확인 필요' 행에 이유가 없던 것 → 보류 이유 표시. 유지 행은 '☐ 보완'·'· 메타데이터 정비'만.
- '고칠 곳' 표기: ☐ = 고칠 것, · = 참고 정보.
- 재발행 결과: 세션 업데이트 필요 28 → 2(H2-08·11), 문서 33 → 2. 테스트 50 passed.
