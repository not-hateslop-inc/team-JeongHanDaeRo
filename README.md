# EduRenew — 세 부서 근거로 교육을 점수화하고, 다음 반기 세션과 교육 자료를 자동으로 만드는 에이전트

팀 정한대로 (이한나 · 윤정인) · 제1회 홍철톤 · 교육·지식관리부 메인

협업: [작업 흐름과 Git 명령](docs/git-workflow.md) · [Codex·Claude 공통 지침](AGENTS.md) · [현재 상태와 인수인계](docs/HANDOFF.md)

> 실행 한 번이면 이렇게 됩니다. 교육 세션 49건을 문헌 근거의 기준으로 점수화하고, 개편 규모를 A/B/C 등급으로 알려 줍니다. 회사 캘린더와 운영 행사에 맞춘 **2027 상반기 세션 16개**와 **교육 자료 초안 16개**를 만들고, 재무 실적으로 **개편 필요 예산**을 계산합니다. 담당자가 한 번 승인하면 팀 사본에 발행합니다.

### 노션에서 판정과 고칠 곳 확인

`python -m edurenew run --source notion --approve all --publish-notion`으로 발행하면 기존 세션 사본에 `판정`, `업데이트 필요`, `고칠 곳`, `새 버전(2027 초안)`, `검토 완료` 열이 없을 때 생성됩니다. `notion.allow_write`는 로컬에서만 켭니다.

- 판정이 '수정' 또는 '이전 버전 표시'이면 업데이트 필요를 체크하고, 판정 사유와 2027 초안의 변경 이력을 `☐` 문구로 표시합니다. 금액 표기는 재무 기록 참조 문구로 바꿉니다.
- 새 버전 열은 이번 실행에서 승인되어 발행된 2027 초안에 연결합니다. 기존 `다음 버전` 속성과 별도로 관리합니다.
- `검토 완료`는 담당자가 체크하며 에이전트는 값을 덮어쓰지 않습니다. 승인 0건이면 열 생성과 판정 기록도 실행하지 않습니다.
- 같은 결과를 다시 발행해도 새 행·댓글이 중복 생성되지 않고, 판정이 바뀌면 체크와 고칠 곳도 갱신합니다.

### 공통 캘린더 사본에 2027 일정 반영

원본 공통 캘린더는 공개 ICS로 읽기만 합니다. 쓰기는 본인 구글 계정에 만든 사본 캘린더에만 합니다.

1. Google Cloud 콘솔: 프로젝트 → Google Calendar API 사용 → OAuth 동의 화면(외부, 테스트 사용자에 본인) → 사용자 인증 정보 → OAuth 클라이언트 ID(데스크톱 앱). `.env`에 `GCAL_CLIENT_ID`·`GCAL_CLIENT_SECRET`.
2. `python tools/gcal_auth.py` → 브라우저에서 허용 → `.env`에 `GCAL_REFRESH_TOKEN` 저장(화면 출력 없음).
3. `python tools/gcal_bootstrap.py` → 사본 캘린더 생성, 원본 일정 67건 복사, `.env`에 `GCAL_COPY_ID` 저장.
4. 화면에서 '전체 승인하고 노션에 발행'을 누르면 노션 사본과 같은 승인 결과로 2027 회차가 캘린더 사본에 들어갑니다. CLI는 `gcal.allow_write: true`(로컬만) + `--publish-calendar`.

- 일정 ID는 `edurenew-<EDU-ID>`라 다시 발행하면 갱신되고, 이번 승인에서 빠진 회차의 에이전트 일정만 지웁니다. 원본에서 복사한 일정은 건드리지 않습니다.

## 1. 해결한 문제

- **판단 기준이 없다.** 교육 담당자(김헤슬)는 반기마다 개편하지만, 무엇이 낡았는지 감과 기억으로 판단합니다. 세션 DB·문서·GitHub·회고가 흩어져 있어 근거를 모으기도 어렵습니다.
- **부서가 끊겨 있다.** 교육 회차는 운영 행사(워크숍·해커톤·발표회)의 사전 준비로 배치되고, 비용은 재무 기록에 일정 ID(EVT-ID)로 남습니다. 그런데 교육 세션 DB에는 EVT-ID 칸이 없어 이 연결이 본문에만 있습니다.
- **같은 사고가 반복될 수 있다.** 5/23 워크숍(EVT-011)에서 Agent 반복 호출로 하루 API 한도를 소진해 오후 실습을 데모로 대체했습니다(OPS-024). 이후 운영 규정 OPS-035가 생겼지만, 실습 자료가 이 규정을 지키는지 점검하는 도구는 없습니다.

