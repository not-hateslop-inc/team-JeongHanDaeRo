# 커리큘럼·교재 근거 전수 감사

검토일: 2026-12-02. 대상은 앞서 실제 LLM으로 생성한 16개 교재 전부다. 원문은 같은 날 개발용 Notion 사본에서 실제로 읽어 저장한 입력이다. 이번 감사에서 Notion을 다시 읽거나 외부에 수정본을 발행하지 않았다.

## 결론과 앞선 설명의 정정

앞선 16건의 “검증 통과”는 JSON 형식·인용 후보 존재·시간 합계 등의 검사였다. 기술 설명의 진위, 인용과 주장의 관계, 목표·실습·평가의 연결을 전부 확인한 결과가 아니었다. 이를 교육적으로 검증한 것처럼 설명한 것은 잘못이다. 통합의 교육적 적절성을 사용자에게 넘긴 설명도 철회한다.

정규 수업의 자동 통합을 제거했다. 최신 반기 17개에서 상반기와 맞지 않는 하반기 회고 1개만 제외해 정규 16개를 보존한다. GraphRAG 심화는 8건의 수요가 있으나 정규 수업을 대체할 근거가 없어 미배치 제안으로 분리한다. 새 본문은 원문·공식 출처를 대조한 설계서로 다시 작성했다.

## 원래 무엇을 근거로 만들었나

- `materials._evidence`: 이전 수업 본문, 연결된 과거 문서 일부, 기존 저장소 README, 피드백, 코드가 만든 변경 지침을 입력했다.
- `materials._llm_body`: 원문의 비어 있지 않은 앞부분에서 인용 후보를 만들었다. 제목이나 “이전 수업 …” 안내문도 후보에 들어갔고, 그 인용을 선택했다는 이유만으로 무관한 설명·목표·과제가 채택될 수 있었다.
- 등록된 공식 웹사이트는 동향 수집·심볼 추출에 사용했다. 그 페이지 전문을 모든 교재의 기술 근거로 검색·대조하는 과정은 없었다. URL을 붙이는 것과 그 문서로 설명을 검증하는 것은 달랐다.
- 따라서 “등록 웹사이트와 기존 자료를 충분히 검증해 16개를 썼다”는 주장은 성립하지 않는다. 과거 교재는 수업의 목적·사례를 이해할 자료이며, 기술 설명의 정답으로 취급해서는 안 된다.

## 이번 작성 방식의 근거

사내 원문은 교육 목적·선수 관계·업무 사례·정책의 근거로만 쓴다. 기술 설명은 공식 기술 문서 또는 원 연구로 별도 대조한다. 피드백은 수요의 근거로 쓰며 기술 사실이나 신규 수업 전체의 타당성을 증명하는 데 쓰지 않는다.

