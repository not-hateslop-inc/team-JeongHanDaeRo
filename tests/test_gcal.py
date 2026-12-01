"""캘린더 사본 연동. 실제 구글 API는 부르지 않고 가짜 응답만 쓴다."""
import pytest

from edurenew.gcal import GCalClient, GCalError, create_copy, parse_ics, sync_sessions

CFG = {"gcal": {"original_id": "orig@group.calendar.google.com"}}
ICS = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20261210\r\nDTEND;VALUE=DATE:20261211\r\n"
       "UID:abc@google.com\r\nSUMMARY:Model Serving과 Adapter\r\n  배포\r\nDESCRIPTION:EDU-2026-H2-15\\, 김헤슬\r\n"
       "END:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART:20261217T090000Z\r\nUID:t@google.com\r\nSUMMARY:리허설\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


class FakeCal:
    def __init__(self, existing=()):
        self.events = {e["iCalUID"]: dict(e, id=f"id-{i}") for i, e in enumerate(existing)}
        self.log = []

    def __call__(self, method, path, body):
        self.log.append((method, path))
        if method == "POST" and path == "/calendars":
            return {"id": "copy@group.calendar.google.com"}
        if path.endswith("/events/import"):
            self.events[body["iCalUID"]] = dict(body, id=self.events.get(body["iCalUID"], {}).get("id", f"id-{len(self.events)}"))
            return self.events[body["iCalUID"]]
        if method == "GET":
            return {"items": list(self.events.values())}
        if method == "DELETE":
            uid = next(k for k, v in self.events.items() if path.endswith("/" + v["id"]))
            del self.events[uid]
            return {}
        raise AssertionError(path)


def rec(eid, d):
    return {"EDU-ID": eid, "세션명": f"세션 {eid}", "교육일": d, "조치": "유지", "변경 이력": ["OPS-035 타임아웃 추가"]}


def state(approved):
    return {"approval": {"approved": approved},
            "records": [rec("EDU-2027-H1-01", "2027-03-04"), rec("EDU-2027-H1-02", "2027-03-11")]}


def test_parse_ics_unfolds_lines_and_reads_dates():
    evs = parse_ics(ICS)
    assert evs[0]["summary"] == "Model Serving과 Adapter 배포"
    assert evs[0]["start"] == "2026-12-10" and evs[0]["all_day"]
    assert evs[0]["description"] == "EDU-2026-H2-15, 김헤슬"
    assert evs[1]["start"] == "2026-12-17T09:00:00Z" and not evs[1]["all_day"]


def test_create_copy_imports_original_events():
    fake = FakeCal()
    res = create_copy(GCalClient(transport=fake), CFG, parse_ics(ICS))
    assert res == {"id": "copy@group.calendar.google.com", "imported": 2}
    assert fake.events["abc@google.com"]["end"] == {"date": "2026-12-11"}


def test_sync_upserts_approved_and_removes_only_dropped_agent_events():
    fake = FakeCal(existing=[{"iCalUID": "abc@google.com", "summary": "원본 일정"},
                             {"iCalUID": "edurenew-EDU-2027-H1-10", "summary": "지난 승인"}])
    res = sync_sessions(CFG, state(["EDU-2027-H1-01"]), GCalClient(transport=fake), cal_id="copy@x")
    assert res["upserted"] == ["EDU-2027-H1-01"] and res["removed"] == ["EDU-2027-H1-10"]
    assert "abc@google.com" in fake.events  # 원본에서 가져온 일정은 보존
    ev = fake.events["edurenew-EDU-2027-H1-01"]
    assert ev["start"] == {"date": "2027-03-04"} and ev["end"] == {"date": "2027-03-05"}
    assert "OPS-035 타임아웃 추가" in ev["description"]
    sync_sessions(CFG, state(["EDU-2027-H1-01"]), GCalClient(transport=fake), cal_id="copy@x")
    assert sum(k.startswith("edurenew-") for k in fake.events) == 1  # 다시 실행해도 중복 없음


def test_sync_refuses_original_and_skips_zero_approvals():
    fake = FakeCal()
    with pytest.raises(GCalError):
        sync_sessions(CFG, state(["EDU-2027-H1-01"]), GCalClient(transport=fake), cal_id=CFG["gcal"]["original_id"])
    with pytest.raises(GCalError):
        sync_sessions(CFG, state(["EDU-2027-H1-01"]), GCalClient(transport=fake), cal_id="")
    assert sync_sessions(CFG, state([]), GCalClient(transport=fake), cal_id="copy@x")["skipped"]
    assert not fake.log
