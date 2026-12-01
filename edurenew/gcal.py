"""공통 캘린더 사본 연동 (Google Calendar API v3, 추가 패키지 없음).

- 원본 공통 캘린더는 읽기 전용: 공개 ICS만 읽는다. 쓰기는 한나 계정에 만든 사본 캘린더에만 한다.
- 인증: .env 의 GCAL_CLIENT_ID·GCAL_CLIENT_SECRET·GCAL_REFRESH_TOKEN(tools/gcal_auth.py로 발급). 저장소에 올리지 않는다.
- 동기화: 승인된 2027 회차를 종일 일정으로 넣는다. iCalUID 'edurenew-<EDU-ID>' 로 같은 회차는 갱신하고,
  이번 승인에서 빠진 회차의 에이전트 일정만 지운다. 원본에서 가져온 일정은 건드리지 않는다.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

API = "https://www.googleapis.com/calendar/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UID_PREFIX = "edurenew-"


class GCalError(RuntimeError):
    pass


def set_env(path, key: str, value: str) -> None:
    """로컬 .env 의 key 값을 바꾸거나 추가한다(값은 화면에 출력하지 않는다)."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")] + [f"{key}={value}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[key] = value


def ics_url(calendar_id: str) -> str:
    return f"https://calendar.google.com/calendar/ical/{urllib.parse.quote(calendar_id)}/public/basic.ics"


def parse_ics(text: str) -> list[dict]:
    """공개 ICS → [{uid, summary, start, end, all_day, description}]. 접힌 줄(RFC 5545 3.1)을 편다."""
    lines, out, cur = [], [], None
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    for line in lines:
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT" and cur is not None:
            if cur.get("start"):
                out.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, val = line.split(":", 1)
            name, params = key.split(";")[0], key[len(key.split(";")[0]):]
            val = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";")
            if name == "UID":
                cur["uid"] = val
            elif name == "SUMMARY":
                cur["summary"] = val
            elif name == "DESCRIPTION":
                cur["description"] = val
            elif name in ("DTSTART", "DTEND"):
                k = "start" if name == "DTSTART" else "end"
                if "VALUE=DATE" in params or len(val) == 8:
                    cur[k], cur["all_day"] = f"{val[:4]}-{val[4:6]}-{val[6:8]}", True
                else:  # 20261210T090000Z → RFC3339
                    v = val.rstrip("Z")
                    cur[k] = f"{v[:4]}-{v[4:6]}-{v[6:8]}T{v[9:11]}:{v[11:13]}:{v[13:15]}" + ("Z" if val.endswith("Z") else "")
                    cur.setdefault("all_day", False)
    return out


def _when(ev: dict, key: str) -> dict:
    v = ev.get(key) or ev["start"]
    if ev.get("all_day"):
        if key == "end" and v == ev["start"]:
            v = (date.fromisoformat(v) + timedelta(days=1)).isoformat()  # 종일 일정 end는 다음 날(배타적)
        return {"date": v}
    return {"dateTime": v, "timeZone": "Asia/Seoul"}


