"""검토 라벨과 에이전트 판정의 Cohen's κ. AI 검토를 사람 평가로 보고하지 않는다."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ACTIONS = {"유지", "수정", "이전 버전 표시", "통합", "확인 필요"}


def agreement(pairs):
    if not pairs:
        raise ValueError("라벨이 비어 있습니다. 실제 평가자의 판단을 입력하세요.")
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in ca.keys() | cb.keys()) / n ** 2
    return po, pe, (po - pe) / (1 - pe) if pe < 1 else None


def read_labels(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = [c for c in reader.fieldnames or [] if c.startswith("label(")]
        if len(columns) != 1 or not {"edu_id", "labeler", "note"} <= set(reader.fieldnames or []):
            raise ValueError("EDU-ID·label·labeler·note 헤더를 확인하세요.")
        rows = list(reader)
    seen, labelers, result = set(), set(), []
    for row in rows:
        sid = (row.get("edu_id") or "").strip()
        label, labeler = (row.get(columns[0]) or "").strip(), (row.get("labeler") or "").strip()
        if not sid or sid in seen:
            raise ValueError(f"비어 있거나 중복된 EDU-ID: {sid}")
        if label not in ACTIONS or not labeler or not (row.get("note") or "").strip():
            raise ValueError(f"{sid}: 판단·평가자·근거를 모두 입력하세요. 빈 라벨을 제외하고 계산하지 않습니다.")
        seen.add(sid)
        labelers.add(labeler)
        result.append((sid, label))
    if not result:
        raise ValueError("라벨이 비어 있습니다.")
    if len(labelers) != 1:
        raise ValueError("평가자마다 별도 파일로 계산하세요.")
    labeler = next(iter(labelers))
    is_ai = any(word in labeler.lower() for word in ("claude", "codex", "chatgpt", "ai", "llm"))
    return result, labeler, is_ai


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=ROOT / "data/eval/labels_template.csv")
    parser.add_argument("--scores", type=Path, help="기존 실행의 scores.json. 생략하면 오프라인 스냅샷 판정")
    args = parser.parse_args()
    try:
        rows, labeler, is_ai = read_labels(args.labels)
        if args.scores:
            scores = json.loads(args.scores.read_text(encoding="utf-8"))
            mode = f"기존 실행 파일: {args.scores} (입력·모델·실행일은 해당 실행 기록으로 확인)"
        else:
            from edurenew.scoring import score_all
            from edurenew.snapshot import load_config, load_snapshot

            cfg = load_config()
            scores = score_all(cfg, load_snapshot(cfg))
            mode = f"오프라인 스냅샷 / 기준일 {cfg['reference_date']} / 동향 추가 없음"
        by_id = {r["edu_id"]: r["action"] for r in scores}
        if len(by_id) != len(scores) or any(v not in ACTIONS for v in by_id.values()):
            raise ValueError("시스템 결과의 중복 EDU-ID 또는 알 수 없는 판단")
        missing = [sid for sid, _ in rows if sid not in by_id]
        if missing:
            raise ValueError(f"시스템 결과에 없는 EDU-ID: {', '.join(missing)}")
        pairs = [(label, by_id[sid]) for sid, label in rows]
        po, pe, kappa = agreement(pairs)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"평가 입력 오류: {exc}\n")
    print(f"평가자: {labeler} / {'AI 검토 라벨 — 사람 평가 아님' if is_ai else '사람 라벨 — 작성자·독립성 별도 확인'}")
    print(f"비교 대상: {mode}")
    print(f"n={len(pairs)} 일치율={po:.4f} 우연 일치율={pe:.4f} "
          + (f"κ={kappa:.4f}" if kappa is not None else "κ=정의 불가(p_e=1)"))
    print("검토 라벨 분포:", dict(Counter(a for a, _ in pairs)))
    print("시스템 라벨 분포:", dict(Counter(b for _, b in pairs)))
    for (sid, _), (a, b) in zip(rows, pairs):
        if a != b:
            print(f"  불일치 {sid}: 검토={a} 시스템={b}")


if __name__ == "__main__":
    main()