## 2. 핵심 기능

| 단계 | 하는 일 | 쓰는 데이터 |
| --- | --- | --- |
| 부서 간 연결 그래프 | 세션 본문의 EVT/OPS/EDU-ID와 날짜 언급("5/23 워크숍" → EVT-011)을 행사 기준일과 대조하고, 운영 문서의 역참조(OPS-035 → EDU-2026-H2-03)를 더함 | 교육 세션 본문, 운영 행사·문서 목록 |
| 하드 게이트 | ① 공식 마이그레이션 문서로 대체가 확정된 핵심 기술(LangChain AgentExecutor) ② **OPS-035**: API를 부르는 Agent 실습에 중단 조건·타임아웃·Trace가 없으면 점수와 무관하게 '수정' | GitHub 실습 저장소 코드·requirements, OPS-035 |
| 1차 노후도(내부 증거) | D1 시간(지식 반감기) · D2 실습(libyears, README 대체 안내) · D3 내용(QM 4.4, LLM 모드) · D4 무결성(ROT) · D5 회고(Kirkpatrick 1수준). **증거가 없는 차원은 0점이 아니라 '측정 안 함'**(미실시 회차, 회고가 덮지 않는 기간). 게이트와 같은 사실은 다시 감점하지 않음 | 세션 DB, 저장소, 회고·피드백 |
| 2차 동향 정합(외부 사건) | 공식 대체 선언·사내 기술 정책 신호. 공식 근거가 있을 때만 감점, 신호가 적으면 비중 자동 축소(w = 0.35 × c₂) | signals.json 스냅샷 |
| 조치·등급 | 유지 / 수정 / 이전 버전 표시 / 통합 / 확인 필요(삭제 없음, 11/21 결정). **등급 = 기존 회차의 수정·보완 강도만**. 신규·통합은 노헤슬 결정 안건, 확인 필요는 판정 보류로 따로 셈. 메타데이터 결함(속성 빈칸 등)은 점수 밖 정비 목록 | 판정 결과 |
| **다음 반기 세션·교육 자료 자동 생성** | 2026 하반기 최신 버전 → 2027 상반기 초안. 목요일 슬롯 16개(5/13 부처님오신날 제외), 발표회 직전 리허설 배치, 슬롯이 모자라면 통합. 세션마다 레코드(EVT-ID·이전 버전 비용 기록 ID, 금액 없음)와 교육 자료(왜 이 세션 · 변경 사항에서 만든 학습 목표+통과 기준 · 120분 배분표 · 과제 · OPS-035 체크리스트 · 변경 이력) | 세션·저장소·회고·운영 일정 |
| 행사 × OPS-035 경보 | 워크숍 직전 회차가 OPS-035 필수 항목을 못 지키면 **빨강 경보**(5/23 재발 지점) | 운영 일정, 게이트 결과 |
| 재무 연결 | 정기 교육 API 비용(월별 청구)으로 **개편 필요 예산 산출서**: 기준분 / 개편 증분 / 버퍼(가정) 3줄 + 다른 기준 반기 비교 + 산식에 쓰인 거래 ID. 판정 보류는 **산식에 쓰인 행**에 증빙·목적이 빠졌을 때만, 분류 차이는 금액이 확정이라 '정정 권고'. 행사 비용은 일정 ID별 표. 열람 권한 POL-003 준수(김헤슬은 교육 부서 기록만) | 회계 데이터(예산·거래·정산·지급예정·권한기준) |
| 검증·승인·발행 | 필수 속성·금액 노출·키 문자열·슬롯·선수 순서·초안 문구 누출·시간 합계·OPS-035 오적용을 코드로 검사, 실패하면 1회 재생성. 담당자 승인은 **기본 0건**(고른 것만 발행), 승인자는 김헤슬·노헤슬만. 확인 필요 회차는 승인 대상에서 제외. 원본은 읽기만 하고 outputs/ 사본에만 씀 | — |
| **노션에서 바로 읽고 쓰기** | `--source notion`: 팀 워크스페이스에 **복제한** 세션 DB를 노션 공식 API로 조회하고 본문 전문을 읽어 같은 파이프라인에 넣음(relation page id → EDU-ID 변환). `--publish-notion`: 승인된 2027 세션을 사본 DB에 행+본문(교육 자료)으로 쓰고, '수정'·'이전 버전 표시' 회차에 판정 근거 댓글. 같은 EDU-ID면 갱신(멱등), 해커톤 원본 ID면 거부, `allow_write` 꺼져 있으면 거부 | 노션 사본(교육 세션 DB) |
| **AI 동향 자동 수집 → 점수 → 자료 발전** | `tools/trend_collector.py`: 공식 출처만(GitHub releases, PyPI, 공식 마이그레이션 가이드 원문) 수집 → '지원 중단·이름 변경·대체' 문장에서 코드 심볼 추출(LLM 모드는 원문 인용 검증 통과분만) → `run --trends`로 2차 점수 근거에 병합. 감시 주제가 2곳 이상에서 나오면 다루는 2027 회차 자료에 '최신 동향 반영' 절(조치 유지→보완), 없으면 **신규 제안 후보** | 공식 릴리스 노트·문서 |
| **4명 알림 메일** | 실행 결과로 역할별 알림을 만들고(`messages.json`) `python -m edurenew remind`로 보냄. 김헤슬: 2027 회차 수업 14·3일 전 준비·확인 필요 / 박헤슬: 행사×OPS-035·슬롯 경보 / 이헤슬: 회계 결함·분류 정정(ID만, 승인 요청 없음) / 노헤슬: 예산 초과·개편 안건, 행사 3일 전까지 OPS-035 미해결이면 보고. **금액 없이 ID만**, 받는 사람이 볼 수 없는 재무 ID는 막음(POL-003), 같은 메시지는 다시 안 보냄. 기본은 미리 보기, `--send` + `messaging.allow_send` + 승인자 실행 + 승인된 결과일 때만 SMTP 발송 | 실행 결과, 권한 기준 |
| **MCP 서버** | `python -m edurenew.mcp_server`: `edurenew_run`·`session_verdict`·`notion_sessions`·`publish_notion` 도구. Claude Code·Claude Desktop에서 바로 호출(`.mcp.json` 포함) | — |