class GCalClient:
    def __init__(self, transport=None, timeout: int = 30):
        self.transport = transport  # 테스트용: (method, path, body) -> dict
        self.timeout = timeout
        self._token = None
        self.calls = 0

    def _access_token(self) -> str:
        if self._token:
            return self._token
        need = ("GCAL_CLIENT_ID", "GCAL_CLIENT_SECRET", "GCAL_REFRESH_TOKEN")
        if not all(os.getenv(k) for k in need):
            raise GCalError("캘린더 인증값이 없습니다 — .env에 GCAL_CLIENT_ID·GCAL_CLIENT_SECRET 넣고 tools/gcal_auth.py 실행")
        body = urllib.parse.urlencode({"client_id": os.getenv("GCAL_CLIENT_ID"), "client_secret": os.getenv("GCAL_CLIENT_SECRET"),
                                       "refresh_token": os.getenv("GCAL_REFRESH_TOKEN"), "grant_type": "refresh_token"}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=self.timeout) as r:
                self._token = json.loads(r.read())["access_token"]
        except urllib.error.HTTPError as e:
            raise GCalError(f"캘린더 토큰 갱신 실패 HTTP {e.code} — tools/gcal_auth.py로 다시 발급") from None
        return self._token

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        self.calls += 1
        if self.transport:
            return self.transport(method, path, body)
        req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self._access_token()}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise GCalError(f"{method} {path} → HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from None

    def list_events(self, cal_id: str) -> list[dict]:
        out, token = [], None
        while True:
            q = {"maxResults": 2500, "showDeleted": "false"} | ({"pageToken": token} if token else {})
            r = self.request("GET", f"/calendars/{urllib.parse.quote(cal_id)}/events?{urllib.parse.urlencode(q)}")
            out += r.get("items", [])
            token = r.get("nextPageToken")
            if not token:
                return out

    def import_event(self, cal_id: str, ev: dict) -> dict:
        # events.import: 같은 iCalUID가 있으면 갱신 → 여러 번 실행해도 중복이 생기지 않는다.
        return self.request("POST", f"/calendars/{urllib.parse.quote(cal_id)}/events/import", ev)


def _guard(cal_id: str, cfg: dict) -> None:
    if not cal_id:
        raise GCalError("사본 캘린더 ID가 없습니다 — .env GCAL_COPY_ID (tools/gcal_bootstrap.py가 만든 캘린더)")
    if cal_id == cfg.get("gcal", {}).get("original_id"):
        raise GCalError("원본 공통 캘린더에는 쓰지 않습니다 — 사본 캘린더 ID를 넣으세요")


def create_copy(client: GCalClient, cfg: dict, ics_events: list[dict], title: str = "공통 일정 (EduRenew 사본)") -> dict:
    """사본 캘린더를 새로 만들고 원본 공개 ICS 일정을 그대로 가져온다."""
    cal = client.request("POST", "/calendars", {"summary": title, "timeZone": "Asia/Seoul"})
    _guard(cal["id"], cfg)
    for ev in ics_events:
        client.import_event(cal["id"], {"iCalUID": ev.get("uid") or f"orig-{ev['start']}-{ev.get('summary', '')}",
                                        "summary": ev.get("summary", ""), "description": ev.get("description", ""),
                                        "start": _when(ev, "start"), "end": _when(ev, "end")})
    return {"id": cal["id"], "imported": len(ics_events)}


def session_event(rec: dict) -> dict:
    eid, d = rec["EDU-ID"], rec["교육일"]
    desc = [f"조치: {rec.get('조치', '')}", f"담당: {rec.get('담당 부서', '')} {rec.get('담당자', '')}",
            f"난이도: {rec.get('난이도', '')} · 실습 저장소: {rec.get('실습 저장소') or '없음'}"]
    if rec.get("관련 행사(EVT-ID)"):
        desc.append("관련 행사: " + ", ".join(rec["관련 행사(EVT-ID)"]))
    if rec.get("변경 이력"):
        desc += ["", "변경 사항:"] + [f"- {x}" for x in rec["변경 이력"]]
    desc += ["", "EduRenew 승인 결과에서 자동 생성 · 노션 사본과 같은 내용"]
    return {"iCalUID": f"{UID_PREFIX}{eid}", "summary": f"[{eid}] {rec['세션명']}", "description": "\n".join(desc),
            "start": {"date": d}, "end": {"date": (date.fromisoformat(d) + timedelta(days=1)).isoformat()}}


def sync_sessions(cfg: dict, state: dict, client: GCalClient | None = None, cal_id: str | None = None) -> dict:
    """승인된 2027 회차를 사본 캘린더에 반영한다. 승인 0건이면 쓰지 않는다."""
    cal_id = cal_id or os.getenv("GCAL_COPY_ID", "")
    _guard(cal_id, cfg)
    approved = set(state.get("approval", {}).get("approved", []))
    if not approved:
        return {"upserted": [], "removed": [], "skipped": "승인 0건 — 캘린더에 쓰지 않음"}
    client = client or GCalClient()
    recs = [r for r in state["records"] if r["EDU-ID"] in approved and r.get("교육일")]
    for r in recs:
        client.import_event(cal_id, session_event(r))
    keep = {f"{UID_PREFIX}{r['EDU-ID']}" for r in recs}
    removed = []
    for ev in client.list_events(cal_id):
        uid = ev.get("iCalUID", "")
        if uid.startswith(UID_PREFIX) and uid not in keep:  # 에이전트가 넣은 일정만 정리
            client.request("DELETE", f"/calendars/{urllib.parse.quote(cal_id)}/events/{ev['id']}")
            removed.append(uid[len(UID_PREFIX):])
    return {"calendar": cal_id, "upserted": [r["EDU-ID"] for r in recs], "removed": removed, "api_calls": client.calls}
