# CLAUDE.md — EduRenew (팀 정한대로 · 제1회 홍철톤)

Claude Code가 이 저장소에서 작업할 때 따르는 규칙이다. 배경·결정·남은 일은 **`docs/HANDOFF.md`를 먼저 읽는다.** AI 동향 수집 작업은 **`docs/TRENDS.md`**(출처·판정 기준·반영 방식·다음 작업).

## 프로젝트 한 줄
교육 세션 49건을 교육·운영·재무 세 부서 근거로 점수화하고, 2027 상반기 세션 16개와 교육 자료 초안을 자동 생성해, 담당자 승인 후 팀 사본에 발행하는 LangGraph 에이전트.

## 자주 쓰는 명령
```bash
pip install -r requirements.txt            # LLM 모드면 pip install anthropic 추가
python -m pytest -q                        # 11/30: 47 passed, 1 skipped(MCP 미설치) — 작업 전후 항상 실행
EDURENEW_LLM=offline python -m edurenew run --approve all   # 기대: 등급 B (0.234) · 예산 초과 288,602원 · 승인 12건
python -m edurenew run --approve all       # LLM 모드(.env 키): 등급 B (0.328) · 수정 3 · 승인 13건 (11/29 OpenAI)
python -m edurenew run --approve all --inject-missing-evidence TXN-2026-H1-002   # 예산만 '보류'
python -m edurenew run --user 이헤슬        # 승인 0건(검토본)
python -m edurenew run --trends data/live/trends.json --approve all   # 동향 반영
python tools/notion_bootstrap.py --parent <내 노션 페이지 URL>         # 스냅샷으로 노션 사본 DB 생성(relation 포함)
python -m edurenew run --source notion --approve all                  # 노션 사본(NOTION_TOKEN, notion.sessions_db)
python -m edurenew run --source notion --finance sheet --approve all # 세 부서 모두 원본에서: 세션·운영(노션 사본) + 재무(회계 시트, 읽기 전용)
python tools/notion_bootstrap.py --ops-only --parent <같은 페이지>      # 기존 사본에 운영 행사·문서 DB만 추가
python tools/trend_collector.py                                       # 동향 수집(인터넷)
python -m edurenew remind                                          # 실제 한국 날짜, 기본 미리 보기
python -m edurenew remind --today 2027-02-25 --ledger .cache/reminders/demo-sent.json [--send]  # 시연은 별도 기록. 발송은 allow_send + .env 필요
python -m edurenew.mcp_server                                         # MCP 서버
streamlit run app.py
```

## 반드시 지킬 것
- **원본은 읽기 전용.** 해커톤 Notion·GitHub `not-hateslop-inc/edu-*`·회계 구글 시트에는 쓰지 않는다. 쓰기는 `outputs/` 또는 팀 워크스페이스에 **복제한 노션 사본**에만.
- **비밀값 커밋 금지.** `NOTION_TOKEN`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`는 `.env`(gitignore됨)에만. `.env.example`에는 키 이름만.
- **금액·일정 계산은 LLM에 맡기지 않는다.** LLM 출력은 JSON + 원문 인용 검증(부분문자열) 통과분만 채택, 실패하면 규칙 결과로 대체.
- **삭제 대신 '이전 버전 표시'** (11/21 팀 결정). 판정 종류: 유지 / 수정 / 이전 버전 표시 / 통합 / 확인 필요.
- **증거가 없으면 0점이 아니라 '측정 안 함'.** 메타데이터 결함(속성 빈칸)은 점수 밖 정비 목록.
- 임의 상수는 `config.yaml`에 두고 주석으로 출처(문헌/사내 자료/가정)를 적는다.
- 사용자 대상 문서·리포트·자료는 한국어. 쉬운 말, 짧은 문장.
- 기능을 바꾸면 테스트를 추가하고, README의 "현재 스냅샷 실행 결과"·시연 순서가 실제 출력과 맞는지 확인한다.

## 코드 지도
| 파일 | 역할 |
| --- | --- |
| `config.yaml` | 기준일·가중치·반감기·등급 임계값·캘린더·재무·LLM 설정 |
| `edurenew/snapshot.py` | `data/snapshot/` 적재, 결함 주입, 입력 해시 |
| `edurenew/links.py` | EVT/OPS/EDU-ID·날짜 언급으로 부서 간 연결, 정답 10건 재현율 |
| `edurenew/scoring.py` | 게이트(마이그레이션·OPS-035), D1~D5, 2차 정합, 조치 결정, LLM D3, 민감도 |
| `edurenew/curriculum.py` | 2027-H1 16회차 배치, 행사 정렬, 등급, 경보 |
| `edurenew/finance.py` | 회계 결함, 교육 API 비용, 예산 산출서(기준분/증분/버퍼), 열람 권한 |
| `edurenew/materials.py` | 세션 레코드·교육 자료(LLM JSON 또는 템플릿) |
| `edurenew/validate.py` | 금액·키·초안 문구·시간 합계·OPS-035 오적용·선수 순서 검사 |
| `edurenew/llm.py` | .env 로드, anthropic/openai/offline, 캐시, 호출 상한 |
| `edurenew/graph.py` | LangGraph 7노드 + interrupt 승인 |
| `edurenew/publish.py`, `report.py` | outputs/run-…/ 발행, 리포트 |
| `edurenew/__main__.py`, `app.py` | CLI, Streamlit |
| `edurenew/notion_api.py`·`notion_source.py`·`notion_sink.py` | 노션 공식 API 클라이언트, 사본 읽기(`--source notion`), 승인분 쓰기(`--publish-notion`) |
| `edurenew/notion_ops.py` | 운영 행사(EVT)·운영 문서(OPS) 노션 사본 생성·읽기, 세션↔행사·OPS·비용 ID 연결 |
| `edurenew/finance_sheet.py` | 회계 구글 시트 바로 읽기(`--finance sheet`, 열 위치 맞춤) |
| `tools/notion_bootstrap.py` | 스냅샷 49건으로 노션 사본 DB 생성(손 복제 대신, relation을 사본 안에서 연결) |
| `edurenew/trends.py`, `tools/trend_collector.py` | 공식 출처 동향 수집·추출, 2차 점수 병합, 커리큘럼·자료 반영 |
| `edurenew/messages.py` | 4명 알림 메일: 역할별 메시지 생성(발행 때 messages.json), 검사(금액·키·POL-003), 미리 보기·SMTP 발송·중복 기록 |
| `tools/register_reminders_mac.sh`·`tools/run_reminders.sh` | macOS(launchd) 매일 예약 실행 등록·실행. Windows 스크립트와 같은 조건 |
| `tools/register_reminders.ps1`·`tools/run_reminders.ps1` | Windows 매일 예약 실행 등록·실행. 승인 결과 경로 고정, 실제 한국 날짜, 오프라인 LLM, 로그 저장 |
| `docs/REMINDERS.md` | 메일 설정·등록·실행·중지·검증 결과와 한나 시연 PC 적용 순서 |
| `edurenew/mcp_server.py`, `.mcp.json` | MCP 도구 노출 |
| `tests/` | 파이프라인·노션(가짜 응답)·동향(픽스처)·MCP·재무 시트·메일 48개(47 통과, 1 건너뜀) |

## Git
- 작업 브랜치: `feat/edurenew-agent` (PR #1 → `main`). `main`에 직접 커밋하지 않는다.
- 커밋 메시지 끝에:
  ```
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```
- PR 본문 끝에 `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
