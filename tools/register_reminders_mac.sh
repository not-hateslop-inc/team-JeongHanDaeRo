#!/bin/sh
# macOS 매일 자동 실행 등록(tools/register_reminders.ps1과 같은 역할). launchd 사용자 에이전트로 등록한다.
# cron은 ~/Library 아래 저장소를 macOS 권한(TCC) 때문에 못 읽는 경우가 있어 launchd를 쓴다.
# 사용: tools/register_reminders_mac.sh <outputs/run-… 폴더> [python 경로] [HH:MM, 기본 09:00]
# 해제: launchctl unload ~/Library/LaunchAgents/com.edurenew.reminders.plist && rm 같은 파일
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$(cd "$1" && pwd)"
PY="${2:-$ROOT/.venv/bin/python}"
AT="${3:-09:00}"
LABEL="com.edurenew.reminders"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
[ -f "$RUN/messages.json" ] || { echo "messages.json 없음 — 승인된 run 결과를 먼저 만드세요" >&2; exit 1; }
[ -x "$PY" ] || { echo "python 경로 확인: $PY" >&2; exit 1; }
case "$AT" in [01][0-9]:[0-5][0-9]|2[0-3]:[0-5][0-9]) ;; *) echo "시간 형식은 HH:MM" >&2; exit 1 ;; esac
TZNAME="$(readlink /etc/localtime | sed 's|.*zoneinfo/||')"
[ "$TZNAME" = "Asia/Seoul" ] || { echo "Mac 시간대가 Asia/Seoul이어야 합니다(현재 $TZNAME)" >&2; exit 1; }
[ ! -e "$PLIST" ] || { echo "이미 등록됨: $PLIST — 확인 후 해제하고 다시 등록하세요" >&2; exit 1; }
H=$(expr "${AT%:*}" + 0); M=$(expr "${AT#*:}" + 0)
mkdir -p "$HOME/Library/LaunchAgents"
cat >"$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/bin/sh</string><string>$ROOT/tools/run_reminders.sh</string><string>$PY</string><string>$RUN</string>
  </array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$H</integer><key>Minute</key><integer>$M</integer></dict>
  <key>WorkingDirectory</key><string>$ROOT</string>
</dict></plist>
PL
plutil -lint "$PLIST" >/dev/null
launchctl load "$PLIST"
echo "등록: 매일 $AT (한국 시간). 로그: $ROOT/.cache/reminders/logs"
echo "해제: launchctl unload \"$PLIST\" && rm \"$PLIST\""
