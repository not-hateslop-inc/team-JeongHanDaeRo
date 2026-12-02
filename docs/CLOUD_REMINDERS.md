# GitHub Actions 메일 예약

2026-12-02 정리. 이 문서는 설정·운영 절차다. 실제 활성화·최근 수신 여부는 해당 저장소 Actions 기록으로 확인한다. 이번 문서 정리에서는 Secrets·예약·메일 발송을 변경하지 않았다.

GitHub 호스팅 실행기가 매일 한국 시간 오전 9시(UTC 00:00)에 저장된 승인 결과를 읽어 필요한 메일만 보낸다. 개인 PC·Streamlit·Windows 로그인 상태와 관계없이 실행한다. 노션·회계 원본을 읽거나 수정하지 않고, 새 커리큘럼을 자동 승인하지 않는다.

GitHub 예약 실행은 대기열에 따라 지연되거나 누락될 수 있다. 9시 정각 도착을 보장하는 서비스는 아니다. 공개 저장소는 활동이 60일 없으면 예약이 중지될 수 있다. 이 한계를 허용할 수 없으면 별도 운영 서버와 전용 스케줄러를 사용해야 한다. [GitHub 공식 예약 안내](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## 입력과 수신자

- 입력은 사람이 승인한 실행 폴더의 `run.json`·`messages.json`이다. 수업 D-14·D-3, 미발송 확인 안건 등 기존 `remind` 조건을 그대로 쓴다. 매일 같은 메일을 반복해서 보내지는 않는다.
- 수신 주소가 설정된 역할에게만 보낸다. 비어 있는 역할은 건너뛰고 발송 완료로 기록하지 않는다. 실제 주소와 SMTP 비밀번호는 커밋하지 않는다.
- 승인 입력과 SMTP 설정은 저장소의 암호화된 Actions Secrets로 별도 등록한다. Notion 토큰·LLM 키·개인 DB ID는 올리지 않는다. [Secrets 공식 안내](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- 저장소 기본 `messaging.allow_send`는 `false`다. 클라우드용 입력 사본에만 `true`를 넣고, 저장소 변수 `EDURENEW_REMINDERS_ENABLED=true`일 때만 실행한다.
- 일정이나 승인 결과가 달라지면 아래 준비 명령으로 입력 Secret을 갱신한다. 기존 발송 기록은 유지한다.

## 준비와 활성화

아래 예시는 저장소 루트에서 실행한다. 경로는 실제로 확인한 승인 결과를 지정한다. 현재 운영 발송 기록이 없는 상태에서 임의로 빈 기록을 만들지 않는다.

```powershell
python -X utf8 -m edurenew.cloud_reminders prepare --run outputs/run-승인결과 --ledger outputs/sent_messages.json --env-file .env
```

이 명령은 `.cache/reminders/cloud/input.json`과 `smtp.json`만 만든다. 메일은 보내지 않는다. 두 파일은 비밀값과 승인 입력을 포함하므로 출력·커밋·공개 공유하지 않는다. 지정한 운영 기록을 새 클라우드 기록의 출발점으로 사용한다. 시연용 기록은 쓰지 않는다.

사용자에게 비밀값을 GitHub에 맡기는 것과 자동 발송 대상·내용을 확인받은 뒤 진행한다. 워크플로 파일은 기본 브랜치에 있어야 한다. GitHub CLI를 사용한다면 다음처럼 파일로 등록한다. 비밀값을 명령줄에 직접 쓰지 않는다.

```powershell
Get-Content .cache/reminders/cloud/input.json -Raw | gh secret set EDURENEW_REMINDER_INPUT
Get-Content .cache/reminders/cloud/smtp.json -Raw | gh secret set EDURENEW_SMTP
gh variable set EDURENEW_REMINDERS_ENABLED --body true
gh workflow run cloud-reminders.yml -f mode=initialize
# 위 실행 성공·발송 기록 산출물 저장을 확인한 뒤 미리 보기
gh workflow run cloud-reminders.yml -f mode=preview
# 미리 보기 성공과 수신 설정 확인 후, 실제 발송 검증이 허용된 경우에만 실행
gh workflow run cloud-reminders.yml -f mode=send
```

`initialize`는 발송하지 않는다. 클라우드 첫 실행에만 로컬 운영 기록을 등록하며, 이미 클라우드 기록이 있으면 그 기록을 이어받는다. 기본 브랜치 이외의 수동 실행은 차단한다. 활성화 후에는 같은 입력을 쓰는 PC의 Windows 예약 작업 또는 Mac launchd를 비활성화해 한 곳에서만 운영한다. 로컬 설정을 `true`로 켤 필요가 없다.

## 중복 방지와 기록

- 모든 실행을 같은 동시 실행 그룹에 넣는다. 직전 실행의 기록을 복구한 뒤 아직 보내지 않은 메시지만 보낸다. 수신자별 SMTP 성공 직후 기록을 저장한다.
- 기록은 `edurenew-reminder-state-실행ID-시도번호` 산출물의 `sent.json`으로 남긴다. 보관 기간 90일은 매일 실행되는 운영을 위한 가정이다. 다음 실행이 이어받아 새 산출물로 보관한다. 주소·메일 본문·SMTP 비밀번호는 이 산출물과 로그에 넣지 않는다.
- 일부 수신자 발송 후 오류가 나도 `always()` 단계에서 기록을 보존한다. 같은 실행 재시도는 바로 전 시도의 기록을 사용한다.
- 직전 실행의 기록이 없거나 손상·만료됐으면 **발송을 중단**한다. 오래된 기록이나 빈 기록으로 대체하지 않는다. Gmail 수신과 해당 실행 로그를 확인한 뒤 운영 기록을 복구해야 한다.
- SMTP 접수와 원격 산출물 저장은 하나의 트랜잭션이 아니다. SMTP 성공 직후 실행이 강제 종료되거나 산출물 업로드가 실패하면 다음 실행은 기록 유실로 중단한다. 받은 메일과 기록을 대조하기 전에는 재등록·기록 삭제로 재발송하지 않는다.

## 중지와 확인

발표 후 자동으로 끝낼 때는 저장소 변수 `EDURENEW_REMINDERS_END_DATE`를 마지막 발송일(한국 날짜, 예: `2026-12-03`)로 지정한다. 마지막 날에는 새 안건이 없어도 종료 안내를 수신 주소별 한 통씩 보낸다. 같은 주소로 설정된 여러 역할은 종료 안내 한 통으로 합친다. 같은 날 재시도해도 기록으로 중복을 막는다.

마지막 날의 예약 발송 또는 수동 `send` 처리 후에는 별도 정리 작업이 워크플로 자체를 비활성화한다. 정리 작업에는 해당 실행에만 유효한 기본 GitHub 토큰의 `actions: write` 권한만 부여하며, 메일 Secrets는 전달하지 않는다. 날짜가 지난 뒤에는 발송 코드도 메일 전송을 차단하므로 비활성화 API가 실패해도 이후 메일은 보내지 않는다. 마지막 실행의 발송이 실패해도 예약은 중지하므로 GitHub 실패 알림을 확인하고, 필요하면 마지막 날 안에 수동으로 재시도한다.

이 정리는 **예약 발송 중지**다. GitHub의 메일 Secrets 삭제와 Gmail 앱 비밀번호 폐기를 자동 처리하지 않는다. 이를 위해 관리자용 장기 토큰을 서버에 추가로 저장하지 않는다. 발표 후 해당 설정과 앱 비밀번호는 별도로 정리한다. 날짜 제한만 추가하는 설정 검증은 미리 보기로 수행하며 마지막 날 이전에 종료 안내를 실제 발송하지 않는다.

`EDURENEW_REMINDERS_ENABLED=false`로 바꾸거나 Actions 화면에서 이 워크플로를 비활성화한다. 이미 시작된 SMTP 전송을 취소하는 설정은 아니다. Actions 실행 결과에서 날짜·미발송 후보 수·실제 메일 수·주소가 없는 역할 수·검사 실패 수를 확인한다. 실패 알림은 저장소의 GitHub 알림 설정을 따른다.

초기화와 미리 보기는 오프라인 가짜 서비스 테스트와 구분해 실제 Actions에서 확인한다. 예약 등록 완료는 기본 브랜치 코드, Secrets, 활성화 변수, 초기 기록 보존, 원격 미리 보기 성공을 모두 확인한 경우에만 보고한다. 오전 9시 도래 검증은 실제 다음 예약 실행을 확인한 뒤 별도로 기록한다.
