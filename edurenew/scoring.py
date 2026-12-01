"""판정 엔진: 하드 게이트 → 1차 노후도(내부 증거) → 2차 동향 정합(외부 사건) → 정렬값 → 조치.

근거 문헌
- D1 시간 노후: 지식 반감기(Machlup) — 1−0.5^(경과월/H)
- D2 실습 노후: libyears(CHAOSS, Cox 2015)의 '사용 버전과 최신 버전의 격차' 개념, README의 대체 안내 문구
- D3 내용 최신성: QM Higher Ed Rubric 4.4 '최신 이론·실무 반영' — 근거 문장 없으면 판정하지 않음
- D4 무결성: ROT(Redundant·Outdated·Trivial) 콘텐츠 감사 — 깨진 링크·중복·끊긴 버전 계보
- D5 학습자 반응: Kirkpatrick 1수준(반응) — 회고·피드백
- 전체 구조: CIPP(1차 = Input/Process/Product, 2차 = Context). 평가(점수)와 결정(예산·일정)을 분리한다.
"""
from __future__ import annotations

import re
from datetime import date

from .snapshot import Snapshot
from .d3_evidence import current_teaching
from .d3_evidence import SELECTION_SYSTEM as D3_SYSTEM, SELECTION_SCHEMA, evidence_candidates, resolve_selection
from .review_examples import prompt_examples

ACTIONS = ("유지", "수정", "이전 버전 표시", "통합", "확인 필요")


def req_below_major(spec: str, major: int) -> bool:
    """requirements 지정 범위의 상한이 major 미만인지 (예: '>=0.3,<0.4' → 1.x 이전)."""
    m = re.search(r"<\s*(\d+)(?:\.(\d+))?", spec or "")
    if not m:
        return False
    upper_major = int(m.group(1))
    return upper_major < major or (upper_major == major and not m.group(2))


def months_between(a: date, b: date) -> float:
    return max(0.0, (b - a).days / 30.44)


def _repo_for(snap: Snapshot, s: dict) -> dict | None:
    return snap.repos.get(s["repo"]) if s.get("repo") else None


def migration_gate(snap: Snapshot, s: dict, repo: dict | None) -> dict | None:
    """핵심 기술이 공식 마이그레이션 문서로 대체 확정된 경우 → 점수와 무관하게 '수정'(또는 다음 버전이 있으면 '이전 버전 표시')."""
    if not repo:
        return None
    for ent in snap.signals["entities"]:
        if not ent.get("core") or not ent.get("official_replacement"):
            continue
        if repo["flags"].get("uses_agentexecutor") and any(m in ("AgentExecutor", "initialize_agent") for m in ent.get("match", [])):
            rep = ent["official_replacement"]
            return {"gate": "마이그레이션", "entity": ent["entity"], "by": rep["by"], "url": rep["url"],
                    "evidence": repo["evidence"].get("uses_agentexecutor", repo["repo"])}
    return None


def ops035_gate(snap: Snapshot, s: dict, repo: dict | None) -> dict | None:
    """OPS-035: API를 호출하는 Agent 실습 자료에 중단 조건·타임아웃·재시도 제한·실행 로그가 없으면 '수정'. 키 표기 누락은 보완 항목."""
    if not repo or not (repo["flags"].get("calls_llm") and repo["flags"].get("is_agent")):
        return None
    items = snap.ops_rules["rules"][0]["gate_items"]
    flags = repo["flags"]
    lib_retry = any(r["package"] in ("openai", "langchain-openai") for r in repo["requirements"])
    missing_hard = [items[k] for k in ("has_step_limit", "has_timeout", "has_trace") if not flags.get(k)]
    missing_soft = []
    if not flags.get("has_retry"):
        if lib_retry:
            missing_soft.append("재시도 제한 명시(현재 클라이언트 기본값 max_retries=2에 의존)")
        else:
            missing_hard.append(items["has_retry"])
    if not flags.get("has_key_label"):
        missing_soft.append(items["has_key_label"])
    return {"gate": "OPS-035", "hard_fail": bool(missing_hard), "missing": missing_hard, "missing_soft": missing_soft,
            "evidence": {k: repo["evidence"].get(k) for k in ("has_step_limit", "has_timeout", "has_retry", "has_trace")}}


