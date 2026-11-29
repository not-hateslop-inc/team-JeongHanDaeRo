#!/bin/sh
# macOS용 메일 알림 실행기(tools/run_reminders.ps1과 같은 역할). launchd가 매일 부른다.
# 사용: tools/run_reminders.sh <python 경로> <outputs/run-… 폴더> [--preview]
set -u
PY="$1"; RUN="$2"; MODE="--send"
[ "${3:-}" = "--preview" ] && MODE=""
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGDIR="$ROOT/.cache/reminders/logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/$(date +%Y%m%d-%H%M%S)-$$.log"
cd "$ROOT" || exit 1
# --today 없음: CLI가 한국 시간 기준 실제 날짜를 쓴다. 예외 원문은 CLI가 이미 숨긴다.
EDURENEW_LLM=offline PYTHONIOENCODING=utf-8 "$PY" -X utf8 -m edurenew remind --run "$RUN" $MODE >"$LOG" 2>&1
CODE=$?
echo "Reminder exit code: $CODE; log: $LOG"
exit $CODE