학습 설계는 [CMU의 목표·평가·활동 정렬](https://www.cmu.edu/teaching/designteach/design/assessments.html)과 [관찰 가능한 목표 작성](https://www.cmu.edu/teaching/designteach/design/learningobjectives.html)을 기준으로 한다. 각 수업은 수행 목표 → 그 수행을 연습하는 실습 → 수행 증거를 확인하는 통과 기준으로 연결했다. 이 기준은 설계의 검토 근거이며 교육 효과를 실험으로 입증했다는 뜻은 아니다.

120분 배분은 사내 EDU-2026-H2-01 권장 비율 10/25/15/40/10%를 적용한 12/30/18/48/12분이다. 목표와 무관한 임의 성능 합격선을 만들지 않는다. 기술 근거가 없는 주제는 강의 본문을 생성하지 않고 설계 보류로 남긴다.

기존 감시 목록의 MCP·LangChain 마이그레이션 문서를 다시 확인했고, 아래 GraphRAG·검색·LoRA·API·교수 설계 출처 등은 **이번 감사에서 새로 보강한 근거**다. 이전 생성 때 사용했다고 소급해 주장하지 않는다.

## 앞선 교재 16개를 각각 대조한 결과

번호는 감사 전 발행·생성본의 번호다. 수정본은 MCP 보안 복원과 심화 분리로 번호가 달라진다. 원문 ID로 대조한다.

| 이전 번호 | 수업 | 감사 후 판단 |
| --- | --- | --- |
| 01 | 오리엔테이션 | 주제 유지 / 본문 재작성 |
| 02 | 개발환경·API 기초 | 주제 유지 / 평가 수정 |
| 03 | 최소 Agent Loop | 안전장치 보완 / 목표·시간 수정 |
| 04 | Playwright MCP + MCP 보안 통합본 | 통합 취소 / 두 수업 분리 |
| 05 | Context Engineering·RAG | 보완 판정 근거 취소 / 주제 유지 |
| 06 | Hybrid Search·Reranker | 메타데이터 정비 분리 / 주제 유지 |
| 07 | LangChain·LangGraph | 명시적 안전 설정 수정 / API 오탐 제거 |
| 08 | GraphRAG·LLM Wiki | 주제 유지 / 비교 평가 보강 |
| 09 | Agent 평가·LLMOps | 주제 유지 / 수량 기준 오류 수정 |
| 10 | Transformer·Hugging Face | 주제 유지 / 임의 합격선 제거 |
| 11 | 미니 해커톤 | 안전 설정 수정 / 검증 항목 구체화 |
| 12 | Fine-tuning·LoRA | 주제 유지 / 개념·비교 수정 |
| 13 | Model Serving·Adapter | 주제 유지 / 계약·가정 분리 |
| 14 | 신규 GraphRAG 심화 | 정규 편성 취소 / 별도 제안 재작성 |
| 15 | Agent Orchestration | 주제 유지 / 필수 과제 범위 수정 |
| 16 | 발표 리허설 | 주제 유지 / 증거 중심 평가 |

### 이전 01. 오리엔테이션

- 기존 조치: 유지. 감사 후: **주제 유지 / 본문 재작성**.
- 사내 근거: `EDU-2026-H2-01` — “Agent가 언제 멈추고, 실패하면 어떻게 되고, 무엇을 했는지 기록이 남는지 설명할 수 있다”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 원문은 반기 목표·학습 경로 안내다. 생성본은 뒤에서 배우는 Agent Loop 구현과 환경 구축을 필수 실습으로 앞당겼고, GraphRAG를 그래프 시각화 중심으로 설명했다.
- 다시 작성한 내용과 판단: 업무의 입력·출력·종료·증거와 수업 경로를 연결한다. 구현 과제를 앞당기지 않는다.
- 기술 대조: [LangGraph Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: 반기 목표를 관찰 가능한 결과물에 연결한다 → 자신의 업무 예에 필요한 입력·출력·종료·증거를 적고 대응 수업을 표시한다.
  - g2: 데이터·도구·승인 경계를 구분한다 → 제시한 사례의 읽기·쓰기·외부 전송을 나누고 승인 지점을 표시한다.
  - g3: 선수 수업과 학습 경로를 설명한다 → 환경→기본 Loop→검색·MCP→통합·평가 순서를 설명하고 준비 항목을 적는다.

### 이전 02. 개발환경·API 기초

- 기존 조치: 유지. 감사 후: **주제 유지 / 평가 수정**.
- 사내 근거: `EDU-2026-H2-02` — “환경을 맞추고 API를 호출하는 것에서 끝나지 않고”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 환경·API·비밀값 관리 목표를 제시했으나 통과 기준은 SKILL.md 작성에 치우쳤다. 실제 만들지 않은 2027 저장소 이름도 조립했다.
- 다시 작성한 내용과 판단: 가상환경 재현, API 성공·실패 기록, 비밀값 없는 설정 사본을 목표별로 평가한다. 기존 저장소만 참고로 표시한다.
- 기술 대조: [Python 가상환경](https://docs.python.org/3/tutorial/venv.html) · [OpenAI Python SDK](https://github.com/openai/openai-python).
- 목표별 통과 기준:
  - g1: 실습을 독립 환경에서 재현한다 → 개인 작업 사본의 실행 명령·Python 및 패키지 버전과 종료 결과를 기록한다.
  - g2: 비밀값과 공개 설정 예시를 구분한다 → .env는 제외하고 .env.example에 키 이름만 남긴 결과를 제시한다.
  - g3: API 응답과 사용량·오류를 관찰한다 → 응답 내용과 사용량 필드를 구분하고 인증 오류 처리 방법을 설명한다.

### 이전 03. 최소 Agent Loop

- 기존 조치: 보완. 감사 후: **안전장치 보완 / 목표·시간 수정**.
- 사내 근거: `EDU-2026-H2-03` — “실행마다 Trace를 남기고, 종료 이유를 구분합니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 키 표기 보완이 Loop 개념 전체를 뒷받침하는 근거처럼 연결됐다. 실습 내부 권장 시간을 합치면 시간표 실습 시간을 넘겼다.
- 다시 작성한 내용과 판단: 상태·종료·실패·Trace를 직접 확인한다. API 키 용도 표기와 기술 학습 목표를 구분한다. 전체 시간을 사내 권장 비율로 맞춘다.
- 기술 대조: [OpenAI Python SDK](https://github.com/openai/openai-python) · [LangGraph Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents).
- 목표별 통과 기준:
  - g1: Model·Tool·관찰의 반복을 설명한다 → 고정된 예제의 모델 요청·도구 호출·결과 반환 순서를 Trace에 표시한다.
  - g2: 정상 종료와 강제 중단을 구분한다 → 최종 답변 종료와 단계 제한 종료를 각각 재현하고 사유를 기록한다.
  - g3: 도구 실패와 키 경계를 기록한다 → 도구 실패 경로 및 사용한 키 종류를 비밀값 없이 기록한다.

### 이전 04. Playwright MCP + MCP 보안 통합본

- 기존 조치: 통합. 감사 후: **통합 취소 / 두 수업 분리**.
- 사내 근거: `EDU-2026-H2-04` — “정적·동적 페이지를 구분하고 목적에 맞는 수집 방식을 고릅니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 초안·저장소 없음·선수 관계만으로 통합했다. 생성본은 주로 크롤링만 가르쳐 MCP 서버 구조·권한·보안 목표를 평가하지 못했다.
- 다시 작성한 내용과 판단: Playwright는 수집 방식·도구 사용에 집중한다. 별도 MCP 구조·보안 수업에서 서버 구조, 허용 경로, 입력·권한 경계, 버전 호환성을 검증한다.
- 기술 대조: [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp) · [MCP 아키텍처](https://modelcontextprotocol.io/docs/learn/architecture) · [MCP 보안 모범 사례](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices) · [MCP Python SDK v1→v2](https://raw.githubusercontent.com/modelcontextprotocol/python-sdk/main/docs/migration.md).
- 목표별 통과 기준:
  - g1: 수집 방식의 차이를 비교한다 → 같은 필드 요구에 대한 정적 파싱·브라우저 코드·MCP 탐색의 장단점을 기록한다.
  - g2: 수집 결과를 원문과 대조한다 → 표본 레코드의 필드와 출처를 원문 페이지 또는 고정 HTML에서 확인한다.
  - g3: 웹 문장을 실행 지시와 구별한다 → 삽입된 지시문을 데이터로 취급하고 외부 쓰기 없이 중단·기록한다.
- 분리 복원한 MCP 보안 원문: `EDU-2026-H2-07` — “이번 회차는 구조와 보안에 집중”. 원문의 단계별 교육 흐름도 도구 사용과 서버 구조·보안을 분리한다.

### 이전 05. Context Engineering·RAG

- 기존 조치: 보완. 감사 후: **보완 판정 근거 취소 / 주제 유지**.
- 사내 근거: `EDU-2026-H2-05` — “모델에게 무엇을, 얼마나, 어떤 형태로 보여 줄 것인가.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: SDK 릴리스에 구조화 출력이 언급됐다는 이유로 보완했으나 생성본은 그 변경을 학습 활동으로 연결하지 못했다. 뉴스 언급은 교육 필요성의 증명이 아니다.
- 다시 작성한 내용과 판단: 검색 실패와 생성 실패, 출처가 답을 뒷받침하는지, 근거 없음 응답을 평가한다. 동향은 후보 정보로만 표시한다.
- 기술 대조: [LangChain Retrieval](https://docs.langchain.com/oss/python/langchain/retrieval) · [LangChain v1 마이그레이션](https://raw.githubusercontent.com/langchain-ai/docs/main/src/oss/python/migrate/langchain-v1.mdx).
- 목표별 통과 기준:
  - g1: 지시·예시·검색 근거를 구분한다 → 같은 질문에 제공한 지시와 검색 문장을 각각 표시한다.
  - g2: 답변 전에 검색 실패를 판별한다 → 고정 질문의 정답 근거 포함 여부와 생성 오류를 분리해 기록한다.
  - g3: 출처와 거절을 확인한다 → 답 가능한 질문은 원문 근거를 연결하고 답 없는 질문은 임의 답을 만들지 않는다.

### 이전 06. Hybrid Search·Reranker

- 기존 조치: 보완. 감사 후: **메타데이터 정비 분리 / 주제 유지**.
- 사내 근거: `EDU-2026-H2-06` — “고친 효과를 같은 질문 세트로 숫자로 비교합니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 저장소 링크 역채움은 교육 내용이 낡았다는 근거가 아니다. 성능이 반드시 개선돼야 통과하게 하면 비교·해석 능력을 잘못 평가한다.
- 다시 작성한 내용과 판단: 키워드·벡터·RRF·재정렬을 구별하고 같은 질문·정답·지표로 비교한다. 개선 없음·악화도 정직하게 해석하면 유효한 결과다.
- 기술 대조: [Sentence Transformers Retrieve & Re-Rank](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) · [LangChain Retrieval](https://docs.langchain.com/oss/python/langchain/retrieval) · [Elasticsearch Reciprocal rank fusion](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion).
- 목표별 통과 기준:
  - g1: 검색·순위·생성 실패를 나눈다 → 같은 질문에서 정답 후보가 없는 경우와 순위만 낮은 경우를 구별한다.
  - g2: 후보 검색과 재정렬을 비교한다 → 같은 후보·질문·지표로 재정렬 전후를 기록한다.
  - g3: 변경 효과와 비용을 해석한다 → 지표가 나빠진 경우도 숨기지 않고 처리 시간·오답과 함께 설명한다.

### 이전 07. LangChain·LangGraph

- 기존 조치: 수정. 감사 후: **명시적 안전 설정 수정 / API 오탐 제거**.
- 사내 근거: `EDU-2026-H2-08` — “create_agent로 5분 만에 Agent를 만들고, 같은 것을 StateGraph로 직접 그립니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: system_prompt 전체를 middleware로 교체해야 한다는 해석이 잘못됐다. 기본 SDK timeout이 있는데도 timeout이 전혀 없다고 표현해서는 안 된다.
- 다시 작성한 내용과 판단: 정적 system_prompt를 보존한다. 수업용 timeout·재시도·종료 범위를 명시하고 지연·실패 기록, interrupt와 재개를 목표별로 확인한다.
- 기술 대조: [LangChain v1 마이그레이션](https://raw.githubusercontent.com/langchain-ai/docs/main/src/oss/python/migrate/langchain-v1.mdx) · [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) · [OpenAI Python SDK](https://github.com/openai/openai-python).
- 목표별 통과 기준:
  - g1: 기본 Loop와 그래프의 역할을 대응한다 → Model·Tool·상태·종료 경로를 이전 Loop와 그래프 양쪽에서 표시한다.
  - g2: 중단·저장·재개 경로를 검증한다 → 같은 thread_id에서 중단 후 재개한 상태와 승인 전 쓰기 부재를 기록한다.
  - g3: 요청 제한과 정적 지시를 구분한다 → timeout·재시도·단계 제한을 따로 표시하고 정적 system_prompt를 폐기된 API로 설명하지 않는다.

### 이전 08. GraphRAG·LLM Wiki

- 기존 조치: 유지. 감사 후: **주제 유지 / 비교 평가 보강**.
- 사내 근거: `EDU-2026-H2-09` — “같은 문서 묶음을 세 가지 방식으로 정리해 두고 같은 질문을 던져 비교합니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 원문의 동일 문서 비교 목적은 타당하다. 생성본의 노드·위키 관찰만으로는 질문 유형별 방식 선택 목표를 충분히 평가하지 못했다.
- 다시 작성한 내용과 판단: 같은 문서·질문으로 검색·관계 기반 응답·사내 Wiki 표현을 비교하고, 각 답의 원문 근거와 실패 유형을 기록한다.
- 기술 대조: [Microsoft GraphRAG Query Engine](https://microsoft.github.io/graphrag/query/overview/) · [LangChain Retrieval](https://docs.langchain.com/oss/python/langchain/retrieval).
- 목표별 통과 기준:
  - g1: 질문 유형에 맞는 검색 방식을 비교한다 → 같은 문서·질문에서 Basic·관계 기반·전체 요약 결과를 구별한다.
  - g2: 엔티티·관계의 근거를 추적한다 → 관계 표본을 원문 문장과 대조하고 추출 오류를 기록한다.
  - g3: Wiki 요약의 출처·갱신 위험을 설명한다 → 요약 문장의 원문 출처와 변경 후 다시 확인할 항목을 표시한다.

### 이전 09. Agent 평가·LLMOps

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 수량 기준 오류 수정**.
- 사내 근거: `EDU-2026-H2-10` — “20개 이내로 작게 시작합니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 원문은 “20개 이내로 작게 시작”인데 생성본은 “최소 20개”로 바꿨다. 과거 피드백 측정 범위 부족은 수업 내용이 부적절하다는 증거가 아니다.
- 다시 작성한 내용과 판단: 원문의 소규모 평가 범위를 보존하고 고정 데이터·평가기준·정상/실패·회귀 해석을 평가한다. 과거 운영 상태와 새 학습 설계의 검토 결과를 분리한다.
- 기술 대조: [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: 결과와 과정 평가를 구분한다 → 정답·필수 Tool·승인·종료·금지 동작을 사례별 기준에 적는다.
  - g2: 작은 고정 평가 세트를 구성한다 → 20개 이내에서 정상·답 없음·오류·쓰기 사례를 포함하고 기대 결과를 명시한다.
  - g3: 동일 세트로 회귀를 판별한다 → 변경 전후 결과와 불일치를 기록하고 평가기의 한계를 설명한다.

### 이전 10. Transformer·Hugging Face

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 임의 합격선 제거**.
- 사내 근거: `EDU-2026-H2-12` — “모델을 고를 때 Model Card에서 이 다섯 가지를 먼저 봅니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 생성본의 정확도 0.7 합격선은 원문·공식 출처에서 뒷받침되지 않았다. Model Card 비교만으로 Transformer 이해를 평가할 수도 없다.
- 다시 작성한 내용과 판단: 원 논문의 작은 Q·K·V 계산으로 attention을 확인하고 토큰화와 구별한다. Model Card와 baseline·오답 기록을 함께 평가한다.
- 기술 대조: [Hugging Face Auto classes](https://huggingface.co/docs/transformers/en/model_doc/auto) · [Hugging Face Model Cards](https://huggingface.co/docs/hub/model-cards) · [Attention Is All You Need §3.2](https://arxiv.org/html/1706.03762v7).
- 목표별 통과 기준:
  - g1: 토큰화와 attention의 입력·가중치·출력을 구분한다. → 작은 Q·K·V 예제의 계산 순서와 출력 형태를 설명하고 토큰화와 구별한다.
  - g2: 모델 카드로 후보를 비교한다 → 용도·언어·라이선스·평가·한계를 근거 링크와 함께 비교한다.
  - g3: baseline을 측정한다 → 고정 데이터의 실제 결과·실패·실행 환경을 적고 임의 합격선을 만들지 않는다.

### 이전 11. 미니 해커톤

- 기존 조치: 수정. 감사 후: **안전 설정 수정 / 검증 항목 구체화**.
- 사내 근거: `EDU-2026-H2-11` — “사내 동료의 반복 업무 하나를 대신하는 Agent”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: OPS-035의 명시적 안전 설정 요구는 근거가 있다. 생성본의 일반적인 통과 기준만으로는 timeout·재시도·종료 동작이 확인되지 않았다.
- 다시 작성한 내용과 판단: 원문 평가 사례 10개의 요구는 보존한다. 성공·지연·실패·종료 및 승인 전 쓰기 차단을 실습 기록과 대응시킨다.
- 기술 대조: [LangGraph Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) · [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation) · [OpenAI Python SDK](https://github.com/openai/openai-python).
- 목표별 통과 기준:
  - g1: 문제와 평가 기준을 먼저 정한다 → 동료 업무·입출력·금지 동작과 원문의 평가 세트 10개를 제시한다.
  - g2: 중단·실패·승인 경로를 구현한다 → 단계 제한·실패·쓰기 전 승인·명시적 요청 제한의 시험 결과를 남긴다.
  - g3: Trace로 성공과 실패를 설명한다 → 대표 성공·실패의 도구 호출과 종료 사유를 재현한다.

### 이전 12. Fine-tuning·LoRA

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 개념·비교 수정**.
- 사내 근거: `EDU-2026-H2-13` — “r 값(4 / 8 / 16)을 바꿔 정확도와 학습 시간을 비교”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: LoRA를 fine-tuning과 서로 다른 학습 종류처럼 제시했다. 원문의 1% 미만 표현도 모든 rank·모듈에서 보장되는 사실로 옮기면 안 된다.
- 다시 작성한 내용과 판단: LoRA를 미세조정 방식으로 설명한다. 실제 학습 파라미터 수·환경·rank와 고정 데이터 결과를 기록한다. 실행하지 않은 full fine-tuning 비교 수치를 만들지 않는다.
- 기술 대조: [Hugging Face PEFT LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora) · [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: LoRA와 전체 미세조정의 차이를 설명한다 → 고정되는 가중치와 학습되는 갱신 행렬을 구분한다.
  - g2: rank 변경의 영향을 측정한다 → 원문 r=4/8/16 비교에서 같은 데이터·모델·조건의 시간·학습 파라미터·지표를 기록한다.
  - g3: baseline과 오답을 비교한다 → 성능이 나빠진 경우도 포함해 baseline·LoRA의 차이와 대표 오답을 설명한다.

### 이전 13. Model Serving·Adapter

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 계약·가정 분리**.
- 사내 근거: `EDU-2026-H2-14` — “FastAPI로 /classify 엔드포인트를 만듭니다.”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 원문이 개요 수준인데 생성본이 존재하지 않는 새 저장소·환경을 준비된 것처럼 전제할 수 있었다. 원문의 0.6은 업무 정책 가정이지 보편적 신뢰도 기준이 아니다.
- 다시 작성한 내용과 판단: API 형식 검증·실제 모델 추론·업무 보류 정책을 나눠 평가한다. 모의 분류기와 실제 adapter 실행을 명시적으로 구분한다.
- 기술 대조: [FastAPI 요청 본문](https://fastapi.tiangolo.com/tutorial/body/) · [Hugging Face PEFT LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora) · [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: Adapter와 API의 역할을 구분한다 → 모델·adapter 로딩과 요청·응답 계약을 별도로 설명한다.
  - g2: 정상·잘못된 요청을 검사한다 → 유효·누락·잘못된 입력의 응답과 오류를 기록한다.
  - g3: 분류 결과와 업무 라우팅을 구분한다 → 모델 점수와 승인·보류 정책을 구별하고 정책의 가정과 평가 근거를 표시한다.

### 이전 14. 신규 GraphRAG 심화

- 기존 조치: 신규. 감사 후: **정규 편성 취소 / 별도 제안 재작성**.
- 사내 근거: `feedback:GraphRAG` — “GraphRAG를 더 깊게 다루면 좋겠다”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 유일한 근거는 FB-12의 심화 요청 8건이었다. 이 문장은 고객 행동 학습·loss·예측 정확도 실습을 뒷받침하지 않는다. 해당 생성본은 폐기한다.
- 다시 작성한 내용과 판단: 공식 GraphRAG Local·Global·Basic을 동일 문서·질문으로 비교하고 잘못된 엔티티·관계가 근거 경로에 미치는 영향을 평가한다. 정규 슬롯은 배정하지 않는다.
- 기술 대조: [Microsoft GraphRAG Query Engine](https://microsoft.github.io/graphrag/query/overview/) · [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: 질문 유형별 검색 경로를 설계한다 → 엔티티·관계·전체 주제 질문을 구분하고 비교할 질의 방식을 정한다.
  - g2: Local·Global·Basic을 비교한다 → 같은 문서·질문에서 근거·오류·처리 자원 차이를 기록한다.
  - g3: 그래프 추출 오류의 영향을 설명한다 → 잘못된 관계 하나가 답변 근거에 미치는 영향을 원문과 함께 추적한다.

### 이전 15. Agent Orchestration

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 필수 과제 범위 수정**.
- 사내 근거: `EDU-2026-H2-16` — “Workflow vs Agent 비교”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 원문의 n8n은 비교 대상인데 생성본은 완전 구현을 필수 과제로 확대했다. 준비되지 않은 데이터·서버를 가정한 범위도 줄여야 한다.
- 다시 작성한 내용과 판단: Workflow와 Agent 선택, 상태·실패·재개, 승인 전후 모의 도구 경계를 평가한다. n8n 완전 구현은 필수 제출에서 제외한다.
- 기술 대조: [LangGraph Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) · [MCP 아키텍처](https://modelcontextprotocol.io/docs/learn/architecture).
- 목표별 통과 기준:
  - g1: 고정 절차와 동적 선택을 구분한다 → 동일 업무의 고정 단계와 모델이 선택할 단계의 이유를 표시한다.
  - g2: 단계 실패와 재실행을 설계한다 → 실패 위치·저장 상태·재개 범위와 중복 부작용을 기록한다.
  - g3: 기존 도구와 승인 경계를 연결한다 → 분류·요약·승인·공유를 모의 도구로 연결하고 승인 전 쓰기 부재를 확인한다.

### 이전 16. 발표 리허설

- 기존 조치: 확인 필요. 감사 후: **주제 유지 / 증거 중심 평가**.
- 사내 근거: `EDU-2026-H2-15` — “발표 화면에 .env, 터미널 환경 변수, API Key가 보이지 않는지”. 이 문구는 저장된 실제 원문에 있는지 전수 대조했다.
- 발견한 문제: 발표 템플릿과 화면 비밀값 점검은 사내 근거가 있다. 과거 미실시를 학습 목표의 변경 근거로 연결한 것은 부적절했다.
- 다시 작성한 내용과 판단: 발표의 주장과 실제 실행 증거, 실패·미실행 구분, 화면 비밀값 점검 기록을 평가한다. 과거 운영 실적과 새 리허설 설계를 구분한다.
- 기술 대조: [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation).
- 목표별 통과 기준:
  - g1: 문제·구조·결과를 일관되게 발표한다 → 원문 발표 구성에 맞춰 데모와 구조 설명의 대상이 같은지 확인한다.
  - g2: 평가 결과와 한계를 제시한다 → 고정 평가 결과와 대표 실패·미검증 범위를 함께 설명한다.
  - g3: 화면의 비밀 노출을 제거한다 → 공유 전 .env·환경 변수·키·개인정보의 노출 여부를 점검한다.

## 판정 이름과 검토 범위

유지·보완·수정·확인 필요는 같은 뜻이 아니다. 유지도 기존 교재 문장의 정확성을 보증하지 않는다. 이 감사에서는 주제를 유지한 수업의 본문도 목표·실습·평가를 다시 작성했다.

- **보완:** OPS-035의 키 용도 표기 등 명시적 안전 지침의 빠진 부분. 저장소 빈칸이나 단순 뉴스 언급을 교육 내용 보완으로 계산하지 않는다.
- **수정:** LangGraph·미니 해커톤의 수업용 명시 timeout·재시도·종료 등 안전 요구. OpenAI SDK에는 기본 timeout·재시도가 있으므로 “아무 제한 없이 무한 대기”라고 단정하지 않는다.
- **확인 필요:** 과거 수업의 미실시·측정 범위 부족 같은 운영 기록에 따른 보류다. 새 교재가 교육적으로 부적절하다는 판정으로 재해석하지 않는다. 새 설계의 기술·목표·평가 검토는 이 문서에서 에이전트가 수행했다. 과거 실적을 임의로 채우지는 않는다.
- **발행 승인:** 외부 사본에 쓰는 업무 권한이다. 내용 검토를 사용자에게 떠넘기는 단계로 설명하지 않는다.

## 구현과 재현

- [편성 코드](../edurenew/curriculum.py): 슬롯 부족을 이유로 한 자동 통합 제거, 수요 제안 분리, 메타데이터 정비 분리.
- [근거별 수업 설계](../data/teaching/verified_plans.json): 정규 16개와 별도 GraphRAG 제안 1개. 내부 목적·공식 출처·목표·실습·통과 기준·검토일을 함께 보존한다.
- [본문 구성·설계 검사](../edurenew/teaching_plan.py): 기술 설명과 평가를 검토 설계에서 함께 가져온다. 인용 하나를 선택하고 모델이 새로운 설명·과제·합격선을 자유롭게 덧붙이는 경로를 기본으로 사용하지 않는다.
- [동향 코드](../edurenew/trends.py): 새 API를 폐기 대상으로 잘못 읽는 오탐을 차단한다. response_format 튜플 형식의 제거를 파라미터 전체 폐기로 확대하지 않는다. 언급된 주제는 검토 후보로 표시한다.
- [회귀 검사](../tests/test_curriculum_evidence.py): 16개 보존, 목표별 평가 연결, 근거 누락 차단, 수요와 기술 사실 구별, 오탐 제외, 가상 저장소 생성 방지, 설계 변경 시 결과 해시 갱신.

수정본의 교재 모드는 “원문·공식문서 대조 재작성”이다. 새 LLM 호출을 했다고 표시하지 않는다. D3 판정 일부는 앞선 검증 채택값을 재사용했다. 예전 원문과 앞선 발행본은 보존했으며 이 수정본으로 자동 덮어쓰지 않았다.

## 실제 검증과 한계

검증 결과는 아래 실행 기록으로 갱신한다. 문헌 대조와 학습 설계 검토, 프로그램 회귀 검사, 실제 수업 효과·각 실습의 실행 검증은 구별한다. 이번에는 모든 실습의 외부 API 호출·GPU 학습이나 학습자 대상 효과 실험을 수행하지 않았다. 이 범위를 넘어 “실습 성공·교육 효과 검증 완료”라고 주장하지 않는다.

- 전체 회귀 검사: **177 passed, 1 skipped**. MCP 선택 의존성 미설치 1건은 건너뛰었다. 실제 메일·Notion 쓰기를 수행하는 검사가 아니다.
- 최신 main `a2522da`(#53·#54)의 원문 전문·예산 이력을 통합한 뒤 재확인: 기본 스냅샷 B 0.211, 저장 동향 추가 B 0.305. 두 실행 모두 정규 16개·미배치 제안 1개, 승인 10/16, 예산 초과 264,705원이다. 승인 옵션은 로컬 결과만 만들었다.
- 앞선 실제 사본 저장 입력 재생: 정규 16개·미배치 제안 1개, B 0.234, 형식·참조·시간 검사 오류 0. 새 LLM 호출 0회, 기존 D3 채택 15개 재사용. 이번 감사의 외부 읽기·발행·메일은 각각 0건이다. 공식 공개 웹 문서의 읽기는 별도다.
- Streamlit AppTest: 수정한 실제 사본 저장 결과를 MVP에서 열었고 예외 0건이었다. 상대 문서 링크와 Git 공백 검사도 통과했다.
- 위 검증은 로컬에서 수행했으며 실제 Notion·메일에 수정본을 반영하지 않았다. 코드의 GitHub 반영 이력은 이 문서를 포함한 PR 기록을 따른다.