def d1_time(cfg: dict, snap: Snapshot, s: dict) -> tuple[float | None, str]:
    fams = s.get("families") or ["운영"]
    hl = cfg["scoring"]["half_life_months"]
    H = min(hl.get(f, 24) for f in fams)
    base = s.get("date") or s.get("written")
    if not base:
        return None, "교육일·작성일 없음"
    m = months_between(date.fromisoformat(base), snap.reference_date)
    if date.fromisoformat(base) > snap.reference_date:
        return None, f"미실시 회차(교육일 {base}) — 측정 안 함"
    return round(1 - 0.5 ** (m / H), 3), f"경과 {m:.1f}개월, 반감기 H={H}개월({'/'.join(fams)})"


def d2_practice(snap: Snapshot, s: dict, repo: dict | None, gate: dict | None = None) -> tuple[float | None, str]:
    if gate:
        return None, f"게이트 근거({gate['entity']})와 같은 사실 — 재감점하지 않음"
    if not repo:
        if s.get("repo"):
            return 1.0, f"실습 저장소 링크가 조직에 없음({s['repo']})"
        return None, "실습 저장소 없음(측정 안 함)"
    if repo["self_deprecation"]:
        return 1.0, f"README 대체 안내: {repo['self_deprecation'][0][:80]}"
    score, why = 0.0, []
    for req in repo["requirements"]:
        for ent in snap.signals["entities"]:
            mr = ent.get("match_requirement")
            if not mr or mr["package"] != req["package"]:
                continue
            if "major_below" in mr:
                if req_below_major(req["spec"], mr["major_below"]):
                    score = max(score, 0.8)
                    why.append(f"{req['package']}{req['spec']} ({mr['major_below']}.x 이전 버전 고정)")
            elif ent.get("internal_policy"):
                if not any(r["package"] == "playwright" for r in repo["requirements"]):
                    score = max(score, 0.4)
                    why.append(f"{req['package']} 단독 (사내 정책: 새 수집기는 Playwright)")
    return score, ("; ".join(why) or "requirements 대체 신호 없음")


def d3_content(snap: Snapshot, s: dict, llm_judgement: dict | None, gate: dict | None = None) -> tuple[float | None, str]:
    if llm_judgement and llm_judgement.get(s["edu_id"]):
        j = llm_judgement[s["edu_id"]]
        return j["score"], f"LLM 판정: {j['reason']} — 근거: '{j['quote']}'"
    text = snap.context.get(s["edu_id"], "")
    for ent in snap.signals["entities"]:
        if gate and ent["entity"] == gate.get("entity"):
            continue
        for m in ent.get("match", []):
            if m in text and ent.get("official_replacement"):
                quote = next((line for line in text.splitlines() if m in line and current_teaching(line)), None)
                if quote:
                    return 1.0, f"본문이 대체된 기술({m})을 현재 실습으로 다룸 — 근거: '{quote}'"
    return None, "본문 전체 판정은 LLM 모드에서 수행(오프라인: 측정 안 함)"