### 실제 데이터에서 찾은 것 (스냅샷 2026-11-27)

- **회계 분류 차이**: `TXN-2026-H1-001` "3월 교육 실습 API 사용료" 150,000원이 '개발 도구비'로 분류돼 있습니다. 분류 기준으로 집계하면 2026-H1 교육 API 비용이 475,000원, 예산 연결 기준이면 625,000원입니다.
- **목적·증빙 누락**: `TXN-2026-H1-019`(거래 내역 빈칸), `CLM-2025-H2-001`(증빙 참조 빈칸). 행사 비용인데 일정 ID가 빈 `PAY-2026-H2-003`.
- **버전 relation 누락**: `EDU-2026-H1-01` 본문은 2025 하반기 1·2회차를 합쳤다고 적었지만 `EDU-2025-H2-02`의 다음 버전이 비어 있습니다(본문 재사용 문장으로 4건 탐지). 다음 버전이 자기 자신을 가리키는 세션도 2건 있습니다.
- **OPS-035**: 2026 하반기 `edu-2026h2-langgraph-agent`(H2-08), `edu-2026h2-mini-hackathon`(H2-11)에서 타임아웃 설정을 찾지 못했습니다. `edu-2026h2-agent-loop`은 통과했지만 사용 키(교육용/행사용) 표기가 없어 보완 항목입니다.
- **약속하고 미반영된 회고(메타데이터)**: 10/27 "실습 저장소가 세션 속성에 안 보인다"에 "확인 후 수정 예정"이라고 답했지만 26H2-06·07·10은 여전히 빈칸입니다. 26H2-06은 README(`edu-2026h2-context-rag`)로 역채움할 수 있습니다.

### 현재 실행 결과 (`run --approve all`)

| 모드 | 판정 | 등급 |
| --- | --- | --- |
| 오프라인(키 없음, 규칙·템플릿) | 이전 버전 표시 26 · 유지 14 · 수정 2(H2-08·11, OPS-035 타임아웃) · 확인 필요 7(미실시 6, 커버리지 부족 1) | **B 0.234** |
| LLM(11/29, 보완 전 기록, OpenAI gpt-4o-mini) | 이전 버전 표시 26 · 유지 14 · 수정 3(H2-08·11 + H2-10) · 확인 필요 6(미실시 6) | **B 0.328** |
| LLM(11/30, D3 보완 후 팀원 실행 기록) | 이전 버전 표시 26 · 유지 15 · 수정 2(H2-08·11) · 확인 필요 6 | **B 0.234** |

