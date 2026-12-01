"""계산 검증용 합성 라벨이며 사람 평가 자료로 저장하지 않는다."""
import csv
from pathlib import Path

import pytest

from tools.kappa import agreement, read_labels


def test_known_agreement_and_undefined_case():
    assert agreement([("유지", "유지"), ("유지", "수정"), ("수정", "수정"), ("수정", "수정")]) == (0.75, 0.5, 0.5)
    assert agreement([("유지", "유지")] * 10) == (1, 1, None)
    with pytest.raises(ValueError):
        agreement([])


def test_existing_ai_labels_are_not_human():
    root = Path(__file__).resolve().parents[1]
    rows, labeler, is_ai = read_labels(root / "data/eval/labels_template.csv")
    assert len(rows) == 10 and "Claude" in labeler and is_ai
    with pytest.raises(ValueError, match="판단·평가자·근거"):
        read_labels(root / "data/eval/labels_yoon.csv")


@pytest.mark.parametrize("case", ["valid", "blank", "typo", "duplicate", "mixed"])
def test_label_input_validation(tmp_path, case):
    fields = ["edu_id", "label(유지/수정/이전 버전 표시/통합)", "labeler", "note"]
    rows = [["EDU-test-1", "유지", "합성 평가자", "검증용"], ["EDU-test-2", "확인 필요", "합성 평가자", "검증용"]]
    if case == "blank":
        rows[1][1] = ""
    elif case == "typo":
        rows[1][1] = "수졍"
    elif case == "duplicate":
        rows[1][0] = rows[0][0]
    elif case == "mixed":
        rows[1][2] = "다른 평가자"
    path = tmp_path / "labels.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)
    if case == "valid":
        got, _, is_ai = read_labels(path)
        assert len(got) == 2 and not is_ai
    else:
        with pytest.raises(ValueError):
            read_labels(path)