def d4_integrity(snap: Snapshot, s: dict, repo: dict | None, all_ids: set[str]) -> tuple[float, list[str], list[str]]:
    """반환: 점수, 학습자 피해가 있는 결함, 메타데이터 정비 목록(점수 밖)."""
    harm, meta = [], []
    sid = s["edu_id"]
    if s.get("repo") and not repo:
        harm.append(f"깨진 실습 저장소 링크: {s['repo']}")
    if repo and sid not in repo["edu_ids"]:
        harm.append(f"실습 저장소 README에 {sid} 없음({repo['repo']}가 다른 회차를 가리킴)")
    if sid in s.get("next", []):
        meta.append("다음 버전이 자기 자신을 가리킴")
    for n in s.get("next", []):
        nx = snap.session(n)
        if nx and sid not in nx.get("prev", []) and n != sid:
            meta.append(f"버전 관계 비대칭: {sid}→{n} 이지만 {n}의 이전 버전에 {sid} 없음")
    if len(s.get("next", [])) != len(set(s.get("next", []))):
        meta.append("다음 버전 중복 연결")
    if not s.get("owner"):
        meta.append("담당자 빈칸")
    ref = snap.reference_date.isoformat()
    if s.get("status") == "예정" and s.get("date") and s["date"] < ref:
        meta.append(f"교육일 {s['date']}이 기준일 {ref}보다 앞인데 상태 '예정' — 상태 갱신 누락")
    if not s.get("repo"):
        for r in snap.repos.values():
            if sid in r["edu_ids"]:
                meta.append(f"실습 저장소 속성 빈칸 — README로 역채움 가능: {r['repo']}")
                break
    return min(1.0, 0.34 * len(harm)), harm, meta


FEEDBACK_COVERED_UNTIL = {"2025 하반기": "2025-12-31", "2026 상반기": "2026-06-30", "2026 하반기": "2026-10-22"}


def d5_feedback(snap: Snapshot, s: dict) -> tuple[float | None, list[str]]:
    hits = [f for f in snap.feedback if s["edu_id"] in f.get("sessions", []) and f.get("type") != "메타데이터"]
    meta = [f for f in snap.feedback if s["edu_id"] in f.get("sessions", []) and f.get("type") == "메타데이터"]
    note = [f"{f['id']} 메타데이터 의견({f['status']}): '{f['text'][:40]}' — 점수 밖 정비 목록" for f in meta]
    if not hits:
        until = FEEDBACK_COVERED_UNTIL.get(s["half"])
        if until and s.get("date") and s["date"] <= until:
            return 0.0, note + ["회고·피드백이 덮는 기간인데 지적 없음"]
        return None, note + ["이 회차를 덮는 회고·피드백이 아직 없음 — 측정 안 함"]
    score, why = 0.0, []
    for f in hits:
        n = f.get("count") or 1
        if f["status"] == "미반영":
            score = max(score, min(1.0, 0.6 + 0.1 * n))
            why.append(f"{f['id']} 미반영: '{f['text'][:40]}' ({f['source']})")
        elif f["status"] == "반영":
            if f.get("resolved_by", "").startswith("EDU-") and s["edu_id"] not in f["resolved_by"]:
                score = max(score, 0.5)
                why.append(f"{f['id']} 다음 버전에서 반영됨({f['resolved_by']})")
            else:
                why.append(f"{f['id']} 이 회차 안에서 반영됨({f['resolved_by']}) — 감점 없음")
        elif f["status"] == "확인 필요":
            score = max(score, 0.3)
            why.append(f"{f['id']} 확인 필요: '{f['text'][:40]}' ({f.get('count') or ''}건)")
    return round(score, 3), why


def align_score(cfg: dict, snap: Snapshot, s: dict, repo: dict | None, gate: dict | None) -> tuple[float | None, float, list[str]]:
    """2차 동향 정합. 게이트로 이미 반영한 core 기술은 빼고 계산한다(이중 반영 방지)."""
    matched, replaced, declining, why = [], 0, 0, []
    text = snap.context.get(s["edu_id"], "") + (repo["readme"] if repo else "")
    reqs = {r["package"]: r["spec"] for r in (repo["requirements"] if repo else [])}
    for ent in snap.signals["entities"]:
        if gate and ent["entity"] == gate.get("entity"):
            continue
        hit = any(m in text for m in ent.get("match", []))
        mr = ent.get("match_requirement")
        if mr and mr["package"] in reqs:
            hit = hit or ("major_below" not in mr) or req_below_major(reqs[mr["package"]], mr["major_below"])
        if not hit:
            continue
        matched.append(ent["entity"])
        if ent.get("official_replacement"):
            replaced += 1
            why.append(f"{ent['entity']} → {ent['official_replacement']['by']} ({ent['official_replacement']['url']})")
        elif ent.get("internal_policy"):
            declining += 1
            why.append(f"{ent['entity']}: {ent['internal_policy']['evidence']}")
    if not matched:
        return None, 0.0, ["매칭된 외부 신호 없음"]
    w = cfg["scoring"]["align_weights"]
    p_rep, p_dec = replaced / len(matched), declining / len(matched)
    c2 = 1.0  # 매칭된 기술 모두 공식 문서 또는 사내 정책 근거가 있음
    return round(100 * (1 - w["P_rep"] * p_rep - w["P_dec"] * p_dec), 1), c2, why


