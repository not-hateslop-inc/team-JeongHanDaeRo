# 메일 알림·PC 예약·시연 안내

PC 전원이 꺼져 있어도 실행하려면 [GitHub 오전 9시 메일](CLOUD_REMINDERS.md)을 사용한다. 아래 Windows·Mac 예약은 해당 PC가 켜져 있어야 한다. 클라우드 활성화 시 로컬 예약을 비활성화하고 운영 발송 기록을 이어받는다.

2026-12-02 정리. 역할별 메일, PC 예약, 화면 시연 메일을 구분해 안내한다. 아래 실제 발송 결과는 각 날짜의 과거 검증이며 이번 문서 정리에서 재발송하지 않았다.

## 2026-12-02 예약 오류와 화면 시연 메일

이 절의 Windows 실행기 수정·화면 시연 메일은 [PR #49](https://github.com/not-hateslop-inc/team-JeongHanDaeRo/pull/49)의 기능이다. 문서 PR 기준 main `3a27b9c`에는 아직 없으며 #49 병합 후 사용한다. 기존 역할별 메일·클라우드 예약과는 별도다.

- 이 PC의 12/1·12/2 예약 로그는 종료 코드 1의 일반 실행기 오류만 남겼다. 점검 당시 로컬 `messaging.allow_send`는 `false`였고, 같은 명령으로 발송 차단을 재현했다. Python 경로와 발송 없는 미리 보기는 정상이었다. 과거 실행 당시의 설정까지 복원해 확인한 것은 아니다.
- Windows PowerShell 5가 CLI의 표준 오류를 예외로 처리해 원래 사유를 가렸다. 실행기는 이제 표준 출력·오류를 파일로 받아 CLI의 정제된 오류와 종료 코드(발송 차단은 3)를 보존한다. SMTP 서버의 예외 응답 원문은 CLI가 계속 숨긴다.
- 예약 작업 등록이나 발송 허용 설정을 자동으로 바꾸지 않는다. 오전 9시 운영 발송을 원하면 로컬 `messaging.allow_send: true`가 필요하다. 저장소 기본값은 `false`다. 예약 작업은 저장된 결과에서 날짜가 됐고 아직 보내지 않은 알림만 보낸다.

화면에서 즉시 메일을 시연하는 순서:

1. 로컬 `.env`의 SMTP·`MAIL_FROM`을 준비한다. 수신자는 `MAIL_TO_DEMO`, 비어 있으면 교육 담당의 `MAIL_TO_KIM`이다. 한 명에게 승인 결과 요약을 보낸다.
2. Streamlit에서 점검 후 승인 영역의 **승인·발행 후 시연 메일 보내기**를 선택한다. 시연 회차는 리허설·본 시연처럼 구분한다.
3. **승인하고 반영**을 누른다. 스냅샷 입력이면 로컬에 저장하고 Notion 입력이면 사본에 발행한다. 저장·노션 발행 성공 후 `[시연]` 제목으로 승인한 교육 세션과 준비 안내를 즉시 보낸다. 미래의 D-14·D-3 알림을 당겨 보내지는 않는다.
4. 화면에서 발송 완료·주소 누락·검사 실패·SMTP 실패를 확인한다. 메일 실패에도 승인 결과와 저장·노션 발행 결과는 보존된다. **시연 메일만 발송·재시도**는 노션·캘린더를 다시 쓰지 않는다.
5. 같은 시연 회차와 같은 승인 결과는 한 번만 보낸다. 새 시연을 시작할 때만 회차 이름을 바꾼다. 새로고침이나 단순 재시도 때문에 이름을 바꾸지 않는다.

화면의 명시적인 선택은 이번 시연 발송에만 적용한다. `config.yaml`의 `messaging.allow_send`와 예약 작업은 변경하지 않는다. 시연 발송 기록은 `.cache/reminders/demo/`에 회차별로 보관하며, 운영 `outputs/sent_messages.json`과 분리한다. 기록을 지워 재발송하지 않는다. 로컬 파일이므로 PC·브라우저 탭 간 같은 회차 이름을 유지하고, 여러 PC에서 같은 시연을 동시에 발송하지 않는다.

12/2 10:14(한국 시간), 사용자 승인 후 실제 SMTP로 승인 세션 12건 요약 1통을 보냈다. 같은 회차·승인 결과로 재실행해 추가 발송 0통을 확인했고, Gmail 받은편지함에서 제목·시연 회차·승인 12건 안내가 일치하는 메일 도착을 직접 확인했다. 증적은 로컬 `.cache/reminders/manual-demo-20261202-101429/result.json`에 보관했다. 운영 발송 기록과 예약 설정은 변경하지 않았다. 이 검증은 저장된 승인 결과를 시연 발송 함수로 보낸 것이며, 실제 화면 클릭부터 SMTP까지의 연속 실행이나 오전 9시 도래 검증은 아니다.

## 1. 동작 범위

- `run`은 승인된 커리큘럼에서 `messages.json`을 만든다. `remind`는 이 파일을 읽어 알림을 고른다.
- 수업 D-14·D-3에 준비 알림을 보낸다. 실행을 놓쳤으면 수업 당일까지 밀린 알림 중 최신 것만 보낸다. 수업 다음 날부터는 보내지 않는다.
- D-3를 이미 보냈다면, 놓친 D-14를 다음 실행에 뒤늦게 보내지 않는다.
- 그 밖에 확인 필요·미발행 초안, 운영 경보, 재무 확인, 총괄 안건도 역할에 따라 알린다. 수업 알림만 보내는 명령은 아니다.
- 수신 주소가 비어 있는 역할은 건너뛰고 발송 완료로 기록하지 않는다. 실제 연결 대상은 실행 환경의 로컬 수신 설정을 따른다.
- 메시지 키는 수신 역할·종류·대상·알림 날짜로 정한다. 여러 알림은 역할별 한 통으로 묶는다.
- 기본 발송 기록은 `outputs/sent_messages.json`이다. 같은 기록을 쓰는 동시 발송을 OS 잠금으로 차단하고, 저장은 임시 파일에서 원자적으로 교체한다.
- SMTP 성공 직후 기록 저장 전에 프로세스가 종료되는 경우처럼, 서버 수신과 로컬 기록을 하나의 트랜잭션으로 처리할 수 없는 구간은 남는다. 이런 중단이 있었다면 받은 메일과 기록을 대조한 뒤 재실행한다. 발송 기록을 지우는 방식으로 복구하지 않는다.

## 2. 로컬 준비

아래 명령은 **저장소 루트의 PowerShell**에서 실행한다. 한나 PC에도 저장소와 Python 의존성을 별도로 준비해야 한다. 해당 기능이 반영된 최신 코드가 해당 PC에 있어야 한다.

```powershell
python -m venv .venv
$pythonExe = (Resolve-Path '.venv\Scripts\python.exe').Path
& $pythonExe -m pip install -r requirements.txt
$env:EDURENEW_LLM = 'offline'
```

아래 환경값은 현재 셸에 적용된다. 다른 LLM 모드로 전환할 때는 작업 전 값을 복원하거나 해제한다.

이미 준비된 Python 환경을 쓴다면 가상환경을 다시 만들지 않고 다음처럼 지정해도 된다.

```powershell
$pythonExe = (Get-Command python).Source
$env:EDURENEW_LLM = 'offline'
```

`.env.example`을 참고해 저장소 루트의 로컬 `.env`를 설정한다. 기존 `.env`를 예제로 덮어쓰지 않는다. 실제 이메일·앱 비밀번호·토큰은 문서나 커밋에 넣지 않는다.

```dotenv
EDURENEW_LLM=offline
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=<발신 Gmail 주소>
SMTP_PASSWORD=<Gmail 앱 비밀번호>
MAIL_FROM=<발신 Gmail 주소>
MAIL_TO_KIM=<김헤슬 역할의 실제 수신 주소>
MAIL_TO_LEE=
MAIL_TO_PARK=
MAIL_TO_NOH=
```

꺾쇠 부분은 실제 값으로 바꾼다. 발신·수신 주소는 같아도 된다. Gmail 앱 비밀번호는 2단계 인증을 켠 계정에서 발급한다. 일반 로그인 비밀번호를 넣지 않는다. [Google 공식 안내](https://support.google.com/accounts/answer/185833?hl=ko)

로컬 `config.yaml`의 `user`를 `김헤슬`로 두고, 실제 발송할 때만 `messaging.allow_send`를 `true`로 바꾼다. 저장소에 커밋하는 기본값은 `false`다. 메일 발송에는 노션 쓰기 권한이 필요하지 않으므로 `notion.allow_write`를 켤 필요가 없다.

현재 `.env` 로더는 이미 존재하는 환경변수를 덮어쓰지 않는다. 이전 SMTP 값이 셸 환경변수에 남아 있다면 정리하거나 새 셸에서 실행한다. 예약 실행기는 LLM 오프라인 모드를 명시적으로 설정한다.

## 3. 승인 결과 생성과 수동 실행

노션 없이 메일 기능만 확인하려면 스냅샷으로 실행한다. 이 명령은 노션에 쓰지 않는다.

```powershell
$env:EDURENEW_LLM = 'offline'
& $pythonExe -X utf8 -m edurenew run --approve all --user 김헤슬 --json
if ($LASTEXITCODE -ne 0) { throw '커리큘럼 생성 실패' }
$runDirectory = Join-Path (Join-Path (Get-Location).Path 'outputs') (Get-Content 'outputs/LATEST' -Raw).Trim()
& $pythonExe -X utf8 -m edurenew remind --run $runDirectory --user 김헤슬
```

미리 보기의 날짜·대상·제목과 검사 실패 여부를 확인한 뒤 실제로 보낸다.

```powershell
& $pythonExe -X utf8 -m edurenew remind --run $runDirectory --user 김헤슬 --send
# 같은 명령 재실행: 김헤슬에게 이미 보낸 메시지는 추가 발송하지 않는다.
& $pythonExe -X utf8 -m edurenew remind --run $runDirectory --user 김헤슬 --send
```

`--today`를 생략하면 실제 한국 날짜(UTC+9)를 사용한다. 현재 날짜에 수업 알림이 없더라도 확인 필요·경보 알림은 있을 수 있다. 주소를 비워 둔 세 역할은 매번 `건너뜀`으로 표시될 수 있으며, 이것은 중복 발송이 아니다.

## 4. Windows 매일 자동 실행

승인 결과를 확인한 `$runDirectory`를 고정해 등록한다.

```powershell
Get-TimeZone  # Id가 Korea Standard Time인지 확인
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\register_reminders.ps1 -PythonExe $pythonExe -RunDirectory $runDirectory -At '09:00'
```

- 작업 이름: `EduRenew-DailyReminders`.
- 매일 한국 시간 오전 9시. Windows 표준 시간대가 다르면 등록을 거부한다.
- 현재 Windows 사용자로, 로그인된 상태에서 일반 권한으로 실행한다. 화면 잠금은 가능하지만 로그아웃·전원 종료 중에는 실행되지 않는다.
- 놓친 실행은 사용 가능해진 뒤 처리한다. 절전 해제 기능은 설정하지 않는다. 네트워크가 끊겨 SMTP가 실패하면 다음 실행에서 아직 보내지 않은 알림을 다시 고른다.
- 이미 작업이 실행 중이면 새 예약 실행은 건너뛴다. 수동 실행과의 충돌도 같은 발송 기록 잠금으로 막는다.
- 실행기는 저장소 작업 경로, Python 절대 경로, 승인 결과 경로를 고정한다. 비밀번호는 작업 인수에 넣지 않는다.
- 예약 실행에 `--today`를 넣지 않는다. LLM은 오프라인으로 강제한다.
- 이 작업은 **저장된 승인 결과를 발송**한다. 노션을 매일 읽거나 커리큘럼을 새로 승인하지 않는다. 교육일·승인 결과가 바뀌면 새 결과를 확인하고 아래 절차로 연결 경로를 갱신해야 한다.

등록 스크립트는 같은 이름의 작업을 덮어쓰지 않는다. 접근 권한 오류가 나면 같은 사용자 계정의 관리자 PowerShell에서 등록·조회한다. 다른 관리자 계정을 사용하면 실행 사용자도 달라질 수 있으므로 주의한다.

### 실행 결과 확인

```powershell
Start-ScheduledTask -TaskName 'EduRenew-DailyReminders'
# 실행이 끝난 뒤 확인. 실행 중이면 완료될 때까지 기다린다.
Get-ScheduledTask -TaskName 'EduRenew-DailyReminders' | Select-Object TaskName, State
Get-ScheduledTaskInfo -TaskName 'EduRenew-DailyReminders' | Format-List LastRunTime, LastTaskResult, NextRunTime
Get-ChildItem '.cache/reminders/logs' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { Get-Content -LiteralPath $_.FullName -Encoding utf8 }
```

실행 완료 후 `LastTaskResult: 0`이면 정상 종료다. 시작 직후에는 이전 실행 결과가 표시될 수 있으므로 `LastRunTime`과 로그도 함께 확인한다.

로그는 `.cache/reminders/logs/`에 실행마다 저장한다. CLI는 발송 권한·SMTP·입력 파일·발송 기록 문제 또는 메시지 검사 실패 시 종료 코드 3을 반환한다. 실행 스크립트 자체의 실패는 1을 반환한다. SMTP 예외 응답 본문은 로그에 출력하지 않는다.

### 일시 중지·재개·등록 해제

```powershell
Disable-ScheduledTask -TaskName 'EduRenew-DailyReminders'
Enable-ScheduledTask -TaskName 'EduRenew-DailyReminders'
# 등록 해제. 실행 중인 작업이 없는지 확인한 뒤 진행한다.
Unregister-ScheduledTask -TaskName 'EduRenew-DailyReminders' -Confirm:$false
```

예약 외의 발송도 막으려면 로컬 `messaging.allow_send`를 `false`로 바꾼다. 이미 시작된 SMTP 발송은 설정 변경으로 취소할 수 없다.

### 시각·Python·승인 결과 변경

등록을 해제한 뒤 새로운 `$pythonExe`·`$runDirectory`·`-At`으로 다시 등록한다. `outputs/sent_messages.json`은 유지한다. 폴더를 옮기거나 다른 PC에서 같은 운영을 이어가려면 이 기록도 옮긴다. 여러 PC에서 같은 알림을 동시에 운영하지 않는다. 로컬 파일 잠금은 서로 다른 PC 사이에서는 작동하지 않는다.

## 4-1. macOS 매일 자동 실행 (한나 시연 PC)

Windows 예약 작업과 같은 역할을 launchd 사용자 에이전트로 한다. cron은 `~/Library` 아래 저장소를 macOS 권한 때문에 못 읽는 경우가 있어 쓰지 않는다.

```bash
EDURENEW_LLM=offline .venv/bin/python -m edurenew run --source notion --approve all --user 김헤슬
RUN="outputs/$(cat outputs/LATEST)"
sh tools/run_reminders.sh "$PWD/.venv/bin/python" "$RUN" --preview     # 미리 보기(보내지 않음), 로그는 .cache/reminders/logs
sh tools/register_reminders_mac.sh "$RUN" "$PWD/.venv/bin/python" 09:00 # 매일 09:00 등록
launchctl unload ~/Library/LaunchAgents/com.edurenew.reminders.plist && rm ~/Library/LaunchAgents/com.edurenew.reminders.plist   # 해제
```

- Mac 시간대가 `Asia/Seoul`이 아니거나, `messages.json`이 없거나, 이미 등록돼 있으면 등록을 거부한다.
- 실행 조건·발송 기록 잠금·실제 한국 날짜 사용은 Windows와 같다(같은 `remind` CLI). 로그인 중일 때만 실행되고, 잠자기 중 놓친 실행은 깨어난 뒤 한 번 돈다.
- 11/30 확인: 미리 보기 실행과 등록 스크립트(임시 홈·가짜 launchctl로 plist 생성·중복 거부)만 확인했다. 실제 launchd 등록·발송은 한나 PC에서 한 번 확인한다.

## 5. 테스트와 실제 검증 결과

```powershell
$env:EDURENEW_LLM = 'offline'
& $pythonExe -X utf8 -m pytest -q
```

이 절의 자동·실제 메일 검증은 2026-11-30 기록이며 당시 결과는 **47 passed, 1 skipped**다. 현재 전체 테스트 결과는 [HANDOFF](HANDOFF.md)를 따른다. MCP 미설치로 관련 테스트 1개를 건너뛰었다. 자동 테스트에서는 실제 메일을 보내지 않는다.

| 검증 | 결과 |
| --- | --- |
| 스냅샷 실행 | 오프라인·등급 B 0.234·승인 12건. 기존 판정과 동일 |
| D-14·D-3 당일, 전날, 지연 실행, 수업 다음 날 | 해당 날짜에 대상 선택. 지연 시 최신 알림만, 수업 다음 날은 제외 |
| D-14 미발송 상태에서 D-3 발송, 다음 날 재실행 | 오래된 D-14를 발송하지 않음 |
| 같은 발송 기록을 쓰는 별도 프로세스 | 뒤에 시도한 발송 차단 |
| 기록 저장 실패, SMTP 중간 실패 | 기존 기록 보존. 성공 후 기록된 수신자에게는 재발송하지 않음 |
| 주소 누락·발송 기록 손상·권한·POL-003·금액 검사 | 주소 누락은 건너뜀. 기록 손상·검사 실패 시 발송 차단 |
| 실제 SMTP: D-14는 2027-02-18, D-3는 2027-03-01로 모의 실행 | 테스트 표시를 붙여 각 1통. 두 통 모두 Message-ID로 Gmail 받은편지함 도착 확인 |
| 위 날짜로 재실행 및 D-3 다음 날 모의 실행 | 추가 발송 0통 |
| Windows 예약 작업을 실제 날짜로 수동 시작 | 종료 코드 0. 처음에는 기존 확인·미발행 초안 안내 1통 발송, 재실행 시 김헤슬 추가 발송 없음 |
| 사용자 요청에 따른 추가 수신 확인 | 별도 테스트 메일 1통 발송, 받은편지함 도착 확인 |

실제 SMTP 검증은 2027년의 해당 날짜를 기다린 검증이 아니라 날짜를 지정한 모의 실행이다. 오전 9시 도래·PC 중단 후 복귀·화면 잠금 상태의 실행은 각각 실제 상황을 기다려 검증한 것은 아니다. 등록 설정과 작업 수동 시작을 확인했다.

증적은 로컬 `.cache/reminders/verification.json`, `.cache/reminders/task-verification.json`, `.cache/reminders/logs/`와 추가 테스트별 `manual-*/result.json`에 있다. Git에는 포함하지 않는다. 테스트 발송 기록은 `.cache/reminders/verification-sent.json` 등에 분리하고 운영 기록은 지우지 않는다.

공통 인사·준비 사항 안내·비용 참조 안내를 다듬고 Date와 Message-ID 헤더를 추가했다. 역할별 제목과 개별 본문 전체를 새로 쓴 것은 아니다.

## 6. 한나가 시연 PC에 적용할 순서

1. 메일 자동화 변경이 포함된 코드를 가져오고, 2절에 따라 Python과 **한나 PC의 로컬 `.env`**를 준비한다. 개발자의 `.env`, DB ID, 캐시를 그대로 저장소에 올려 전달하지 않는다.
2. 한나가 소유한 시연용 사본의 DB ID·토큰이 로컬에 설정되어 있는지 확인한다. 새 개발 사본을 만들거나 기존 시연 사본을 다시 부트스트랩하지 않는다.
3. PowerShell에서 `$env:EDURENEW_LLM = 'offline'`을 지정하고 테스트를 실행한다.
4. 한나가 직접 시연 사본을 읽어 승인 결과를 만든다. 아래 명령은 노션에 쓰지 않는다. 필요하면 `--finance sheet`를 붙여 회계 시트를 읽는다.

   ```powershell
   & $pythonExe -X utf8 -m edurenew run --source notion --approve all --user 김헤슬 --json
   if ($LASTEXITCODE -ne 0) { throw '노션 읽기 또는 실행 실패' }
   $runDirectory = Join-Path (Join-Path (Get-Location).Path 'outputs') (Get-Content 'outputs/LATEST' -Raw).Trim()
   ```

5. 노션 표시 시연을 할 경우 한나가 대상 사본을 확인한 뒤에만 로컬 `notion.allow_write: true`와 `--publish-notion`을 사용한다. 완료 후 `false`로 되돌린다. `판정`·`업데이트 필요`·`고칠 곳`·`새 버전(2027 초안)`·`검토 완료` 열을 보여 준다. 기존 `다음 버전`과 사람이 체크한 `검토 완료`는 보존된다.
6. **메일 시연은 운용과 다른 발송 기록으로** 실행한다. 아래 날짜는 스냅샷 첫 수업(2027-03-04)의 예다. 노션에서 일정이 달라졌다면 `$runDirectory/messages.json`의 `due`를 확인하고 날짜를 맞춘다. 먼저 미리 보기로 대상과 문구를 확인한다.

   ```powershell
   # 이 시연 중에는 같은 경로를 계속 사용한다. 두 번째 실행마다 새 기록을 만들지 않는다.
   $demoLedger = Join-Path (Get-Location).Path ('.cache\reminders\demo-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
   & $pythonExe -X utf8 -m edurenew remind --run $runDirectory --today 2027-02-18 --ledger $demoLedger --user 김헤슬
   # 시연용 수신 주소와 본문을 확인한 다음 실제 발송
   & $pythonExe -X utf8 -m edurenew remind --run $runDirectory --today 2027-02-18 --ledger $demoLedger --user 김헤슬 --send
   # 같은 명령을 다시 실행해 추가 발송이 없음을 확인
   & $pythonExe -X utf8 -m edurenew remind --run $runDirectory --today 2027-02-18 --ledger $demoLedger --user 김헤슬 --send
   ```

   네 역할의 메일을 모두 보여 줄 때만 나머지 수신 주소를 채운다. 같은 주소를 쓰면 서로 다른 역할의 메일이 한 받은편지함으로 온다. 위 명령은 수업 알림 외에 미해결 안건도 포함할 수 있으며, 제목에 자동으로 테스트 표시는 붙지 않으므로 시연용 수신 주소를 사용한다.

7. 실제 날짜에 따른 매일 자동 실행까지 한나 PC에서 운영하려면 4절대로 **그 PC에 따로** 등록한다. Windows 예약 작업은 Git으로 다른 PC에 설치되지 않는다. 등록 전에 기존 개발 PC와 어느 한 PC만 운영할지 정한다. 시연 날짜를 지정한 `--today`나 `$demoLedger`는 예약 작업에 넣지 않는다.
8. 시연 후 예약 발송이 필요 없으면 작업을 비활성화하고 `messaging.allow_send: false`로 되돌린다. 메일 접속이 불안정하면 미리 보기와 기존 수신 메일을 보여 주고, 발송 기록을 삭제해 재시도하지 않는다.

## 7. 커밋 범위

코드·테스트·실행 스크립트·이 문서만 검토한다. `.env`, 로컬 DB ID가 들어 있는 `config.yaml` 변경, `.cache/`, `outputs/sent_messages.json`과 잠금 파일, 실제 발송 기록은 커밋하지 않는다. 커밋본의 `notion.allow_write`·`messaging.allow_send` 기본값은 계속 `false`다.
