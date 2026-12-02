"""실제 Windows PowerShell 5의 stderr 처리 회귀. 외부 서비스·실제 메일 없음."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name != "nt", reason="Windows 예약 실행기")
@pytest.mark.parametrize("code", [0, 3])
def test_launcher_preserves_cli_exit_and_sanitized_stderr(tmp_path, code):
    root = tmp_path / "공백 있는 저장소"
    (root / "tools").mkdir(parents=True)
    script = root / "tools" / "run_reminders.ps1"
    shutil.copyfile(Path(__file__).resolve().parents[1] / "tools" / "run_reminders.ps1", script)
    (root / "edurenew").mkdir()
    (root / "edurenew" / "__init__.py").write_text("", encoding="utf-8")
    (root / "edurenew" / "__main__.py").write_text(
        "import sys\nprint('미리 보기 완료')\nprint('발송 중단: allow_send false', file=sys.stderr)\n"
        f"sys.exit({code})\n", encoding="utf-8")
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-File", str(script), "-PythonExe", sys.executable,
                             "-RunDirectory", str(root / "outputs"), "-Preview"],
                            cwd=root, env=env, capture_output=True, timeout=30)
    logs = list((root / ".cache/reminders/logs").glob("*.log"))
    assert result.returncode == code, result.stdout + result.stderr
    content = logs[0].read_text(encoding="utf-8-sig")
    assert "미리 보기 완료" in content and "allow_send false" in content
    assert f"Reminder CLI exit code: {code}" in content
    assert "Reminder launcher failed" not in content