def score_all(cfg: dict, snap: Snapshot, llm_judgement: dict | None = None) -> list[dict]:
    W = cfg["scoring"]["weights"]
    all_ids = {s["edu_id"] for s in snap.sessions}
    results = []
    for s in snap.sessions:
        repo = _repo_for(snap, s)
        g_mig = migration_gate(snap, s, repo)
        g_ops = ops035_gate(snap, s, repo)
        d1, why1 = d1_time(cfg, snap, s)
        d2, why2 = d2_practice(snap, s, repo, g_mig)
        d3, why3 = d3_content(snap, s, llm_judgement, g_mig)
        d4, harm, meta = d4_integrity(snap, s, repo, all_ids)
        d5, why5 = d5_feedback(snap, s)
        dims = {"D1": d1, "D2": d2, "D3": d3, "D4": d4, "D5": d5}
        measured = {k: v for k, v in dims.items() if v is not None}
        cov = sum(W[k] for k in measured) / sum(W.values())
        stale = sum(W[k] * v for k, v in measured.items()) / sum(W[k] for k in measured) if measured else None
        health = round(100 * (1 - stale), 1) if stale is not None else None
        health_raw = health
        if cov < cfg["scoring"]["coverage_min"]:
            health = None  # 측정된 항목만으로 다시 나누면 근거 11%인 회차도 100점이 된다(OECD·JRC 핸드북 결측 처리) → '측정 부족'
        align, c2, why_al = align_score(cfg, snap, s, repo, g_mig)
        w = cfg["scoring"]["trend_weight_base"] * c2 if align is not None else 0.0
        sort_val = round((1 - w) * health + w * align, 1) if health is not None and align is not None else health
        results.append({
            "edu_id": s["edu_id"], "title": s["title"], "half": s["half"], "date": s["date"], "status": s["status"],
            "families": s["families"], "repo": s.get("repo"), "next": s.get("next", []), "post": s.get("post", []),
            "gates": {"migration": g_mig, "ops035": g_ops}, "repo_flags": (repo or {}).get("flags", {}), "notion_page_id": s.get("notion_page_id"), "notion_url": s.get("notion_url"),
            "dims": dims, "why": {"D1": why1, "D2": why2, "D3": why3, "D4": harm, "D5": why5},
            "maintenance": meta, "coverage": round(cov, 2), "health": health, "health_raw": health_raw,
            "align": align, "align_why": why_al, "w": round(w, 3), "sort": sort_val,
        })
    _assign_actions(cfg, snap, results)
    return results


REUSE_RE = re.compile(r"(합쳐|합친|압축|다시 사용|다시 썼|복사해|복사|기본으로|그대로 쓰|재사용|운영안을)")


def body_supersessions(snap: Snapshot) -> dict[str, list[str]]:
    """본문이 '이전 자료를 합쳐/복사해/다시 사용'이라고 말하는데 버전 relation이 비어 있는 경우를 찾는다."""
    out: dict[str, list[str]] = {}
    for later in snap.sessions:
        text = snap.context.get(later["edu_id"], "")
        if not REUSE_RE.search(text):
            continue
        for m in re.finditer(r"EDU-\d{4}-H[12]-\d{2}", text):
            old = m.group(0)
            if old[:12] >= later["edu_id"][:12]:  # 같은 반기·이후 반기 언급은 제외 (예: 'EDU-2026-H1' < 'EDU-2026-H2')
                continue
            os_ = snap.session(old)
            if os_ and later["edu_id"] not in os_.get("next", []):
                out.setdefault(old, []).append(later["edu_id"])
    return out


