"""구글 캘린더 사본 쓰기 권한 1회 발급 → .env GCAL_REFRESH_TOKEN 저장 (추가 패키지 없음).

준비: Google Cloud 콘솔에서 Calendar API 사용 설정, OAuth 클라이언트(데스크톱 앱) 생성,
      .env 에 GCAL_CLIENT_ID·GCAL_CLIENT_SECRET 입력.
실행: python tools/gcal_auth.py → 브라우저에서 본인 계정으로 허용 → 토큰이 .env에 저장된다(화면에 출력하지 않음).
"""
from __future__ import annotations

import http.server
import json
import os
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edurenew import llm  # noqa: E402,F401 — .env 로드
from edurenew.gcal import TOKEN_URL, set_env  # noqa: E402

SCOPE = "https://www.googleapis.com/auth/calendar"  # 사본 캘린더 생성·일정 쓰기에 필요


def main() -> int:
    cid, secret = os.getenv("GCAL_CLIENT_ID"), os.getenv("GCAL_CLIENT_SECRET")
    if not (cid and secret):
        print("먼저 .env 에 GCAL_CLIENT_ID·GCAL_CLIENT_SECRET 를 넣으세요 (데스크톱 앱 OAuth 클라이언트)", file=sys.stderr)
        return 2
    state, got = secrets.token_urlsafe(16), {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("완료 — 이 창을 닫고 터미널로 돌아가세요.".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(
        {"client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
         "access_type": "offline", "prompt": "consent", "state": state})
    print("브라우저에서 구글 계정으로 허용하세요. 창이 안 열리면 아래 주소를 여세요:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    if "error" in got:
        print(f"허용되지 않음: {got['error']}", file=sys.stderr)
        return 3
    body = urllib.parse.urlencode({"code": got["code"], "client_id": cid, "client_secret": secret,
                                   "redirect_uri": redirect, "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=30) as r:
        tok = json.loads(r.read())
    if not tok.get("refresh_token"):
        print("refresh_token을 받지 못했습니다 — 구글 계정 보안 설정에서 앱 접근을 지우고 다시 실행", file=sys.stderr)
        return 4
    set_env(ROOT / ".env", "GCAL_REFRESH_TOKEN", tok["refresh_token"])
    print("저장 완료: .env GCAL_REFRESH_TOKEN (값은 출력하지 않음). 다음: python tools/gcal_bootstrap.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
