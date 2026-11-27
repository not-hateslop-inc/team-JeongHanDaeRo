"""사람 라벨(data/eval/labels_template.csv)과 시스템 판정의 Cohen's κ. 라벨은 시스템 결과를 보기 전에 붙인다."""
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edurenew import scoring  # noqa: E402
from edurenew.snapshot import load_config, load_snapshot  # noqa: E402

cfg = load_config()
sys_lbl = {r["edu_id"]: r["action"] for r in scoring.score_all(cfg, load_snapshot(cfg))}
rows = [r for r in csv.DictReader(open(Path(__file__).resolve().parents[1] / "data/eval/labels_template.csv", encoding="utf-8")) if r[list(r)[2]].strip()]
if not rows:
    sys.exit("라벨이 비어 있습니다. labels_template.csv의 label 칸을 먼저 채우세요.")
pairs = [(r[list(r)[2]].strip(), sys_lbl[r["edu_id"]]) for r in rows]
po = sum(a == b for a, b in pairs) / len(pairs)
ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / len(pairs) ** 2
kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
print(f"n={len(pairs)} 일치율={po:.2f} κ={kappa:.2f}")
for (a, b), r in zip(pairs, rows):
    if a != b:
        print(f"  불일치 {r['edu_id']}: 사람={a} 시스템={b}")