def _assign_actions(cfg: dict, snap: Snapshot, results: list[dict]) -> None:
    th = cfg["scoring"]["fix_threshold"]
    by_body = body_supersessions(snap)
    latest = max(r["half"] for r in results)
    for r in results:
        reasons = []
        for later in by_body.get(r["edu_id"], []):
            r["maintenance"].append(f"다음 버전 relation 누락: {later} 본문이 이 회차를 재사용·통합한다고 적음")
        valid_next = [n for n in r["next"] if n != r["edu_id"]] + by_body.get(r["edu_id"], [])
        superseded = bool(valid_next)
        if superseded:
            r["action"] = "이전 버전 표시"
            reasons.append(f"다음 버전 있음: {', '.join(sorted(set(valid_next)))} (11/21 결정: 지우지 않고 '이전 버전 기준' 표시)")
            if r["gates"]["migration"]:
                reasons.append(f"마이그레이션 게이트 적중: {r['gates']['migration']['entity']} → {r['gates']['migration']['by']}")
        elif r["status"] == "예정":
            r["action"] = "확인 필요"
            reasons.append(f"미실시 회차(교육일 {r['date']}) — 실시·피드백 후 판정 (측정 커버리지 {r['coverage']:.0%})")
        elif r["coverage"] < cfg["scoring"]["coverage_min"]:
            r["action"] = "확인 필요"
            reasons.append(f"측정 커버리지 {r['coverage']:.0%} < {cfg['scoring']['coverage_min']:.0%} (판정 보류)")
        elif r["gates"]["migration"]:
            r["action"] = "수정"
            reasons.append(f"마이그레이션 게이트: {r['gates']['migration']['entity']} → {r['gates']['migration']['by']}")
        elif r["gates"]["ops035"] and r["gates"]["ops035"]["hard_fail"]:
            r["action"] = "수정"
            reasons.append(f"OPS-035 게이트: {', '.join(r['gates']['ops035']['missing'])} 없음")
        elif r["sort"] is not None and r["sort"] < th:
            r["action"] = "수정"
            reasons.append(f"정렬값 {r['sort']} < 기준 {th}")
        elif any("미반영" in w and "메타데이터" not in w for w in r["why"]["D5"]):
            r["action"] = "수정"
            reasons.append("약속하고 미반영된 회고 의견(내용)")
        else:
            r["action"] = "유지"
            replaced = [w for w in r["align_why"] if " → " in w]  # 공식 대체 근거가 있는 기술 신호
            if r["half"] != latest and replaced:
                # 11/21 결정: 오래된 코드가 든 자료는 지우지 말고 상단에 '이전 버전 기준' 표시(후속 회차가 없어도)
                r["action"] = "이전 버전 표시"
                reasons.append(f"후속 없음 · 공식 대체 기술 사용({replaced[0].split(' (')[0].replace('live:', '')}) — 11/21 결정: 상단에 '이전 버전 기준' 표시")
            elif r["half"] != latest:
                r["reference_only"] = True
                reasons.append("최근 반기 미편성 — 참고 자료로 유지(계속 운영 대상 아님)")
        if r["gates"]["ops035"] and r["gates"]["ops035"]["missing_soft"] and r["action"] == "유지":
            reasons.append(f"보완: {', '.join(r['gates']['ops035']['missing_soft'])}")
        promised = [w for w in r["why"]["D5"] if "메타데이터" in w and "미반영" in w]
        if promised:
            r["promise_unmet"] = promised
            reasons.append("약속하고 미반영된 의견(메타데이터) — 정비 목록 최우선")
        r["action_reasons"] = reasons