- 11/29 보완 전에는 H2-10이 D3 때문에 ‘수정’으로 바뀌었지만, 정책 문장을 기술 노후화 근거로 오인한 사례였습니다. 11/30 팀원이 D3 기준과 인용 검증을 보완한 뒤 H2-10은 ‘유지’가 됐다고 기록했습니다([HANDOFF 14절](docs/HANDOFF.md#14-1130-한나claude-작업--판정-검증κ과-llm-d3-보완)). 위 LLM 수치는 팀원의 과거 실행 기록이며 이번 정리에서 LLM을 재호출하지 않았습니다.
- 노헤슬 결정 안건 2건(Fine-tuning+Serving 통합, GraphRAG 심화 신규 제안)은 두 모드 모두 같습니다.
- **예산 초과 288,602원**(2026-H1 기준: 기준분 588,235 + 개편 증분 18,382 + 버퍼 181,985 = 788,602원 vs 최근 편성 500,000원). 2026-H2 기준으로 보면 580,412원 — 기준 반기 선택이 결론을 크게 바꾸므로 둘 다 산출서에 실음
- 빨강 경보: 워크숍(가정 5/22) 직전 '미니 해커톤' 회차가 OPS-035 타임아웃 미충족

## 3. 실행 방법

```bash
pip install -r requirements.txt

# CLI (승인 기본값은 none = 발행 0건, 초안·리포트만 생성)
python -m edurenew run                                    # 점검 → 등급 → 2027 상반기 초안 → 승인 대기(0건 승인)
python -m edurenew run --approve all                      # 김헤슬이 전체 승인(확인 필요 회차는 자동 제외)
python -m edurenew run --reject EDU-2027-H1-06="실습 저장소 링크를 본문 맨 위에" --approve all   # 반려 → 그 세션만 재생성
python -m edurenew run --override EDU-2026-H2-10=유지:"저장소 확인함" --approve all             # 판정 뒤집기(changelog 기록)
python -m edurenew run --user 이헤슬 --budget 700000      # 재무 담당자 시점: 전체 열람, 승인 권한 없음(검토본)
python -m edurenew run --inject-missing-evidence TXN-2026-H1-002 --approve all                  # 검증용 결함 주입

# 노션에서 바로 (NOTION_TOKEN + config.yaml notion.sessions_db 필요)
python tools/notion_bootstrap.py --parent <integration을 연결한 내 노션 페이지 URL>   # 사본이 없을 때: 세션 49 + 운영 행사·문서 DB 생성
python tools/notion_bootstrap.py --ops-only --parent <같은 페이지>                     # 기존 세션 사본에 운영 행사·문서 DB만 추가(config notion.events_db·ops_db)
python tools/notion_bootstrap.py --docs-only --sync-ops --parent <같은 페이지>         # 교육·지식 문서 DB(54건) 추가 + 운영 문서 36건·행사 날짜 채우기(config notion.knowledge_db)
python tools/build_docs_snapshot.py                                                     # 공개 원본 노션의 교육·지식 문서 54건·운영 DB 45건을 스냅샷으로(읽기 전용)
python -m edurenew run --source notion --approve all
python -m edurenew run --source notion --finance sheet --approve all   # 세 부서 모두 원본에서: 세션·운영(노션 사본) + 재무(회계 시트, 읽기 전용)
python -m edurenew run --source notion --approve all --publish-notion    # notion.allow_write: true(커밋본은 false)일 때 사본에 쓰기

# 4명 알림 메일 (주소·SMTP는 .env의 MAIL_*·SMTP_*, .env.example 참고)
python -m edurenew remind                           # 실제 한국 날짜 기준 미리 보기(보내지 않음)
python -m edurenew remind --today 2027-02-25 --ledger .cache/reminders/demo-sent.json          # 시연 날짜 미리 보기
python -m edurenew remind --today 2027-02-25 --ledger .cache/reminders/demo-sent.json --send   # 실제 발송(로컬 allow_send: true, 승인자). 같은 기록으로 재실행하면 추가 발송 없음

# AI 동향 수집 → 반영
python tools/trend_collector.py              # → data/live/trends.json (공식 출처, 수집일·URL 기록)
python -m edurenew run --trends data/live/trends.json --approve all

python -m edurenew.mcp_server                # MCP 서버(stdio) — pip install "mcp>=2"
streamlit run app.py      # 화면
python -X utf8 -m pytest -q  # 11/30: 47 passed, 1 skipped(MCP 미설치). 네트워크 없이 실행
```

- 결과 폴더: `outputs/run-<스냅샷 해시>-<실행 입력 해시>/` — 사용자·예산·승인·반려가 다르면 다른 폴더(이전 결과 보존), 같으면 같은 폴더·같은 내용(멱등)
  - `report.md` 담당자 리포트 · `sessions_2027-H1.json` 세션 레코드 · `materials/*.md` 교육 자료 초안
  - `changelog.md`(승인자·판정 뒤집기) · `archive_marks.json`(이전 버전 표시) · `issues_for_github.md`
  - `trace.jsonl`(노드별 실행·재생성·LLM 호출·검증 실패) · `run.json`(실행 입력)
- **LLM 모드(선택)**: `.env`에 `ANTHROPIC_API_KEY` 또는 `OPENAI_API_KEY`(모델은 `EDURENEW_MODEL`)를 넣으면 ① D3 내용 판정 ② 교육 자료 본문(JSON)을 LLM이 씁니다. 키가 없거나 `EDURENEW_LLM=offline`이면 규칙·템플릿 모드로 끝까지 동작하며, 교육 자료에는 '작업지시서(오프라인 템플릿)'라고 표시됩니다. 금액·일정 계산은 어느 모드에서도 LLM에 맡기지 않습니다.
- **화면에서 노션 발행**: 정인 PC 테스트는 로컬의 `require_separate_publish: true`와 `notion.publish`로 입출력 사본을 분리합니다. 이 규칙은 한나의 기존 사본 설정에는 강제하지 않습니다. 분리 모드는 승인 초안·판정·댓글·연결·문서 판정을 발행 사본에만 기록하며 승인 안내는 본문 뒤에 덧붙입니다. 확인 필요·검증 실패 초안은 제외하고 실패 시 같은 승인 결과로 재시도합니다. 개인 주소와 로컬 에이전트 지침은 Git에서 제외합니다. [범위·설정·검증](docs/NOTION_PUBLISH.md).
- **행사 직전 수업 배치**: 선수 수업이 앞에 남는 경우에만 수업을 교환합니다. 먼저 배치한 다른 행사의 수업도 보존하며, 조건을 만족할 후보가 없으면 순서를 깨는 대신 경고합니다. 이동한 Agent 수업에도 OPS-035 검사를 적용합니다.
- **노션 실습 저장소 입력**: 수집 대상 조직의 GitHub 저장소 전체 URL도 저장소 이름과 동일하게 읽습니다(`.git`·끝 슬래시·쿼리·앵커 포함). 다른 조직이나 호스트의 동명 저장소로 대체하지 않습니다. 저장소 매칭이 복구되면 깨진 링크 오감점과 OPS-035 검사 누락을 방지합니다. 노션 원문 속성은 바꾸지 않습니다.
- **스냅샷 갱신**: `python tools/build_repo_snapshot.py <clone 폴더>`로 GitHub 실습 저장소 스냅샷을 다시 만듭니다. Notion·회계 데이터는 `data/snapshot/`에 수집일과 출처를 적어 고정했습니다.
- **Windows 메일 자동 실행**: [메일 설정·예약 실행·검증 결과·한나 시연 절차](docs/REMINDERS.md)를 따릅니다. 현재 개발 PC에는 매일 한국 시간 오전 9시 작업을 등록했고, 로그인 상태에서 실행하며 놓친 실행은 사용 가능해진 뒤 처리합니다. 승인된 결과 폴더를 고정해서 읽으므로 커리큘럼이 바뀌면 연결 경로도 갱신해야 합니다. 다른 PC에는 별도로 등록합니다. macOS(한나 시연 PC)는 `tools/register_reminders_mac.sh`(launchd)로 등록합니다([4-1절](docs/REMINDERS.md#4-1-macos-매일-자동-실행-한나-시연-pc)).

## 4. AI와 5기 세션 주제 적용

| 5기 세션 주제 | 적용 위치 (구현된 범위만) |
| --- | --- |
| LangGraph (StateGraph, `interrupt`, 조건부 엣지, Command) | `edurenew/graph.py`: 7노드. validate 실패 → renew_copy 1회 재시도, human_review는 `interrupt`로 승인을 받고 반려하면 `Command(goto=...)`로 해당 세션만 재생성 |
| LLM 구조화 출력 + 환각 차단 | `scoring.llm_d3_judgements`, `materials._llm_body`: JSON 출력만 받고 **인용 구절이 원문 부분문자열인지**, 시간 합계가 맞는지 코드로 검증. 실패하면 버리고 규칙 결과 사용(테스트로 가짜 인용 폐기 확인). 11/29 실호출 40회에서 D3 판정 36건 채택 |
| Harness·Loop Engineering / AgentOps | 서비스 자신에게 OPS-035 적용: `recursion_limit` 25, LLM 호출 상한 120회(초과 시 템플릿으로 내려가고 기록), timeout 60초·max_retries 2, 프롬프트+모델 해시 캐시, temperature 0, `trace.jsonl` |
| 컨텍스트 엔지니어링 | 노드마다 필요한 근거만 주입(본문 발췌, README 일부, 회고, 변경 사항). 원문 초안 문구('준비 중' 등)는 걸러서 넣음 |
| 평가·LLMOps | 부서 간 연결 추출 재현율(보고서가 확인한 정답 세트 10건), 가중치·반감기 ±50%·수정 기준 45/75 민감도, 회귀·실패 경로 테스트 48개(11/30: 47 통과, MCP 미설치로 1개 건너뜀). 메일 지연 실행·동시 발송·일부 SMTP 실패·발송 기록 보존 포함 |
| MCP | `edurenew/mcp_server.py`(mcp 2.x `MCPServer`, 1.x면 FastMCP): 파이프라인·판정 조회·노션 읽기·노션 쓰기를 도구로 노출. 노션 공식 MCP 서버와 함께 붙이면 Claude가 노션과 EduRenew를 한 대화에서 다룸 |
| 외부 지식 갱신(RAG 성격) | 동향 수집기가 공식 문서 원문을 가져와 인용 단위로 근거를 붙이고, 그 근거로만 2차 점수를 바꿈 |

## 5. 시연 순서 (3분 남짓, 화면 기준)

준비: `python tools/reset_demo.py --yes`로 노션 사본·캘린더 사본을 발행 전 상태로 되돌린다(미리 보기는 `--yes` 없이). `streamlit run app.py`, 노션 사본 세션 DB와 구글 캘린더 '공통 일정 (EduRenew 사본)'을 옆에 띄워 둔다. macOS python.org 파이썬은 `SSL_CERT_FILE=$(python -m certifi)`가 필요하다.

1. **0:00 점검 실행**: 사이드바 세션 데이터 `notion`, 'AI 동향 수집본 반영' 체크 → **점검 실행**. 노션 사본에서 세션 49·운영 행사 21·운영 문서 36·교육·지식 문서 54건을 읽고 등급 **B 0.234**, 수정 2(H2-08·11, OPS-035), 이전 버전 27(26H1-12는 후속이 없지만 저장소의 FastMCP 때문에), 유지 13(그중 5건은 '유지(참고·미편성)'), 확인 필요 7. 동향 체크를 끄면 이전 버전 26·유지 14. "판정할 근거가 없는 회차는 숨기지 않고 보류로 남깁니다."
2. **0:40 세 부서 연결**: 빨강 경보 — 5/22 워크숍(가정) 직전 '미니 해커톤' 회차가 OPS-035 타임아웃 미충족(5/23 한도 소진 재발 지점). 2027 상반기 초안 탭의 `EDU-2027-H1-11` 자료에 timeout 목표·통과 기준·체크리스트.
3. **1:10 AI 동향**: 공식 출처(GitHub 릴리스·PyPI·마이그레이션 가이드)와 The Rundown AI 51건 → 기술 신호 19(예: `FastMCP → MCPServer`, URL·인용), 신규 주제 '구조화 출력'은 다루는 회차가 없어 제안 교육자료 초안(`materials/proposals/`, 노헤슬 안건).
4. **1:40 예산**: 재무 연결 탭 — 기준분·개편 증분·버퍼, **예산 초과 288,602원**, TXN-2026-H1-001 분류 정정 권고.
5. **2:10 승인·발행**: 승인·발행 탭 → **전체 승인하고 노션에 발행**(약 1~4분, 누르는 동안 화면을 건드리지 않는다). 성공 문구 두 줄: "노션 사본 발행 완료 · 새 초안 12건 · 세션 판정 49건 · 문서 판정 54건", "캘린더 사본 반영 · 2027 회차 12건". 노션에 `판정`·`업데이트 필요`·`고칠 곳`·`새 버전(2027 초안)` 열과 2027 초안 행이 생기고, 캘린더에 3/4~6/17 회차가 생긴다.
6. **2:40 알림 메일**: `python -m edurenew remind --today 2027-02-25 --ledger .cache/reminders/demo-sent.json` 미리 보기(역할별 8건) → `--send`로 발송 → 같은 명령 재실행 시 0건. 실제 발송은 `.env`의 SMTP·`MAIL_TO_*`와 로컬 `messaging.allow_send: true`가 필요하다([한나 PC 적용 순서](docs/REMINDERS.md#6-한나가-시연-pc에-적용할-순서)).

- 클라이맥스 대안(CLI): `--inject-missing-evidence TXN-2026-H1-002` → 예산 판정만 '보류', 세션 판정·교육 자료는 그대로. `--user 이헤슬` → 전체 비용은 보이지만 승인 0건.
- 시연 뒤 `python tools/reset_demo.py --yes`로 다시 되돌린다. 판정 댓글은 노션 API로 지울 수 없어 남으며, 같은 회차·판정 댓글이 있으면 새로 달지 않는다.
- 노션·인터넷이 안 되면 세션 데이터 `snapshot`으로 같은 흐름(발행 위치 '로컬 파일')을 진행한다.

## 6. 데이터와 한계

- 출처: Notion 교육·지식관리부(세션 49건)·운영·기획부(행사·문서, OPS-022·024·025·033·035), GitHub `not-hateslop-inc` edu-* 저장소 24개, 회계 데이터(예산·거래·정산·지급예정·권한기준). 모두 읽기 전용으로 수집했고 수집일은 각 파일에 적었습니다.
- 교육·지식 문서 54건(과제 안내문 24·개념 정리 12·사전 준비 7·회의록 5·회고 3·커리큘럼 개요 3)과 운영 문서 36건·운영 행사 9건은 본문 전문까지 `data/snapshot/knowledge_docs.json`·`ops_docs.json`에 있습니다(11/30). 교육 문서도 판정합니다: 회의록·회고·커리큘럼 개요는 근거 자료, 나머지는 관련 세션 판정을 따르되 대체된 기술을 다루면 '수정'. 스냅샷의 세션 본문은 핵심 문장만 발췌했습니다. `--source notion`이면 세션(본문 전문)·운영 행사·운영 문서·교육 문서를 노션 사본에서 읽고, `--finance sheet`면 회계 시트를 바로 읽습니다. 저장소·회고는 스냅샷입니다. 회계 시트 모드는 교육·운영 부서 행 전체를 읽어 스냅샷(손으로 고른 부분집합)보다 행이 많지만, 현재 결과(예산 초과 288,602원)는 같습니다. 시트 열 구조가 바뀌면 멈추고 알립니다.
- **실제 LLM 실행은 과거 기록과 구분합니다.** 12/1 보완된 사본 비교 실행은 새 호출 59회, 이후 같은 문제 사례 5건을 예시 전·예시 후·로직 변경 후 각각 점검했습니다(새 호출 합계 15회). 응답 캐시는 `.cache/`에만 있고 저장소에는 없습니다. 프롬프트가 바뀌면 캐시도 달라집니다.
- **D3 원문 근거 선택**: 자유 인용 방식은 예시 전후 모두 0/5건 채택이었습니다. 이후 코드를 고쳐 원문 후보 ID를 선택하게 하고 판정에서 점수를 계산합니다. 과거·이력 후보를 제외하고 공식 신호와 맞지 않는 감점은 막습니다. 제품 사유도 제공된 원문·신호에서 작성해 ‘대체됨’을 ‘사용 불가’로 과장하지 않습니다. 수정 후 같은 5건의 새 호출은 **1/5건 채택**, 4건은 미채택입니다. 부분 개선이며 전체 정확도 개선을 입증한 것은 아닙니다. [최신 사례 점검](data/eval/d3_indexed_20261201.json)·[변경과 한계](docs/EVALUATION.md#원문-후보-id-방식으로-판정-로직-변경).
- **12/1 이용자 검토 10건: 일치율 50%, κ=0.1379**(우연 일치율 0.42). 윤정인 판단은 유지 6·수정 4, 고정한 오프라인 시스템은 유지 7·확인 필요 3입니다. AI 요약·선택지를 본 검토이며 독립 평가나 LLM 정확도 측정이 아닙니다. 교육 구성·실습 운영·상태 정비 의견과 기술 노후화 판정이 섞였고, 상태 정비에 적용한 날짜도 시스템 기준일 11/27과 다릅니다. 불일치 5건을 전부 AI 오류로 해석하지 않습니다. [라벨](data/eval/labels_yoon_holdout.csv)·[결과](data/eval/kappa_yoon_20261201.json)·[재현과 한계](docs/EVALUATION.md). 과거 AI 검토의 κ=1.00과 별개입니다.
- **이용자 예시 적용**: 먼저 승인한 2건은 D3 참고 예시, 새 교육 구성·실습 보완 3건은 자료 생성 예시, 상태 의견은 정비 목록으로 구분합니다. ‘수정’을 D3 노후화 점수로 바꾸거나 예정 수업을 자동 완료 처리하지 않습니다. 평가 후 이 10건도 예시 기록에 포함했으므로 같은 표본의 사후 일치도를 독립 성능으로 주장하지 않습니다. 자료 생성 예시의 실제 LLM 효과는 미검증입니다. 이후 사용자 요청으로 승인된 보완 안내와 근거 검토 결과를 정인 발행용 사본에 반영하고 읽기용 DB 보존을 확인했습니다.
- 민감도에서 판정이 바뀌지 않는 것은 '수정'이 점수가 아니라 게이트·다음 버전 관계로 정해지기 때문입니다. 점수는 우선순위 정렬·설명용입니다.
- 2027 상반기 운영 행사 일정은 아직 받지 못해 지난 반기 같은 종류 행사 시기를 **가정값**으로 썼습니다(박헤슬 확인 필요).
- 동향 수집본 `data/live/trends.json`(11/29 수집, 수집일 표기 2026-12-03)은 GitHub 릴리스 6개 저장소·PyPI 8개·공식 마이그레이션 가이드 3개, 모두 17곳에서 실패 없이 모은 것입니다. 이 수집본으로 실행하면 `FastMCP → MCPServer`(MCP Python SDK 2.x) 신호가 2026 상반기 MCP 회차(H1-11·12)의 2차 점수 근거로 잡힙니다. 릴리스 노트의 PR 목록 줄처럼 내부 정리를 뜻하는 'remove'는 오탐이라 걸러 냅니다(docs/TRENDS.md 6절).
- 규칙 추출은 한 단어 심볼(Context 등)을 버려 잡음을 줄였지만 오탐이 남을 수 있습니다. 근거 인용과 URL을 리포트에 함께 실어 사람이 확인합니다. pypistats·Thoughtworks Radar는 쓰지 않습니다.
- 노션 연동은 11/29 실제 사본에서 실행했습니다. `tools/notion_bootstrap.py`로 만든 사본(세션 49 · relation 102)에서 `--source notion` 판정이 스냅샷과 같고, `--publish-notion` 두 번째 실행은 새 행·댓글 0건(멱등)입니다. 두 번째 실행은 본문 블록을 하나씩 지우고 다시 써서 API 호출이 500회가 넘습니다. 손으로 복제한 사본은 속성 이름이 다르면 `config.yaml notion.property_map`으로 맞춥니다. 판정 댓글은 회차·판정이 같으면 다시 달지 않습니다(11/29 시험 중 한 번 생긴 중복 29건은 노션 API로 지울 수 없어 화면에서 지워야 합니다). 링크 쓰기는 사본을 결과물로 보고 덮어씁니다(사람이 손으로 고친 relation도 바뀜).
- macOS의 python.org 파이썬은 인증서가 없어 노션·시트·GitHub 호출이 `CERTIFICATE_VERIFY_FAILED`로 실패할 수 있습니다. `Install Certificates.command`를 실행하거나 `SSL_CERT_FILE=$(python -m certifi)`를 붙입니다. 실패하면 스냅샷 모드로 진행합니다.
- 만들지 않은 것(plan §5·§7·§9): 공통 캘린더 연동('일정 검증 불가' 표시), '실행 미검증' 라벨, 이전 사본으로 되돌리기. 채용관리 데이터는 교육 개편과 연결 근거가 없고 개인정보 위험이 있어 쓰지 않습니다(plan §5).
- 반감기 H, 가중치, 등급 임계값(0.15/0.35), 버퍼 30%는 문헌 수치가 아니라 `config.yaml`의 가정값이며 보정 대상입니다.

## 근거 문헌

- [CIPP 평가 모델](https://en.wikipedia.org/wiki/CIPP_evaluation_model)
- [QM Higher Ed Rubric](https://qualitymatters.org/qa-resources/rubric-standards/higher-ed-rubric)
- [ROT 콘텐츠](https://www.smashingmagazine.com/2015/06/dealing-with-redundant-out-of-date-trivial-rot-content/)
- [지식 반감기](https://en.wikipedia.org/wiki/Half-life_of_knowledge)
- [libyears (CHAOSS)](https://chaoss.community/kb/metric-libyears/)
- [ATD 콘텐츠 정리](https://www.td.org/atd-blog/spring-cleaning-for-l-d-keeping-updating-or-eliminating-content)
- [APM RAG status](https://www.apm.org.uk/blog/rag-status-a-tool-not-a-weapon/)
- [LangChain v1 마이그레이션](https://docs.langchain.com/oss/python/migrate/langchain-v1)

PR·개선 제안을 환영합니다. 검토 담당: (팀원 GitHub 아이디 기입 예정)