def _quote(text: str, word: str, w: int = 40) -> str:
    i = text.find(word)
    return text[max(0, i - w): i + len(word) + w].strip()


def sensitivity(cfg: dict, snap: Snapshot, factor: float = 0.5, llm_judgement: dict | None = None) -> dict:
    """가중치·반감기를 ±factor 바꿨을 때 '수정/유지' 판정이 바뀌는 세션 수 (등급 안정성 근거)."""
    import copy
    base = {r["edu_id"]: r["action"] for r in score_all(cfg, snap, llm_judgement)}
    flips = {}
    for label, mut in (("가중치 D1↑", ("weights", "D1", 1 + factor)), ("가중치 D1↓", ("weights", "D1", 1 - factor)),
                       ("반감기 H↑", ("half_life_months", None, 1 + factor)), ("반감기 H↓", ("half_life_months", None, 1 - factor)),
                       ("수정 기준 60→75", ("fix_threshold", "__", 75)), ("수정 기준 60→45", ("fix_threshold", "__", 45))):
        c = copy.deepcopy(cfg)
        sec, key, f = mut
        if key == "__":
            c["scoring"][sec] = f
        elif key:
            c["scoring"][sec][key] = c["scoring"][sec][key] * f
        else:
            c["scoring"][sec] = {k: v * f for k, v in c["scoring"][sec].items()}
        alt = {r["edu_id"]: r["action"] for r in score_all(c, snap, llm_judgement)}
        flips[label] = sorted(k for k in base if base[k] != alt[k])
    return flips


def llm_d3_judgements(snap: Snapshot, llm, ids: list[str]) -> tuple[dict, list[dict]]:
    """LLM D3 판정. quote가 본문의 부분문자열이 아니면 버린다(환각 차단). 반환: 채택 판정, 검증 로그."""
    import json as _json
    import re as _re
    out, logs = {}, []
    for sid in ids:
        text = snap.context.get(sid, "")
        if len(text) < 40:
            continue
        # 본문에 실제로 나오는 신호만 준다(전체 목록을 주면 모든 회차를 '대체됨'으로 판정하던 문제, 11/30 κ 검토)
        sig = [{"entity": e["entity"], "match": e.get("match"), "official_replacement": e.get("official_replacement")}
               for e in snap.signals["entities"] if any(m and m in text for m in e.get("match", []))]
        candidates = evidence_candidates(text, sig)
        if not candidates:
            logs.append({"node": "D3", "edu_id": sid, "accepted": False, "rejected": "현재 실습 근거 후보 없음"})
            continue
        system = D3_SYSTEM + prompt_examples()
        prompt = f"세션 {sid}의 현재 실습 원문 후보(JSON 데이터):\n" + _json.dumps(candidates, ensure_ascii=False)
        if hasattr(llm, "complete_structured"):
            raw = llm.complete_structured(system, prompt, SELECTION_SCHEMA)
        else:
            raw = llm.complete(system, prompt)
        reason = ""
        try:
            selection = _json.loads(_re.search(r"\{.*\}", raw or "", _re.S).group(0))
            j, reason = resolve_selection(selection, candidates, text, title=(snap.session(sid) or {}).get("title", ""))
            ok = j is not None
        except Exception:
            j, ok, reason = None, False, "JSON 파싱·형식 검증 실패"
        logs.append({"node": "D3", "edu_id": sid, "accepted": ok, **({"rejected": reason} if reason else {})})
        if ok:
            out[sid] = {"score": float(j["score"]), "reason": str(j.get("reason", ""))[:120], "quote": j["quote"],
                        "symbol": str(j.get("symbol") or ""), "signal_entity": j.get("signal_entity"), "evidence_id": j["evidence_id"],
                        "evidence_url": next(((e.get("official_replacement") or {}).get("url") for e in sig if e["entity"] == j.get("signal_entity")), None)}
    return out, logs


EVIDENCE_DOC_TYPES = {"커리큘럼 개요", "회고·피드백", "회의록"}  # plan §7: 점수 대상이 아니라 근거
PRACTICE_DOC_TYPES = {"과제 안내문", "사전 준비"}  # 세션의 '수정'(OPS-035 등 실습 코드 문제)을 물려받는 문서


MEETING_RE = re.compile(r"^일시:.*참석", re.M)
MAIN_RE = re.compile(r"\((H[12])-(\d{2})\)")


def _main_session(d: dict) -> str | None:
    """'과제 안내문: … (H2-03)'처럼 제목에 회차 코드가 있으면 그 문서의 반기로 EDU-ID를 만든다."""
    m, year = MAIN_RE.search(d.get("문서명", "")), (d.get("반기") or "")[:4]
    return f"EDU-{year}-{m.group(1)}-{m.group(2)}" if m and year.isdigit() else None


def score_docs(snap: Snapshot, scores: list[dict]) -> list[dict]:
    """교육·지식 문서 판정. 관련 세션 판정을 따르되, 본문이 공식 대체된 기술을 다루면 '수정'.
    우선순위(세션과 같음): 관련 세션이 이전 버전 → 이전 버전 표시 / 대체된 기술 → 수정 / 관련 세션 수정 → 수정 / 그 외 세션 판정."""
    by_id = {r["edu_id"]: r for r in scores}
    tech = [(m, (e.get("official_replacement") or {}).get("by") or "공식 문서 참조")
            for e in snap.signals["entities"] if e.get("official_replacement") for m in e.get("match", []) if m]
    out = []
    for d in snap.docs:
        body, kind = d.get("body", ""), d.get("문서 유형", "")
        sess = [by_id[x] for x in d.get("sessions", []) if x in by_id]
        main = _main_session(d)
        if main in {r["edu_id"] for r in sess}:
            sess = [by_id[main]]  # 제목에 회차 코드가 있으면 그 회차 판정만 따른다(함께 연결된 다른 회차 판정을 물려받지 않음)
        acts = {r["action"] for r in sess}
        hits = sorted({(m, by) for m, by in tech if m in body})
        if kind in EVIDENCE_DOC_TYPES:
            action, why = "근거 자료", [f"{kind}는 판정 대상이 아니라 근거(plan §7)"]
        elif MEETING_RE.search(body[:300]):
            action, why = "근거 자료", [f"본문이 회의록 형식(일시·참석) — 판정 근거로 봄. 정비: 원본 문서 유형을 '회의록'으로(현재 '{kind}')"]
        elif "이전 버전 표시" in acts:
            action, why = "이전 버전 표시", [f"관련 세션 {r['edu_id']}이 이전 버전" for r in sess if r["action"] == "이전 버전 표시"][:2]
        elif hits:
            action, why = "수정", [f"대체된 기술 {m} → {by} — 근거: '{_quote(body, m)}'" for m, by in hits][:3]
        elif "수정" in acts and kind in PRACTICE_DOC_TYPES:
            action, why = "수정", [f"관련 세션 {r['edu_id']} 수정: {r['action_reasons'][0]}" for r in sess if r["action"] == "수정"][:2]
        elif "수정" in acts:
            action, why = "유지", [f"관련 세션 {', '.join(r['edu_id'] for r in sess if r['action'] == '수정')} 수정 사유는 실습 코드 문제 — {kind}에는 해당 없음"]
        elif not sess:
            action, why = "확인 필요", ["관련 세션 속성이 비어 있음(메타데이터)"]
        elif acts == {"확인 필요"}:
            action, why = "확인 필요", [f"관련 세션 {', '.join(r['edu_id'] for r in sess)} 판정 보류"]
        else:
            action, why = "유지", [f"관련 세션 {', '.join(r['edu_id'] for r in sess)} 유지"]
        out.append({"doc_id": d["notion_page_id"], "title": d.get("문서명", ""), "type": kind, "half": d.get("반기", ""),
                    "sessions": d.get("sessions", []), "action": action, "reasons": why})
    return out
